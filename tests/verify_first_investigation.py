"""Host-side structural acceptance of an exported T05.1 trace and its finalized S01 run."""
import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import sys
from uuid import UUID


def require(condition, message):
    if not condition:
        raise ValueError(message)


class JsonNumber:
    def __init__(self, wire):
        self.wire = wire
        self.value = Decimal(wire)


def parse_json(raw, *, exact=False):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'duplicate JSON property')
        return obj

    return json.loads(raw, object_pairs_hook=unique,
                      **(dict(parse_float=JsonNumber, parse_int=JsonNumber) if exact else {}))


def timestamp(value):
    # Python 3.10 accepts microseconds. .NET emits up to seven fractional digits.
    value = re.sub(r'\.([0-9]{1,7})(?=Z|[+-]\d\d:)', lambda m: '.' + m[1][:6].ljust(6,'0'), value)
    result = datetime.fromisoformat(value.replace('Z','+00:00'))
    require(result.tzinfo is not None, 'missing timestamp offset')
    return result


def row_lengths(line, *, wire=False):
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
        value = line[offset:end]
        lengths.append(len(json.dumps(value, ensure_ascii=False).encode()) - 2
                       if wire else len(value.encode('utf-16-le')) // 2)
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


class Projection(dict):
    """Visible JSON with out-of-band numeric fidelity and verified acquisition provenance."""


def precise_project(observation, lengths, offset, exact, wire, limit=4000):
    view = Projection(project(observation, lengths, offset, wire, limit))
    source = project(exact, lengths, offset, wire, limit)
    view.exact = (source['rows'], source['targetIdentity'])
    view.origin = observation
    return view


def project(observation, lengths, offset, wire=None, limit=4000):
    rows = observation['rows']
    tool = observation['source']['tool']
    count_limit = 1 if offset == 0 and tool in ('get_deployment', 'get_pod', 'get_service') else 5
    end = offset
    size = wire_size = 0
    for length in lengths[offset:]:
        wire_length = wire[end] + (end > offset) if wire is not None else 0
        if size + length > limit or wire_size + wire_length > limit or end - offset == count_limit:
            break
        size += length
        wire_size += wire_length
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


def trace(raw, incident, result, foundation=False):
    if foundation:
        try:
            return _trace(raw, incident, result, foundation)
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise ValueError(f'malformed Foundation artifact ({type(error).__name__})') from error
    return _trace(raw, incident, result, foundation)


def _trace(raw, incident, result, foundation):
    lines = raw.splitlines(keepends=True)
    records = list(map(parse_json, lines))
    start, *events, end = records
    sol = foundation and start.get('budgetVersion') in (5, 6)
    sid = result['sessionId']
    if foundation:
        import foundation_trace as g1
        legacy, handle_pilot = g1.profile(start, incident, result)
        hardened = g1.current_evidence_journal(start)
        completion_limit = start['maxCompletion']
        output_limit = start['maxOutput']
        last_time, terminal_time = g1.instant(start['started']), g1.instant(end['ended'])
        require(last_time <= terminal_time, 'terminal timestamp precedes start')
    else:
        completion_limit = 2000
        output_limit = 16000
        require(incident['schemaVersion'] == 1 and incident['namespace'] == 'incident-lab'
                and incident['symptom'] == 'Item lookup request failed' and start['model'] == 'openai/gpt-oss-120b'
                and start.get('protocolVersion', 1) == 1 and 'foundationVersion' not in start
                and start['inputLimit'] in (4500, 6000, 12000), 'unexpected manual investigation profile')
    require(str(UUID(sid)) == sid and start['sessionId'] == sid and start['type'] == 'start'
            and start['incident'] == incident and result['incidentId'] == incident['incidentId'], 'session binding')
    require(end['type'] == 'terminal' and end['result'] == result and result['traceComplete'] is True
            and (foundation or result['outcome'] == 'Diagnosed')
            and result['traceSha256'] == hashlib.sha256(b''.join(lines[:-1])).hexdigest(),
            'incomplete or inconsistent terminal receipt')
    if foundation:
        require(g1.canonical(start['incident']) == g1.canonical(incident), 'incident differs in JSON type or value')
        require(g1.canonical(end['result']) == g1.canonical(result), 'terminal and external result differ in JSON type or value')
        require(all(g1.integer(result[key], 0, 20) for key in ('admittedTools', 'startedTools', 'recordedTools'))
                and all(g1.integer(end[key], 0, 20) for key in ('toolsUsed', 'executedTools', 'recordedTools'))
                and g1.integer(end['attempts'], 0, 16), 'invalid terminal counter type or bounds')
    observations, calls, visible = {}, set(), set()
    expected_views = []
    attempts = iteration = admitted = 0
    spent_input = spent_output = operations = 0
    pending = []
    corrected_iterations = set()
    current = proposal = candidate = None
    generation_rule = None
    original_request = None
    correction_options = None
    termination = None
    cursors, bindings, event_subjects = {}, {}, {}
    cancelled_collection = False
    shared = foundation and 'reliabilityVersion' in start
    require('viewBudgetVersion' not in start or shared and start['reliabilityVersion'] == 2
            and g1.integer(start['viewBudgetVersion'], 1, 1), 'unsupported view budget version')

    def page_limit(observation):
        from shared_capacity import view_limit
        return view_limit(start, observation['source']['tool'])
    quota = {}
    planned = None
    failure_reason = None
    exact_observations = {}
    wire_lengths = {}

    def recover(tool):
        eid = tool['evidenceId']
        return precise_project(*observations[eid], tool['offset'], exact_observations[eid], wire_lengths[eid],
                               page_limit(observations[eid][0]))

    final_only = divert_correction = False
    last_ms = older = 0
    treatment = None
    if foundation and 'treatment' in start:
        from treatment_trace import Treatment, update, verify_control_rejection, verify_finalization_only, verify_rejection
        treatment = Treatment(start['treatment'], start['treatmentVersion'])
    def exposed_views():
        return list(treatment.exposed.values()) if treatment else expected_views

    phase = 'next'
    for event, line in zip(events, lines[1:-1]):
        kind = event.get('type')
        if foundation:
            require(not cancelled_collection or kind == 'batchStopped' and event['reason'] == 'Cancelled',
                    'journal continued after a cancelled collection')
            for key, maximum in (('attempt', 16), ('iteration', 12)):
                require(key not in event or g1.integer(event[key], 1, maximum), 'invalid attempt or iteration counter')
            if hardened and kind in ('request', 'response', 'attemptFailure', 'proposedTools', 'batchStopped',
                                     'rejected', 'terminalDecision', 'admission', 'reserveFinal', 'progress'):
                recorded = g1.instant(event['time'])
                require(last_time <= recorded <= terminal_time, 'decision timestamp outside causal order')
                last_time = recorded
        if treatment and treatment.pending_progress and phase == 'next':
            require(kind == 'progress', 'missing treatment progress record')
        if kind == 'progress' and treatment:
            require(treatment.pending_progress and phase == 'next' and event['iteration'] == iteration, 'unexpected progress')
            treatment.progress(proposal, expected_views[older:])
            require(g1.integer(event['streak'], treatment.streak, treatment.streak), 'progress differs from observations')
            if treatment.controlled and treatment.streak >= 3:
                termination = ('NoProgress', 'NoProgress')
                phase = 'stalled'
            continue
        if shared and planned is not None:
            require(kind == ('reserveFinal' if divert_correction else 'request'), 'unexpected transition after admission')
        if shared and kind == 'admission':
            from shared_capacity import admission, withhold
            next_iteration = iteration + (phase == 'next')
            require(phase in ('next', 'correction') and event['iteration'] == next_iteration and
                    (phase != 'correction' or iteration not in corrected_iterations and len(corrected_iterations) < 2),
                    'invalid admission transition')
            ms = event['admissionMs']
            require(g1.integer(ms, last_ms) and ms <= end['elapsedMs'], 'invalid admission time')
            last_ms = ms
            base = dict(incident=incident, views=expected_views, feedback=None, iteration=next_iteration,
                        remainingOperations=60-operations, remainingToolRequests=20-admitted)
            if treatment:
                base.update(treatment.fields())
            planned = admission(start, base, correction_options if phase == 'correction' else [None],
                                final_only, attempts, spent_input, spent_output, ms, older, quota)
            divert_correction = phase == 'correction' and planned[0] and not final_only
            final_only = planned[0]
            continue
        if shared and kind == 'reserveFinal':
            require(event['iteration'] == iteration and g1.integer(event['admissionMs'], last_ms)
                    and event['admissionMs'] <= end['elapsedMs'], 'invalid finalization transition')
            if 'withheld' in event:
                require(phase == 'decision' and not final_only, 'unexpected withheld batch')
                decision = event['withheld']
                g1.validate_decision(decision, 'Investigate', exposed_views(), incident['namespace'])
                tools = [item['request'] for item in decision['toolRequests']]
                for tool in tools:
                    g1.validate_tool(tool, exposed_views(), cursors, observations, event_subjects)
                forecast_base = dict(base)
                if treatment:
                    forecast_base.update(treatment.decision(event, decision))
                require(withhold(start, forecast_base, tools, attempts, spent_input, spent_output, event['admissionMs'], quota, recover),
                        'unnecessary withheld batch')
            else:
                require(phase == 'correction' and divert_correction and planned is not None,
                        'unexpected correction diversion')
            last_ms = event['admissionMs']
            planned = generation_rule = None
            final_only, divert_correction, phase = True, False, 'next'
            continue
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
            if start.get('budgetVersion') == 7:
                completion_limit = start['maxFinalCompletion'] if final_only else start['maxCompletion']
            require(type(estimate) is int and 0 < estimate <= start['inputLimit'] and iteration <= 12 and attempts <= 16
                    and spent_input + estimate <= 60000 and spent_output + completion_limit <= output_limit, 'request over budget')
            body = parse_json(event['body'])
            require(body['reasoning_effort'] == (start['modelEffort'] if foundation else 'medium')
                    and type(body['max_completion_tokens']) is int and body['max_completion_tokens'] == completion_limit,
                    'request settings')
            ctx = parse_json(body['messages'][-1]['content'])
            final_message = {key: value for key, value in body['messages'][-1].items() if key != 'content'}
            configuration = dict(body, messages=[*body['messages'][:-1], final_message])
            context = {key: value for key, value in ctx.items() if key not in ('feedback', 'remainingDispatches')}
            request_contract = json.dumps([configuration, context], sort_keys=True)
            if phase == 'correction' and not shared:
                require(request_contract == original_request, 'correction request changed outside feedback')
            else:
                original_request = request_contract
            if generation_rule is not None:
                require(ctx.get('feedback') == generation_rule, 'missing provider generation correction feedback')
                generation_rule = None
            require(body['model'] == start['model'] and ctx['incident'] == incident and ctx['iteration'] == iteration,
                    'request binding')
            if shared:
                require(planned is not None and planned[1] is None and not divert_correction, 'request outside reserve')
                plan_estimate = planned[2]
                expected_visible = planned[3]['views']
                require(g1.canonical(ctx.get('evidenceIndex')) == g1.canonical(planned[3]['evidenceIndex'])
                        and ctx.get('allowedIntents') == planned[3]['allowedIntents']
                        and g1.integer(ctx.get('remainingDispatches'), start['dispatchLimit'] - attempts + 1,
                                       start['dispatchLimit'] - attempts + 1), 'incorrect packed index or reserve')
                if treatment:
                    require(all(g1.canonical(ctx[k]) == g1.canonical(v) for k, v in treatment.fields().items()),
                            'request state differs from committed decisions')
                    treatment.observe_context(expected_visible)
                planned = None
            else:
                expected_visible = expected_views
            require(json.dumps(ctx['views'], sort_keys=True) == json.dumps(expected_visible, sort_keys=True),
                    'model-visible projection differs from tool outputs')
            if foundation:
                handles = g1.request_context(start, body, event['body'], ctx, incident, iteration, attempts, admitted,
                                             operations, estimate, expected_views, phase == 'correction', handle_pilot)
                if phase == 'correction':
                    require(ctx['feedback'] in correction_options, 'correction feedback differs from recorded rejection')
            if shared:
                require(estimate == plan_estimate, 'estimate differs from reconstructed request')
            visible = {view['viewId'] for view in expected_views}
            phase = 'reply'
        elif kind == 'attemptFailure' and foundation:
            require(phase == 'reply' and (event['attempt'], event['iteration']) == (attempts, iteration)
                    and g1.integer(event['reservedInput'], estimate, estimate)
                    and g1.integer(event['reservedOutput'], completion_limit, completion_limit), 'unbound failed attempt')
            if start.get('reliabilityVersion') == 2:
                failure_reason = event['reason']
                require(failure_reason in ('ProviderTimeout', 'ProviderTransportOrEnvelope'),
                        'invalid attempt failure classification')
            phase = 'attemptFailure'
        elif kind == 'response':
            response = event
            require(phase == 'reply' and (event['attempt'], event['iteration']) == (attempts, iteration),
                    'response binding')
            if shared:
                reported_quota = event['quota']
                previous_total = spent_input + spent_output
                require(isinstance(reported_quota, dict) and all(reported_quota[k] is None or g1.integer(reported_quota[k])
                        for k in ('remainingDailyRequests', 'remainingMinuteTokens')), 'invalid provider quota')
            usage = event['usage']
            if foundation:
                require(g1.integer(event['status'], 100, 599), 'invalid provider status')
                spent_input, spent_output, overrun = g1.account_usage(event, estimate, spent_input, spent_output, completion_limit, sol)
                if shared:
                    charged = spent_input + spent_output - previous_total
                    if sol:
                        require(reported_quota['remainingDailyRequests'] is None and reported_quota['remainingMinuteTokens'] is None,
                                'Groq quota fields on an OpenAI response')
                        reported_quota = reported_quota['openAi']
                        windows = ('remainingRequests', 'remainingTokens', 'remainingProjectTokens')
                        resets = ('resetRequests', 'resetTokens', 'resetProjectTokens')
                        require(set(reported_quota) == set(windows + resets)
                                and all(reported_quota[key] is None or g1.integer(reported_quota[key]) for key in windows)
                                and all(reported_quota[key] is None or isinstance(reported_quota[key], str)
                                        and re.fullmatch(r'[0-9.hmsd]{1,48}', reported_quota[key]) for key in resets),
                                'invalid OpenAI quota windows')
                        debit = max(charged, estimate + completion_limit)
                        deltas = zip(windows, (1, debit, debit))
                    else:
                        require('openAi' not in reported_quota, 'OpenAI quota fields on a Groq response')
                        deltas = (('remainingDailyRequests', 1), ('remainingMinuteTokens', charged))
                    for key, used in deltas:
                        before = quota.get(key)
                        quota[key] = (max(0, before - used) if reported_quota[key] is None and before is not None
                                      else reported_quota[key])
                generated_rejection = event.get('rejection') == 'ProviderGenerationRejected'
                require(not generated_rejection or (not sol and event['status'] == 400 and event['finish'] == 'http_error'
                        and event.get('errorType') == 'invalid_request_error'
                        and event.get('errorCode') == 'json_validate_failed'
                        and g1.text(event.get('errorMessage'))), 'invalid generation rejection')
                if sol:
                    model, finish, refusal = event['reportedModel'], event['finish'], event['rejection']
                    require(finish in ('http_error', 'invalid_response', 'model_mismatch', 'stop', 'length',
                                       'content_filter', 'tool_calls', 'function_call', 'invalid_finish')
                            and (finish == 'http_error') == (not 200 <= event['status'] < 300)
                            and (finish in ('http_error', 'invalid_response') and model in (None, g1.SOL)
                             or finish == 'model_mismatch' and isinstance(model, str) and model != g1.SOL
                             and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', model)
                             or finish not in ('http_error', 'invalid_response', 'model_mismatch') and model == g1.SOL)
                            and (finish != 'content_filter' or refusal in ('ProviderRefusal', 'ProviderContentFiltered'))
                            and (refusal != 'ProviderContentFiltered' or finish == 'content_filter')
                            and (finish not in ('length', 'tool_calls', 'function_call', 'invalid_finish') or refusal is not None),
                            'unbound OpenAI model identity or finish')
                else:
                    require('reportedModel' not in event, 'unexpected OpenAI model identity')
                if event['finish'] == 'model_mismatch':
                    termination = ('ProviderFailed', 'UnexpectedModel')
                elif not 200 <= event['status'] < 300 and not generated_rejection:
                    termination = ('ProviderFailed', f"ProviderHttp{event['status']}")
                elif overrun or spent_input > 60000 or spent_output > output_limit:
                    termination = ('BudgetExceeded', 'ReportedCompletionOverrun' if overrun else 'ReportedTokenOverrun')
                elif sol and event['rejection'] in ('ProviderRefusal', 'ProviderContentFiltered'):
                    termination = ('ProviderFailed', event['rejection'])
                elif sol and usage['inconsistent']:
                    termination = ('ProviderFailed', 'InconsistentProviderUsage')
                if termination:
                    phase = 'providerStopped'
                elif generated_rejection:
                    generation_rule = event['errorMessage']
                    phase = 'generation-rejected'
                else:
                    phase = 'decision' if event['finish'] == 'stop' and event.get('rejection') is None else 'invalid'
                continue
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
            older = len(expected_views)
            require(not final_only, 'tool execution on a reserved decision')
            require(phase == 'decision' and event['iteration'] == iteration and
                    event['decision']['intent'] == 'Investigate', 'unexpected tool proposal')
            if foundation:
                g1.validate_decision(event['decision'], 'Investigate', exposed_views(), incident['namespace'])
                require(g1.resolved_proposal(event, handles) and (legacy or event['assertions'] == []), 'invalid resolved Pod proposal')
                bindings = {binding['requestIndex']: binding['pod'] for binding in event['bindings']}
                for item in event['decision']['toolRequests']:
                    g1.validate_tool(item['request'], exposed_views(), cursors, observations, event_subjects)
                if shared:
                    ms = event['admissionMs']
                    tools = [item['request'] for item in event['decision']['toolRequests']]
                    forecast_base = dict(base)
                    if treatment:
                        fields = treatment.decision(event, event['decision'])
                        forecast_base.update(fields)
                        treatment.commit(fields)
                    require(g1.integer(ms, last_ms) and ms <= end['elapsedMs'] and
                            not withhold(start, forecast_base, tools, attempts, spent_input, spent_output, ms, quota, recover),
                            'batch consumes finalization reserve')
                    last_ms = ms
                admitted += len(event['decision']['toolRequests'])
                require(admitted <= 20 and (operations < 60 or
                        all(item['request']['tool'] == 'get_evidence' for item in event['decision']['toolRequests'])),
                        'batch admitted past budget')
            proposal = [r['request'] for r in event['decision']['toolRequests']]
            require(1 <= len(proposal) <= 3, 'invalid batch')
            phase = 'proposal'
        elif kind == 'toolStart':
            if phase == 'proposal':
                pending = proposal.copy()
                if not foundation:
                    admitted += len(pending)
                phase = 'batch'
            require(phase == 'batch' and current is None and pending
                    and event['sessionId'] == sid and event['callId'] not in calls, 'unbound execution')
            requested = pending.pop(0)
            require((g1.canonical(event['tool']) == g1.canonical(requested)) if foundation else event['tool'] == requested,
                    'tool start differs from admitted request')
            current = event
            if foundation:
                require(g1._uid(event['callId']), 'invalid call identity')
                started = g1.instant(event['started'])
                require(last_time <= started <= terminal_time, 'tool start outside causal order')
                last_time = started
            calls.add(event['callId'])
        elif 'execution' in event:
            execution = event['execution']
            require(phase == 'batch' and current and event['sessionId'] == sid and
                    execution['callId'] == current['callId'] and execution['tool'] == current['tool'], 'unbound observation')
            if foundation:
                require(kind is None and g1.canonical(execution['tool']) == g1.canonical(current['tool']),
                        'invalid Foundation observation record or execution tool')
                last_time = g1.execution_end(execution, current, last_time, terminal_time)
            counts = event['operations']
            for field in ('kubernetesRequests','httpProbes'):
                require(type(counts[field]) is int and counts[field] >= 0, 'invalid operation count')
                operations += counts[field]
            require(operations <= 60 and admitted <= 20, 'tool operation budget')
            eid = event['evidenceId']
            tool = execution['tool']
            if tool['tool'] == 'get_evidence':
                require(eid in observations, 'unknown historical observation')
                observation, lengths = observations[eid]
                offset = tool['offset']
                require(eid == tool['evidenceId'] and observation['callId'] == event['originalCallId']
                        and type(offset) is int and (offset == 0 or 0 < offset < len(lengths))
                        and event['viewId'] == f'{eid}/{offset}',
                        'unbound history')
                if foundation:
                    require(observation['sessionId'] == sid and observation['namespace'] == incident['namespace']
                            and 'eventSubjectsAdded' not in event
                            and counts == dict(kubernetesRequests=0, httpProbes=0, evidenceRetrievals=1)
                            and g1.integer(counts['evidenceRetrievals'], 1, 1)
                            and 'eventSubjectsAdded' not in event, 'historical read changed scope or collected fresh evidence')
            else:
                require(eid not in observations and event['source'] == current['tool']
                        and event['callId'] == execution['callId'], 'duplicate or inconsistent observation')
                observation, lengths = event, row_lengths(line)
                observations[eid] = observation, lengths
                offset = initial_projection_offset(observation)
                recorded_offset = event.get('initialOffset', 0)
                require(type(recorded_offset) is int and recorded_offset == offset, 'invalid initial projection offset')
                if foundation:
                    require(g1._uid(eid) and event['namespace'] == incident['namespace'] and event['status'] in g1.STATUSES
                            and event['started'] == execution['started'] == current['started']
                            and event['ended'] == execution['ended']
                            and type(event['durationMs']) in (float, int) and event['durationMs'] == execution['durationMs']
                            and g1.canonical(event['source']) == g1.canonical(tool)
                            and g1.integer(counts.get('evidenceRetrievals'), 0, 0), 'invalid live observation provenance')
                    bound_pod = bindings.get(len(proposal) - len(pending) - 1)
                    g1.observation_identity(event, tool, bound_pod, event_subjects)
                    g1.event_registrations(event, tool, event_subjects, hardened,
                                           bound_pod=bound_pod,
                                           operations_exhausted=operations == g1.LIMITS['maxOperations'])
                    cancelled_collection = event['status'] == 'Cancelled'
                    if (cursor := event['cursor']) is not None:
                        require(g1._uid(cursor) and cursor not in cursors and 'cursor' in tool, 'invalid observation cursor')
                        cursors[cursor] = g1.same_query(tool)
            if shared:
                if tool['tool'] != 'get_evidence':
                    exact_observations[eid] = parse_json(line, exact=True)
                    wire_lengths[eid] = row_lengths(line, wire=True) if start['reliabilityVersion'] == 2 else None
                    if wire_lengths[eid] is not None:
                        require(all(0 < n <= page_limit(observation) for n in wire_lengths[eid]), 'row exceeds the shared wire projection bound')
                expected_views.append(precise_project(observation, lengths, offset, exact_observations[eid],
                                                       wire_lengths[eid], page_limit(observation)))
            else:
                expected_views.append(project(observation, lengths, offset))
            current = None
            if not pending:
                phase = 'next'
        elif kind == 'batchStopped':
            stop_for_operations = operations == 60 and event['reason'] == 'OperationLimit'
            stop_for_cancel = foundation and event['reason'] == 'Cancelled' and (
                result['outcome'], result['terminationReason']) in (('Cancelled', 'Requested'), ('BudgetExceeded', 'Deadline'))
            require(phase == 'batch' and (stop_for_operations or stop_for_cancel) and current is None
                    and event['iteration'] == iteration and event['remaining'] == len(pending), 'unexplained partial batch')
            if foundation:
                require(g1.integer(event['remaining'], 1, 2), 'invalid stopped batch size')
            pending.clear()
            phase = 'next'
        elif event.get('rejected') is True:
            require(not foundation and phase == 'proposal' and event['sessionId'] == sid, 'unexpected binding failure')
        elif kind == 'rejected':
            require((event['attempt'],event['iteration']) == (attempts,iteration), 'unexpected rejection')
            if phase == 'generation-rejected':
                require(event['reason'] == 'ProviderGenerationRejected' and event.get('rule') == generation_rule
                        and event.get('shape') is None, 'unbound provider generation rejection')
            else:
                require(phase in (('decision', 'invalid') if foundation else ('proposal','decision','invalid')) and event['reason']
                        and event['reason'] != 'ProviderGenerationRejected', 'unexpected rejection')
            controlled_rejection = event['reason'] in ('ControlContract', 'InsufficientEvidence')
            if treatment and treatment.version >= 3:
                verify_rejection(event, treatment, phase, final_only, response, cursors, observations, event_subjects)
            elif controlled_rejection:
                require(treatment and treatment.controlled and phase == 'decision' and event['argumentErrors'] is None,
                        'unexpected controlled rejection')
                if treatment.version >= 2:
                    require('gateCandidate' not in event and 'gateControl' not in event, 'unexpected legacy gate input')
                    verify_control_rejection(event, treatment.state, treatment.exposed)
                else:
                    require(event['reason'] == 'InsufficientEvidence' and 'controlInput' not in event,
                            'legacy controlled rejection cannot be reconstructed')
                    g1.validate_decision(event['gateCandidate'], 'Finalize', exposed_views(), incident['namespace'])
                    update(treatment.state, event['gateControl'], event['gateCandidate'], treatment.exposed, gate_failure=True)
            else:
                require(not any(k in event for k in ('controlInput', 'gateCandidate', 'gateControl')),
                        'controlled inputs on an unrelated rejection')
                if treatment and event['reason'] == 'FinalizationOnly':
                    verify_finalization_only(event, phase, final_only)
            if treatment and treatment.version < 3:
                require('validationStage' not in event and 'bindingTools' not in event, 'unexpected current rejection fields')

            if foundation:
                correction_options = g1.feedback_options(event)
            phase = 'correction'
        elif kind == 'terminalDecision':
            decision = event['decision']
            if treatment:
                treatment.decision(event, decision)
            if foundation:
                intent = decision['intent']
                require(phase == 'decision' and event['iteration'] == iteration and intent in ('Finalize', 'Abstain'),
                        'invalid terminal transition')
                g1.validate_decision(decision, intent, exposed_views(), incident['namespace'])
                candidate = decision['diagnosis']
                assertions = event.get('assertions')
                require((intent == 'Finalize' or assertions == []) and
                        g1.typed_assertions(assertions, exposed_views(), incident['namespace'], legacy),
                        'invalid terminal typed assertion')
                g1.terminal_decision(result, incident, decision)
                phase = 'done'
                continue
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
    if foundation:
        require(not cancelled_collection or (result['outcome'], result['terminationReason']) in (
            ('Cancelled', 'Requested'), ('BudgetExceeded', 'Deadline')), 'cancelled collection has an incompatible outcome')
        require(current is None and attempts == end['attempts'] and admitted == end['toolsUsed'] == result['admittedTools']
                and len(calls) == end['executedTools'] == end['recordedTools'] == result['startedTools'] == result['recordedTools'],
                'Foundation terminal accounting mismatch')
        if phase == 'stalled':
            require((result['outcome'], result['terminationReason']) == termination, 'stall termination mismatch')
        if treatment and result['terminationReason'] not in ('Requested', 'Deadline'):
            require(not treatment.pending_progress, 'missing final progress record')
        if phase != 'done':
            admission_reason = planned[1] if planned is not None and not divert_correction else None
            if shared:
                reason = result['terminationReason']
                if phase == 'correction' and final_only and planned is None and (
                        start.get('budgetVersion') == 7 or attempts == start['dispatchLimit'] or iteration in corrected_iterations or
                        len(corrected_iterations) >= 2 or end['elapsedMs'] > 135000 or spent_output + completion_limit > output_limit):
                    termination = ('InvalidModelResponse', 'InvalidFinalDecision')
                if result['outcome'] == 'BudgetExceeded' and reason not in (
                        'Deadline', 'ReportedTokenOverrun', 'ReportedCompletionOverrun'):
                    require(admission_reason is not None and reason == admission_reason,
                            'shared budget stop differs from reconstructed admission')
            if not shared and phase in ('next', 'correction') and result['terminationReason'] in (
                    'ContextBudgetExceeded', 'TokenBudgetExhausted'):
                require(iteration < 12 if phase == 'next' else
                        iteration not in corrected_iterations and len(corrected_iterations) < 2,
                        'inadmissible next decision')
                next_context = dict(incident=incident, views=expected_views, feedback=None,
                                    iteration=iteration + (phase == 'next'), remainingToolRequests=20-admitted,
                                    remainingOperations=60-operations)
                if handle_pilot:
                    next_context['podHandles'] = g1.pod_handles(sid, expected_views, incident['namespace'])
                estimate = min(g1.next_estimate(start, next_context, feedback)
                               for feedback in (correction_options if phase == 'correction' else [None]))
                if estimate > start['inputLimit']:
                    admission_reason = 'ContextBudgetExceeded'
                elif spent_input + estimate > 60000 or spent_output + completion_limit > output_limit:
                    admission_reason = 'TokenBudgetExhausted'
            g1.technical_terminal(result, incident, phase, termination, corrected_iterations, iteration, attempts,
                                  admitted, operations, admission_reason, end['elapsedMs'], failure_reason)
        begin, finish = timestamp(start['started']), timestamp(end['ended'])
        require(begin <= finish, 'terminal timestamp precedes start')
        return begin, finish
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
    elif sys.argv[1:] == ['--offline-foundation-fixture']:
        from foundation_trace import verify_fixtures
        verify_fixtures(sys.stdin)
    elif len(sys.argv) == 5 and sys.argv[1] == '--foundation-journal':
        journal, incident, result = map(Path, sys.argv[2:])
        trace(journal.read_bytes(), parse_json(incident.read_bytes()), parse_json(result.read_bytes()), foundation=True)
        print('Verified G1 artifact integrity and decision contracts.')
    else:
        main(*map(Path, sys.argv[1:]))
