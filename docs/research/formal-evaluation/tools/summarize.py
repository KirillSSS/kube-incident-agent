"""Reconcile trial assignments against sealed private receipts without publishing payloads."""
import base64
from collections import Counter
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0,str(Path.cwd()))
from recommendation.inputs import digest, investigation_metrics, load_export, parse_json
from verify_first_investigation import trace

ROOT=Path.cwd()
STATE=Path.home()/'.local/state/kube-incident-agent'
DAY=STATE/'day115'
FORMAL=DAY/'formal'
OUT=ROOT/'docs/research/formal-evaluation/data'
G5={'sol': DAY/'g5-sol-resume', 'qwen':DAY/'g5-qwen'}
HISTORICAL=(
    ('D1.6-live','S03','day16-focused-live-01/A-01'),
    ('D1.9-live','S03','day19-qwen-high-01/session'),
    ('D1.11-live','S03','day111-sol-b1-01/session'),
    ('D1.12-live','S03','day112-sol-b1-01/session'),
    ('D1.14-live','S01','day114-sol-b1-s01-01/session'))
TOKENS=('input','output','reasoning','cached','cacheWrite')


def get(path):
    return parse_json(path.read_bytes())


def update(name, write):
    path = OUT / name
    with NamedTemporaryFile(mode='w', dir=OUT, encoding='utf-8', newline='', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    temporary.replace(path)


def emit(name, data):
    update(name, lambda stream: stream.write(json.dumps(data, ensure_ascii=True, indent=2) + '\n'))


def csv_file(name, rows):
    if not rows:
        return
    def write(stream):
        fields = list(dict.fromkeys(key for row in rows for key in row))
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

    update(name, write)


def verify(session):
    manifest=session/'artifacts.sha256'
    if manifest.exists():
        subprocess.run(['sha256sum','--strict','--quiet','-c',manifest.name],cwd=session,check=True)
    if (session/'export.json').exists():
        pin=(session/'export.sha256').read_text().strip()
        load_export(session/'export.json',pin)
        export=get(session/'export.json')
        raw=base64.b64decode(export['journal'],validate=True)
        if raw!=(session/'agent.jsonl').read_bytes():
            raise ValueError(f'export mismatch {session.name}')
    else:
        raw=(session/'agent.jsonl').read_bytes()
        result=get(session/'result.json')
        trace(raw,get_first(raw)['incident'],result,foundation=True)
    return raw


def get_first(raw):
    return parse_json(raw.splitlines()[0])


def markers(view):
    source = view['source']
    found = set()
    for row in view['rows']:
        ident = row.get('identity') or {}
        if source['tool'] == 'probe_http' and source.get('endpoint') == 'item' and row.get('statusCode') is not None:
            found.add(f"{source['target']} item HTTP {row['statusCode']}")
        if row.get('kind') == 'Deployment' and ident.get('name') == 'backend' and row.get('desired') == 0:
            found.add('Backend desired replicas zero')
        if row.get('kind') == 'Service' and ident.get('name') == 'backend' and row.get('appSelector') == 'unavailable-backend':
            found.add('Backend Service selector mismatch observed')
        if source['tool'] == 'get_service_endpoints' and source.get('name') == 'backend':
            if row.get('endpointCount') == 0:
                found.add('Backend EndpointSlice records zero endpoints')
            if (row.get('conditions') or {}).get('ready') is False:
                found.add('Backend EndpointSlice lists an unready endpoint')
        if (row.get('readiness') or {}).get('path') == '/readiness-missing':
            found.add('Configured Backend readiness path observed')
        if (source['tool'] == 'get_events' and row.get('reason') == 'Unhealthy'
                and '404' in (row.get('message') or '')):
            found.add('Kubernetes readiness event reports HTTP 404')
        if source['tool'] == 'get_container_logs':
            fields = row.get('fields') or {}
            error = fields.get('errorCategory')
            if (fields.get('service') == 'api' and fields.get('operation') == 'backend_lookup'
                    and error in ('dns','connection') and
                    (fields.get('upstreamHost') or '').startswith('catalog-upstream-unavailable.')):
                found.add(f'API log records {error} for faulty upstream')
        if isinstance(row.get('environment'), list) and any(
                e.get('name') == 'BACKEND_BASE_URL' and 'catalog-upstream-unavailable.' in (e.get('value') or '')
                for e in row['environment']):
            found.add('Faulty literal API upstream observed')
    return sorted(found)


def diag(slot, scenario, session, phase):
    raw=verify(session)
    records=list(map(parse_json, raw.splitlines()))
    journal=investigation_metrics(raw)
    start,end=records[0],records[-1]
    result=end['result']
    requests=[]
    observations={}
    attempt_rows=[]
    requested = Counter()
    admitted = Counter()
    executed = Counter()
    interventions=[]
    request_no=0
    visible_status = {}
    citations={ref for claim in result['factualClaims'] for ref in claim['evidenceViews']}
    replies={r['attempt']:r for r in records if r.get('type') in ('response','attemptFailure')}
    for entry in records:
        typ=entry.get('type')
        if typ=='request':
            req=parse_json(entry['body'])
            ctx=parse_json(req['messages'][1]['content'])
            request_no=entry['attempt']
            visible_status.update({view['viewId']:view['status'] for view in ctx['views']})
            reply=replies.get(request_no,{})
            usage=reply.get('usage') or {}
            attempt_rows.append(dict(slot=slot,phase=phase,provider=journal['provider'],model=journal['model'],
                 attempt=request_no,iteration=entry['iteration'],admissionEstimate=entry['estimate'],
                 reservedCompletion=req['max_completion_tokens'],phaseIntent=ctx['allowedIntents'],
                 delivery='ConfirmedResponse' if 'status' in reply else 'Uncertain',
                 http=reply.get('status'),finish=reply.get('finish',reply.get('reason')),
                 durationMs=reply.get('durationMs'),reportedModel=reply.get('reportedModel'),
                 **{key:usage.get(key) for key in TOKENS}))
            requests.append(dict(attempt=request_no, iteration=ctx['iteration'], intents=ctx['allowedIntents'],
                                 viewCount=len(ctx['views']), indexed=len(ctx['evidenceIndex']),
                                 retained=len(ctx.get('retainViews',[])),
                                 equivalentIndexEntries=sum('sameProjectionAs' in item for item in ctx['evidenceIndex']),
                                 recoverableIndexEntries=sum('recoverWith' in item for item in ctx['evidenceIndex']),
                                 feedback=bool(ctx['feedback']),
                                 replan=ctx.get('replan'), ids={v['viewId'] for v in ctx['views']}))
        elif typ=='toolStart':
            executed[entry['tool']['tool']]+=1
        elif typ in ('proposedTools','reserveFinal','rejected','progress','terminalDecision'):
            if typ == 'proposedTools':
                admitted.update(r['request']['tool'] for r in entry['decision']['toolRequests'])
                requested.update(r['request']['tool'] for r in entry.get('submitted', entry['decision'])['toolRequests'])
            elif typ == 'reserveFinal' and entry.get('withheld'):
                requested.update(r['request']['tool'] for r in entry['withheld']['toolRequests'])
            elif typ == 'rejected' and entry.get('bindingTools'):
                requested.update(tool['tool'] for tool in entry['bindingTools'])
            if typ=='progress' and entry.get('streak')==0:
                continue
            control = entry.get('control') or (entry.get('controlInput') or {}).get('control') or {}
            support_statuses = []
            for item in control.get('updates',[]):
                status = item['status']
                if status in ('Supported','Contradicted'):
                    refs = item['support'] if status == 'Supported' else item['refute']
                    support_statuses.append(dict(hypothesisStatus=status,
                                                 citedStatuses=[visible_status.get(ref,'Unseen') for ref in refs]))
            interventions.append(dict(attempt=request_no,type=typ,reason=entry.get('reason'),
                                      stage=entry.get('validationStage'),streak=entry.get('streak'),
                                      withheld=bool(entry.get('withheld')),
                                      hypothesisStatuses=[h['status'] for h in control.get('updates',[])],
                                      supportObservationStatuses=support_statuses))
        if 'source' in entry and 'evidenceId' in entry:
            observations[entry['evidenceId']] = entry
    exposed = {}
    evidence_attempts = {}
    for entry in records:
        if entry.get('type') != 'request':
            continue
        body = parse_json(entry['body'])
        ctx = parse_json(body['messages'][1]['content'])
        for view in ctx['views']:
            ref = view['viewId']
            exposed[ref] = view
            evidence_attempts.setdefault(ref, []).append(entry['attempt'])

    collected = []
    unexposed = []
    for evidence_id, observation in observations.items():
        seen_markers = set()
        for view in exposed.values():
            if view['evidenceId'] == evidence_id:
                seen_markers.update(markers(view))
        hidden = set(markers(observation)) - seen_markers
        if hidden:
            unexposed.append(dict(tool=observation['source']['tool'], status=observation['status'], markers=sorted(hidden)))
        for ref, view in exposed.items():
            if view['evidenceId'] != evidence_id:
                continue
            collected.append(dict(tool=view['source']['tool'], status=view['status'], markers=markers(view),
                                  exposedAtAttempts=evidence_attempts[ref], retainedInLast=ref in requests[-1]['ids'],
                                  cited=ref in citations))
        if not any(view['evidenceId'] == evidence_id for view in exposed.values()):
            collected.append(dict(tool=observation['source']['tool'], status=observation['status'],
                                  markers=markers(observation), exposedAtAttempts=[], retainedInLast=False, cited=False))
    entity = result['rootCauseEntity']
    entity_label = None
    if entity:
        name = entity['name']
        if entity['kind'] == 'Pod':
            name = next((app + ' member' for app in ('api','backend') if name.startswith(app + '-')), name)
        entity_label = f"{entity['kind']}/{name}"
    metric=dict(slot=slot,phase=phase,scenario=scenario,provider=journal['provider'],model=journal['model'],
                effort=journal['effort'],treatment=journal['treatment'],budgetVersion=start.get('budgetVersion'),
                terminal=result['outcome'],reason=result['terminationReason'],admitted=result['outcome']=='Diagnosed',
                diagnosedEntity=entity_label,category=result.get('faultCategory'),
                durationMs=journal['elapsedMs'],dispatchReservations=len(requests),
                confirmedResponses=journal['responses'],logicalIterations=len({r['iteration'] for r in requests}),
                correctionPosts=sum(r['feedback'] for r in requests),tools=journal['executedTools'],
                **journal['operations'],estimatedInput=journal['inputEstimate'],
                **{f'reported{key.title()}': journal['tokens'][key]['total'] if journal['tokens'][key] else None for key in TOKENS},
                missingCoreUsage=sum(row['input'] is None or row['output'] is None for row in attempt_rows),
                verification='independent journal trace', journalSha256=digest(raw))
    last=next((r for r in records[::-1] if r.get('type')=='response'),None)
    episode=dict(slot=slot,scenario=scenario,phase=phase,typedToolRequests=dict(requested),
                 admittedToolRequests=dict(admitted),executedTools=dict(executed),unexposedStoredMarkers=unexposed,
                 observations=collected,trajectory=[{k:v for k,v in r.items() if k!='ids'} for r in requests],
                 controls=interventions,terminalReason=metric['reason'],
                 lastAccountedInput=last.get('accountedInput') if last else None,
                 lastAccountedOutput=last.get('accountedOutput') if last else None,
                 aggregateEstimatedInputLimit=start['maxInput'],aggregateCompletionLimit=start['maxOutput'])
    return metric,attempt_rows,episode


def cross_run(diagnostics):
    groups = {}
    for trial in diagnostics:
        if trial['phase'] == 'historical-development':
            continue
        key = (trial['phase'], trial['model'], trial['scenario'], trial['treatment'])
        groups.setdefault(key, []).append(trial)
    results = []
    for key, trials in groups.items():
        phase, model, scenario, treatment = key
        entities = Counter(trial['diagnosedEntity'] for trial in trials if trial['admitted'])
        categories = Counter(trial['category'] for trial in trials if trial['admitted'])
        outcomes = Counter(trial['reason'] for trial in trials)
        doses = [trial['dispatchReservations'] for trial in trials]
        tokens = [trial['reportedOutput'] for trial in trials if trial['missingCoreUsage'] == 0
                  and trial['reportedOutput'] is not None]
        results.append(dict(phase=phase, configuration=model, scenario=scenario, treatment=treatment,
                            verifiedTrials=len(trials), admitted=sum(entities.values()),
                            entityCounts=json.dumps(entities, sort_keys=True),
                            categoryCounts=json.dumps(categories, sort_keys=True),
                            terminalCounts=json.dumps(outcomes, sort_keys=True),
                            minPosts=min(doses), maxPosts=max(doses),
                            minKnownCompletion=min(tokens, default=None), maxKnownCompletion=max(tokens, default=None),
                            comparableRepeatedSample=len(trials) > 1))
    return results


def diagnostic_denominators(assignments, execution, diagnostics):
    by_slot = {item['slot']:item for item in execution}
    results = {item['slot']:item for item in diagnostics}
    groups = {}
    for row in assignments:
        if row['phase'] == 'formal' and row['configuration'] != 'planner':
            key = row['block'], row['scenario'], row['arm']
            groups.setdefault(key, []).append(row['slot'])
    table = []
    for (block, scenario, arm), names in groups.items():
        eligible = [name for name in names if by_slot[name]['eligible'] is True]
        admitted = [name for name in eligible if results.get(name,{}).get('admitted')]
        known = [name for name in eligible if name in results]
        covered = len(admitted)
        unknown = len(eligible) - len(known)
        denominator = len(eligible)
        table.append(dict(block=block, scenario=scenario, treatment=arm, assigned=len(names),
                          eligible=denominator, admitted=covered, independentScoresAvailable=0,
                          coverageLower=covered / denominator if denominator else None,
                          coverageUpper=(covered + unknown) / denominator if denominator else None,
                          gdaLower=0.0 if denominator else None,
                          gdaUpper=(covered + unknown) / denominator if denominator else None))
    return table


def spending(diagnostics, planner_slots):
    rows = []
    for trial in diagnostics:
        provider = trial['provider']
        inp = trial['reportedInput']
        out = trial['reportedOutput']
        cache_read = trial['reportedCached']
        cache_write = trial['reportedCachewrite']
        missing = trial['missingCoreUsage'] != 0
        estimate_30m = estimate_12h = None
        allocation = 0.645 if provider == 'openai' else 0.2224
        if inp is not None and out is not None and not missing:
            if provider == 'openai':
                held = (inp * 5 + out * 10) / 10**6
                if cache_read is not None and cache_write is not None and cache_read + cache_write <= inp:
                    fresh = inp - cache_read - cache_write
                    estimate_30m = (fresh * 2 + cache_read * 0.1 + cache_write * 2.5 + out * 10) / 10**6
                    estimate_12h = (fresh * 2 + cache_read * 0.1 + cache_write * 5 + out * 10) / 10**6
            else:
                held = estimate_30m = estimate_12h = (inp * 0.8 + out * 4) / 10**6
        else:
            held = allocation
        active_design = trial['phase'] in ('development','formal')
        rows.append(dict(slot=trial['slot'], phase=trial['phase'], provider=provider, model=trial['model'],
                         reservationUsd=allocation if active_design else None,
                         conservativeAccountedUsd=held if active_design else None,
                         listEstimate30mUsd=round(estimate_30m, 8) if estimate_30m is not None else None,
                         listEstimate12hUsd=round(estimate_12h, 8) if estimate_12h is not None else None,
                         verifiedBillingUsd=None, knownUsage=not missing))
    for trial in planner_slots:
        inp, out = trial.get('input'), trial.get('output')
        charge = (inp * 0.8 + out * 4) / 10**6 if None not in (inp,out) else None
        rows.append(dict(slot=trial['slot'], phase='formal', provider='groq', model='qwen/qwen3.8-27b',
                         reservationUsd=0.022, conservativeAccountedUsd=0.022 if charge is None else charge,
                         listEstimate30mUsd=charge, listEstimate12hUsd=charge, verifiedBillingUsd=None,
                         knownUsage=charge is not None))
    return rows


def main():
    diagnostic=[]
    receipts=[]
    mechanisms=[]
    problems=[]
    for name,scenario,path in HISTORICAL:
        try:
            row, attempts, episode=diag(name,scenario,STATE/path,'historical-development')
        except (ValueError,OSError,subprocess.CalledProcessError,KeyError,TypeError) as error:
            problems.append(dict(slot=name,type=type(error).__name__,reason='historical receipt requires independent inspection'))
            continue
        diagnostic.append(row); receipts.extend(attempts); mechanisms.append(episode)
    planner=[]
    execution=[]
    with (OUT/'assignments.csv').open() as stream:
        rows=list(csv.DictReader(stream))
    for row in rows:
        name,configuration,phase=row['slot'],row['configuration'],row['phase']
        path=G5[configuration]/name if phase=='development' else FORMAL/name
        session=path/'session' if phase=='formal' else path
        disposition=dict(slot=name,eligible='pending',executed=False,disposition='unstarted',reason=None,
                         maximumAssignedPosts=int(row['max_posts']),reservedPosts=None,confirmedResponses=None)
        if configuration == 'qwen' and phase == 'formal' and not path.exists() and (FORMAL/'qwen-diagnostic-hold.json').is_file():
            disposition.update(eligible=False, reason='ConditionalQwenReadinessHold')
        if configuration=='planner':
            if (path/'status.json').is_file():
                status=get(path/'status.json')
                disposition.update(eligible=status['eligible'],reason=status['outcome'],
                                   executed=(path/'planner/01-reserved.json').exists(),disposition=status['execution'])
                if (path/'operator.json').is_file():
                    result=get(path/'operator.json')['planning']
                    proposal=result.get('proposal') or {}
                    response=path/'planner/01-response.json'
                    receipt=get(response) if response.exists() else {}
                    planner.append(dict(slot=name,source=row['source'],path=row['arm'],policy=result['status'],
                                       action=proposal.get('action'),physical=result.get('physicalDispatches'),
                                       confirmed=result.get('confirmedResponses'),duration=receipt.get('elapsedSeconds'),
                                       **{key:(receipt.get('reportedUsage') or {}).get(key) for key in TOKENS}))
                    disposition.update(reservedPosts=result.get('dispatchReservations'),confirmedResponses=result.get('confirmedResponses'))
                    if result['status']=='PlanningFailed':
                        disposition['disposition']='failed'
            elif (path/'reservation.json').is_file():
                disposition.update(disposition='incomplete',reason='UnreconciledPlannerReservation')
        elif (session/'artifacts.sha256').is_file() and (session/'admission.json').is_file():
            try:
                metric,attempts,episode=diag(name,row['scenario'],session,phase)
            except (ValueError,OSError,subprocess.CalledProcessError,KeyError,TypeError):
                disposition.update(executed=True,disposition='incomplete',reason='UnverifiedArtifacts')
            else:
                status_path = path / 'status.json'
                metric['fullWorkflowSeconds'] = get(status_path).get('fullWorkflowSeconds') if status_path.is_file() else None
                diagnostic.append(metric)
                receipts.extend(attempts)
                mechanisms.append(episode)
                disposition.update(eligible=True,executed=True,
                    disposition='completed' if metric['reason'] in ('ModelFinalized','ModelAbstained') else 'failed',
                    reason=metric['reason'],reservedPosts=metric['dispatchReservations'],confirmedResponses=metric['confirmedResponses'])
        elif (session/'diagnostic-reservation.json').exists():
            disposition.update(executed=True,disposition='incomplete',reason='ActiveOrUnreconciledDiagnosticReceipt')
        elif (session/'inject-reservation.json').exists():
            disposition.update(disposition='incomplete',reason='InjectionOrPreflightRequiresReview')
        execution.append(disposition)
    emit('diagnostics.json',diagnostic)
    emit('mechanisms.json',mechanisms)
    emit('reconciliation-notes.json',problems)
    csv_file('diagnostics.csv',diagnostic)
    csv_file('provider-attempts.csv',receipts)
    csv_file('execution.csv',execution)
    csv_file('recommendations.csv',planner)
    csv_file('expenditure.csv',spending(diagnostic,planner))
    csv_file('cross-run-consistency.csv',cross_run(diagnostic))
    csv_file('diagnostic-denominators.csv',diagnostic_denominators(rows,execution,diagnostic))
    by_slot = {item['slot']:item for item in execution}
    pairs = []
    for pair in dict.fromkeys(row['pair'] for row in rows):
        first, second = [row for row in rows if row['pair'] == pair]
        left, right = (by_slot[row['slot']] for row in (first,second))
        pairs.append(dict(pair=pair,block=first['block'],scenario=first['scenario'],round=first['round'],
                          firstArm=first['arm'],firstDisposition=left['disposition'],firstReason=left['reason'],
                          secondArm=second['arm'],secondDisposition=right['disposition'],secondReason=right['reason']))
    csv_file('pairs.csv',pairs)
    summary={}
    for row,execution_row in zip(rows,execution):
        group=row['block'] if row['phase']=='formal' else 'g5-'+row['configuration']
        counts=summary.setdefault(group,Counter())
        counts['assigned']+=1
        counts[execution_row['disposition']]+=1
        counts['eligible']+=execution_row['eligible'] is True
        counts['executed']+=execution_row['executed']
    counts = ('assigned','eligible','executed','completed','failed','incomplete','unstarted')
    summary = {block: {key: values[key] for key in counts} for block, values in summary.items()}
    emit('matrix-counts.json', summary)
    print(json.dumps(summary,indent=2))
    print('Historical reconciliation issues:',problems)


if __name__=='__main__':
    main()
