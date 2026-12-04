"""Host-side structural acceptance of an exported T05.1 trace and its finalized S01 run."""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import sys
from uuid import UUID


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_json(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'duplicate JSON property')
        return obj

    return json.loads(raw, object_pairs_hook=unique)


def timestamp(value):
    # Python 3.10 accepts microseconds. .NET emits up to seven fractional digits.
    value = re.sub(r'\.([0-9]{1,7})(?=Z|[+-]\d\d:)', lambda m: '.' + m[1][:6].ljust(6,'0'), value)
    result = datetime.fromisoformat(value.replace('Z','+00:00'))
    require(result.tzinfo is not None, 'missing timestamp offset')
    return result


def row_lengths(line):
    """Measure stored JSON elements in UTF-16 code units, as EvidenceSession.View does."""
    decoder = json.JSONDecoder()
    line = line.decode('utf-8')
    offset = 1
    while True:
        key, offset = decoder.raw_decode(line, offset)
        offset += 1  # colon in the compact .NET journal
        if key == 'rows':
            break
        _, offset = decoder.raw_decode(line, offset)
        require(line[offset] == ',', 'missing observation rows')
        offset += 1
    lengths = []
    offset += 1  # opening array bracket
    while line[offset] != ']':
        _, end = decoder.raw_decode(line, offset)
        lengths.append(len(line[offset:end].encode('utf-16-le')) // 2)
        offset = end + (line[end] == ',')
    return lengths


def initial_projection_offset(observation):
    source = observation['source']
    if source['tool'] not in ('get_pod', 'get_deployment') or source.get('section') != 'containers':
        return 0

    kind = 'Pod' if source['tool'] == 'get_pod' else 'Deployment'
    boundary = None
    for index, row in enumerate(observation['rows']):
        require(isinstance(row, dict), 'invalid resource section row')
        # The collector emits one overview followed by container rows. Split fragments
        # retain their original row ordinal and JSON pointer in the stored observation.
        if row.keys() == {'row', 'path', 'value'}:
            require(type(row['row']) is int and row['row'] >= 0 and
                    isinstance(row['path'], str) and row['path'].startswith('/'), 'invalid resource section fragment')
            container = row['row'] > 0
        elif 'identity' in row and (row.get('kind') == kind or kind == 'Pod' and 'failureSource' in row):
            container = False
        else:
            require({'name', 'readiness', 'liveness', 'environment', 'excludedEnvironmentCount'} <= row.keys(),
                    'invalid resource section row')
            container = True
        if container and boundary is None:
            boundary = index
        elif not container:
            require(boundary is None, 'overview after container details')
    return boundary if boundary is not None else 0


def project(observation, lengths, offset):
    rows = observation['rows']
    tool = observation['source']['tool']
    count_limit = 1 if offset == 0 and tool in ('get_deployment', 'get_pod', 'get_service') else 5
    end = offset
    size = 0
    for length in lengths[offset:]:
        if size + length > 4000 or end - offset == count_limit:
            break
        size += length
        end += 1
    identity = None
    if rows and isinstance(rows[0], dict) and tool in (
            'get_deployment', 'get_pod', 'get_service', 'get_config_map', 'get_container_logs', 'probe_http'):
        subject = rows[0].get('target', rows[0])
        if isinstance(subject, dict):
            identity = subject.get('identity')
    view = {key: observation[key] for key in ('evidenceId', 'source', 'status', 'started', 'ended',
                                             'limitation', 'resourceVersion', 'cursor')}
    return dict(view, viewId=f"{view['evidenceId']}/{offset}", rows=rows[offset:end],
                totalStoredRows=len(rows), nextOffset=end if end < len(rows) else None, targetIdentity=identity)


def trace(raw, incident, result):
    lines = raw.splitlines(keepends=True)
    records = list(map(parse_json, lines))
    start, *events, end = records
    sid = result['sessionId']
    require(incident['schemaVersion'] == 1 and incident['namespace'] == 'incident-lab'
            and incident['symptom'] == 'Item lookup request failed' and start['model'] == 'openai/gpt-oss-120b'
            and start['inputLimit'] in (4500, 6000, 12000), 'unexpected manual investigation profile')
    require(str(UUID(sid)) == sid and start['sessionId'] == sid and start['type'] == 'start'
            and start['incident'] == incident and result['incidentId'] == incident['incidentId'], 'session binding')
    require(end['type'] == 'terminal' and end['result'] == result and result['traceComplete'] is True
            and result['outcome'] == 'Diagnosed' and result['traceSha256'] == hashlib.sha256(b''.join(lines[:-1])).hexdigest(),
            'incomplete or inconsistent terminal receipt')
    observations, calls, visible = {}, set(), set()
    expected_views = []
    attempts = iteration = admitted = 0
    spent_input = spent_output = operations = 0
    pending = []
    corrected_iterations = set()
    current = proposal = candidate = None
    generation_rule = None
    original_request = None
    phase = 'next'
    for event, line in zip(events, lines[1:-1]):
        kind = event.get('type')
        if kind == 'request':
            require(phase in ('next', 'correction') and not pending and current is None, 'missing batch or response')
            if phase == 'next':
                iteration += 1
            else:
                require(iteration not in corrected_iterations and len(corrected_iterations) < 2,
                        'correction budget exceeded')
                corrected_iterations.add(iteration)
            attempts += 1
            require((event['attempt'], event['iteration']) == (attempts, iteration), 'attempt sequence')
            estimate = event['estimate']
            require(0 < estimate <= start['inputLimit'] and iteration <= 12 and attempts <= 16
                    and spent_input + estimate <= 60000 and spent_output + 2000 <= 16000, 'request over budget')
            body = parse_json(event['body'])
            require(body['reasoning_effort'] == 'medium' and body['max_completion_tokens'] == 2000, 'request settings')
            ctx = parse_json(body['messages'][-1]['content'])
            final_message = {key: value for key, value in body['messages'][-1].items() if key != 'content'}
            configuration = dict(body, messages=[*body['messages'][:-1], final_message])
            context = {key: value for key, value in ctx.items() if key != 'feedback'}
            request_contract = json.dumps([configuration, context], sort_keys=True)
            if phase == 'correction':
                require(request_contract == original_request, 'correction request changed outside feedback')
            else:
                original_request = request_contract
            if generation_rule is not None:
                require(ctx.get('feedback') == generation_rule, 'missing provider generation correction feedback')
                generation_rule = None
            require(body['model'] == start['model'] and ctx['incident'] == incident and ctx['iteration'] == iteration,
                    'request binding')
            require(json.dumps(ctx['views'], sort_keys=True) == json.dumps(expected_views, sort_keys=True),
                    'model-visible projection differs from tool outputs')
            visible = {view['viewId'] for view in expected_views}
            phase = 'reply'
        elif kind == 'response':
            require(phase == 'reply' and (event['attempt'], event['iteration']) == (attempts, iteration),
                    'response binding')
            usage = event['usage']
            if event['status'] != 200:
                require(event['status'] == 400 and event['finish'] == 'http_error'
                        and event.get('errorType') == 'invalid_request_error'
                        and event.get('errorCode') == 'json_validate_failed'
                        and event.get('rejection') == 'ProviderGenerationRejected', 'unexpected provider error')
                generation_rule = event.get('errorMessage')
                require(isinstance(generation_rule, str) and generation_rule.strip(), 'missing generation diagnostic')
                inp, output, total, cached, reasoning = (usage[k] for k in ('input','output','total','cached','reasoning'))
                cap = body['max_completion_tokens']
                require(all(n is None or type(n) is int and 0 <= n <= 2147483647
                            for n in (inp, output, total, cached, reasoning))
                        and (output is None or output <= cap), 'invalid provider error usage')
                inconsistent = ((cached is not None and inp is not None and cached > inp)
                                or (reasoning is not None and output is not None and reasoning > output)
                                or (total is not None and inp is not None and output is not None and total != inp + output))
                require(usage['inconsistent'] is inconsistent, 'provider error usage consistency mismatch')
                billed_input = estimate if inp is None else inp
                billed_output = cap if output is None else output
                spent_input += max(estimate, billed_input) if inconsistent else billed_input
                spent_output += max(cap, billed_output) if inconsistent else billed_output
                require(event['accountedInput'] == spent_input <= 60000 and event['accountedOutput'] == spent_output <= 16000,
                        'provider error reservation mismatch')
                phase = 'generation-rejected'
                continue
            require(usage['inconsistent'] is False and all(type(usage[k]) is int and usage[k] >= 0
                    for k in ('input','output','total')) and usage['input'] + usage['output'] == usage['total']
                    and usage['output'] <= body['max_completion_tokens'],
                    'missing or inconsistent provider usage')
            for subset,parent in [('cached','input'),('reasoning','output')]:
                value = usage.get(subset)
                require(value is None or type(value) is int and 0 <= value <= usage[parent], 'invalid usage subset')
            spent_input += usage['input']
            spent_output += usage['output']
            require(event['accountedInput'] == spent_input <= 60000 and event['accountedOutput'] == spent_output <= 16000,
                    'usage accounting mismatch')
            phase = 'decision' if event['finish'] == 'stop' else 'invalid'
        elif kind == 'proposedTools':
            require(phase == 'decision' and event['iteration'] == iteration and
                    event['decision']['intent'] == 'Investigate', 'unexpected tool proposal')
            proposal = [r['request'] for r in event['decision']['toolRequests']]
            require(1 <= len(proposal) <= 3, 'invalid batch')
            phase = 'proposal'
        elif kind == 'toolStart':
            if phase == 'proposal':
                pending = proposal.copy()
                admitted += len(pending)
                phase = 'batch'
            require(phase == 'batch' and current is None and pending and event['tool'] == pending.pop(0)
                    and event['sessionId'] == sid and event['callId'] not in calls, 'unbound execution')
            current = event
            calls.add(event['callId'])
        elif 'execution' in event:
            execution = event['execution']
            require(phase == 'batch' and current and event['sessionId'] == sid and
                    execution['callId'] == current['callId'] and execution['tool'] == current['tool'], 'unbound observation')
            counts = event['operations']
            for field in ('kubernetesRequests','httpProbes'):
                require(type(counts[field]) is int and counts[field] >= 0, 'invalid operation count')
                operations += counts[field]
            require(operations <= 60 and admitted <= 20, 'tool operation budget')
            eid = event['evidenceId']
            tool = execution['tool']
            if tool['tool'] == 'get_evidence':
                observation, lengths = observations[eid]
                offset = tool['offset']
                require(eid == tool['evidenceId'] and observation['callId'] == event['originalCallId']
                        and type(offset) is int and (offset == 0 or 0 < offset < len(lengths))
                        and event['viewId'] == f'{eid}/{offset}',
                        'unbound history')
            else:
                require(eid not in observations and event['source'] == current['tool']
                        and event['callId'] == execution['callId'], 'duplicate or inconsistent observation')
                observation, lengths = event, row_lengths(line)
                observations[eid] = observation, lengths
                offset = initial_projection_offset(observation)
                recorded_offset = event.get('initialOffset', 0)
                require(type(recorded_offset) is int and recorded_offset == offset, 'invalid initial projection offset')
            expected_views.append(project(observation, lengths, offset))
            current = None
            if not pending:
                phase = 'next'
        elif kind == 'batchStopped':
            require(phase == 'batch' and operations == 60 and current is None and event['reason'] == 'OperationLimit'
                    and event['iteration'] == iteration and event['remaining'] == len(pending), 'unexplained partial batch')
            pending.clear()
            phase = 'next'
        elif event.get('rejected') is True:
            require(phase == 'proposal' and event['sessionId'] == sid, 'unexpected binding failure')
        elif kind == 'rejected':
            require((event['attempt'],event['iteration']) == (attempts,iteration), 'unexpected rejection')
            if phase == 'generation-rejected':
                require(event['reason'] == 'ProviderGenerationRejected' and event.get('rule') == generation_rule
                        and event.get('shape') is None, 'unbound provider generation rejection')
            else:
                require(phase in ('proposal','decision','invalid') and event['reason']
                        and event['reason'] != 'ProviderGenerationRejected', 'unexpected rejection')
            phase = 'correction'
        elif kind == 'terminalDecision':
            decision = event['decision']
            require(phase == 'decision' and event['iteration'] == iteration and decision['intent'] == 'Finalize'
                    and not decision['toolRequests'], 'invalid finalization')
            candidate = decision['diagnosis']
            require(set(candidate) == {'rootCauseEntity','observedSymptom','faultCategory','causalMechanism',
                                       'factualClaims','alternativeHypotheses','limitations'} and
                    all(isinstance(candidate[k], str) and candidate[k].strip() for k in
                        ('observedSymptom','faultCategory','causalMechanism')) and
                    candidate['rootCauseEntity']['namespace'] == incident['namespace'] and
                    all(candidate['rootCauseEntity'][k] for k in ('kind','name')), 'incomplete diagnosis')
            require(all(result[k] == v for k,v in candidate.items() if k != 'limitations')
                    and result['limitations'] == candidate['limitations'] + decision['limitations'], 'candidate mismatch')
            phase = 'done'
        else:
            raise ValueError('unexpected journal record')
    require(phase == 'done' and observations and attempts == end['attempts']
            and admitted == end['toolsUsed'] == result['admittedTools']
            and len(calls) == end['executedTools'] == end['recordedTools'] == result['startedTools'] == result['recordedTools'],
            'missing investigation or accounting mismatch')
    require(candidate['factualClaims'] and all(c['evidenceViews'] and set(c['evidenceViews']) <= visible
            for c in candidate['factualClaims']), 'missing exposed support for live diagnosis')
    return timestamp(start['started']), timestamp(end['ended'])


def controller(run_id, injection, reset, saved, metadata):
    require(injection['ok'] is True and injection['state'] == 'ACTIVE' and injection['data']['verified'] is True
            and reset['ok'] is True and reset['state'] == 'IDLE' and metadata['scenario'] == 'S01' and metadata['mode'] == 'manual'
            and all(x['runId'] == run_id for x in (injection,reset,saved,metadata)), 'controller binding')
    require(saved['reset'] == 'verified' and saved['verification'] == 'passed'
            and all(saved[k] is True for k in ('valid','comparable','faultEstablished','evidenceComplete','resetAttempted'))
            and saved['interrupted'] is False and saved['timeout'] is False and saved['reason'] is None
            and all(reset['data'][k] == v for k,v in saved.items()), 'controller trial invalid')


def main(receipts, run):
    def read(path):
        return json.loads(path.read_bytes())
    require((receipts/'investigation.exit').read_text().strip() == '0', 'CLI exit')
    controller(run.name, read(receipts/'injection.json'), read(receipts/'reset.json'),
               read(run/'result.json'), read(run/'metadata.json'))
    begin, end = trace((receipts/'agent.jsonl').read_bytes(), read(receipts/'incident.json'), read(receipts/'result.json'))
    lifecycle = [json.loads(line) for line in (run/'lifecycle.jsonl').read_bytes().splitlines()]
    active, = [e for e in lifecycle if e['event'] == 'ACTIVE']
    resetting = next(e for e in lifecycle if e['event'] == 'RESETTING')
    require(lifecycle[-1]['event'] == 'COMPLETED' and timestamp(active['time']) <= begin <= end
            <= timestamp(resetting['time']), 'trace outside verified incident window')
    print('Trace and controller checks passed. Independent semantic assessment is required.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--offline-fixture']:
        import base64
        fixture = json.load(sys.stdin)
        trace(base64.b64decode(fixture['journal'], validate=True), fixture['incident'], fixture['result'])
        print('Verified real writer output from offline investigation fixture.')
    else:
        main(*map(Path, sys.argv[1:]))
