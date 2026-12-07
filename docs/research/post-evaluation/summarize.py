"""Generate sanitized technical datasets and an optional private blinded snapshot."""
import argparse
from collections import Counter
import csv
from html import escape
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from statistics import median
import sys
import tempfile

sys.path.insert(0, str(Path.cwd()))
from recommendation import inputs, preparation
from recommendation.live import save, save_json
from treatment_trace import transport_statement
from verify_first_investigation import Projection
import run

ROOT, HERE = run.ROOT, run.HERE
FIELDS = ('input', 'output', 'reasoning', 'cached', 'cacheWrite')
CRITERIA = {
    'S01': 'Restore Backend desired replicas from zero to one. Verify replica availability and Ready endpoints.',
    'S02': 'Restore the Backend Deployment readiness HTTP path to /health/ready on port 8080, retaining baseline period 3 seconds and failure threshold 3. Verify rollout, readiness and endpoint recovery.',
    'S03': 'Restore the Backend Service selector app=backend and verify matching Ready endpoints.',
    'S04': 'Restore the API BACKEND_BASE_URL reference to key BACKEND_BASE_URL in ConfigMap api-config. Verify rollout, local readiness and effective configuration.',
}
IDENTITY = re.compile(r'\b(?:gpt[- ]6(?:\.2)?(?:[- ]sol)?|qwen(?:[/ -]qwen)?(?:3\.8[- ]27b)?|openai|groq|B1|C1)\b', re.I)


def clean(value):
    if isinstance(value, str):
        return IDENTITY.sub('[identity withheld]', value)
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, dict):
        return {IDENTITY.sub('[identity withheld]',k): clean(v) for k,v in value.items()}
    return value


def usage_fields(usages):
    data = {}
    for key in FIELDS:
        values = [entry[key] for entry in usages if entry and type(entry.get(key)) is int]
        data[key] = sum(values) if values else ''
        data[key+'Reported'] = len(values)
    return data


def public_entity(root):
    if not root:
        return ''
    kind, name = root['kind'], root['name']
    if name in ('api','backend'):
        return f'{kind}/{name}'
    workload = next((app for app in ('api','backend') if name.startswith(app+'-')), None)
    return f'{kind}/{workload} member' if workload else f'{kind}/[name withheld]'



def diagnostic(folder, row, review, attempts):
    session = folder/'session'
    if not (session/'export.sha256').exists():
        return
    packet, meta = inputs.load_export(session/'export.json', (session/'export.sha256').read_text().strip(),
                                      with_metrics=True)
    records = [json.loads(line) for line in (session/'agent.jsonl').read_text().splitlines()]
    result = run.get(session/'reader.stdout')
    metrics = meta['investigationMetrics']
    terminal = next((r for r in reversed(records) if r.get('type') == 'terminalDecision'), {})
    requests = [r for r in records if r.get('type')=='request']
    rejected = [r for r in records if r.get('type')=='rejected']
    context = json.loads(json.loads(requests[-1]['body'])['messages'][1]['content']) if requests else {}
    acquired = {r['evidenceId']: r for r in records if all(k in r for k in ('source','rows','evidenceId'))}
    def transport_refs(views):
        refs = set()
        for view in views:
            projected = Projection(view)
            projected.origin = acquired.get(view.get('evidenceId'))
            if projected.origin and 'execution' in projected.origin and transport_statement(projected):
                refs.add(view['viewId'])
        return refs

    visible_transport = set()
    for request in requests:
        request_context = json.loads(json.loads(request['body'])['messages'][1]['content'])
        visible_transport |= transport_refs(request_context['views'])
    transport = transport_refs(packet['views'])
    refs = {ref for claim in meta['claims'] for ref in claim['evidenceViews']}
    control = [r for r in rejected if r['reason']=='ControlContract']
    departure = [r for r in records if r.get('type')=='reserveFinal']
    root = result.get('rootCauseEntity') or {}
    assessment = (terminal.get('control') or {}).get('assessment') or {}
    terminal_symptoms = set(assessment.get('symptomViews', []))
    terminal_mechanisms = set(assessment.get('mechanismViews', []))
    rejected_transport = []
    for decision in control:
        proposed = (decision.get('controlInput') or {}).get('control') or {}
        references = {v for u in proposed.get('updates',[]) for field in ('support','refute') for v in u.get(field,[])}
        rejected_transport.append(references & visible_transport)
    def template_exposed(views, workload):
        return any(v['source'].get('tool')=='get_deployment' and v['source'].get('name')==workload
                   and any(item.get('readiness') or item.get('environment') for item in v['rows']) for v in views)

    contexts = [json.loads(json.loads(request['body'])['messages'][1]['content']) for request in requests]
    terminal_tools = sorted({v['source']['tool'] for v in packet['views']})
    cited_tools = sorted({v['source']['tool'] for v in packet['views'] if v['viewId'] in refs})
    submitted_tools = sum(len(r.get('submitted',r['decision']).get('toolRequests',[]))
                          for r in records if r.get('type')=='proposedTools')
    row.update(terminalTools='|'.join(terminal_tools), citedTools='|'.join(cited_tools),
               submittedTools=submitted_tools,
               backendTemplateAcquired=template_exposed(acquired.values(),'backend'),
               backendTemplateTerminal=template_exposed(packet['views'],'backend'),
               apiTemplateTerminal=template_exposed(packet['views'],'api'),
               peakEstimatedInput=max((r['estimate'] for r in requests),default=None),
               finalEstimatedInput=requests[-1]['estimate'] if requests else None,
               peakUnpackedEntries=max((len(c.get('evidenceIndex',[])) for c in contexts),default=0),
               finalizationOnlyPosts=sum('Investigate' not in c['allowedIntents'] for c in contexts),
               entity=public_entity(root), category=result.get('faultCategory'),
               seconds=round(metrics['elapsedMs']/1000,3) if metrics['elapsedMs'] is not None else '',
               confirmedResponses=metrics['responses'], toolRequests=metrics['tools'], **metrics['operations'],
               estimatedInput=metrics['inputEstimate'], rejected=len(rejected), controlRejections=len(control),
               distinctControlRules=len({IDENTITY.sub('',r.get('rule','')) for r in control}),
               corrections=sum(bool(json.loads(json.loads(r['body'])['messages'][1]['content']).get('feedback'))
                               for r in requests),
               finalizationReserves=len(departure), withheldBatches=sum(bool(r.get('withheld')) for r in departure),
               observedViews=len(acquired), terminalViews=len(packet['views']), citedViews=len(refs),
               terminalUnpackedIndexEntries=len({v['viewId'] for v in context.get('evidenceIndex',[])}
                                                - {v['viewId'] for v in packet['views']}),
               emptyObservations=sum(not v['rows'] for v in acquired.values()),
               unavailableObservations=sum(v['status']=='Unavailable' for v in acquired.values()),
               visibleTransportViews=len(visible_transport), terminalTransportViews=len(transport),
               citedTransportViews=len(transport & refs),
               controlSymptomTransportViews=len(transport & terminal_symptoms),
               controlMechanismTransportViews=len(transport & terminal_mechanisms),
               transportRelatedControlRejections=sum(bool(r) for r in rejected_transport),
               repeatedTransportReference=bool(len(rejected_transport)>1 and set.intersection(*rejected_transport)))
    usage = []
    outcomes = {r['attempt']:r for r in records if r.get('type') in ('response','attemptFailure')}
    for request, request_context in zip(requests,contexts):
        receipt = outcomes.get(request['attempt'], {})
        reported = receipt.get('usage')
        usage.append(reported)
        attempts.append(dict(slot=row['slot'], attempt=request['attempt'], provider=row['provider'],
                             confirmed=receipt.get('type')=='response', status=receipt.get('status'),
                             estimatedInput=request['estimate'],
                             intentPhase='|'.join(request_context['allowedIntents']),
                             contextViews=len(request_context['views']),
                             contextIndexEntries=len(request_context.get('evidenceIndex',[])),
                             correction=bool(request_context.get('feedback')),
                             elapsedMs=receipt.get('durationMs'), **usage_fields([reported])))
    row.update(usage_fields(usage), postReservations=metrics['requests'])
    if metrics['requests'] != metrics['responses']:
        row['posts'] = None
    review.update(observations=packet['views'], symptom=packet['incident']['symptom'],
                  output={k:result.get(k) for k in ('rootCauseEntity','faultCategory','causalMechanism','factualClaims',
                                                  'limitations','alternativeHypotheses')},
                  submittedAssertions=terminal.get('assertions') if result['outcome']=='Diagnosed' else None)


def recommendation(folder, row, review, attempts):
    output = run.get(folder/'result.json')
    result, packet = output['planning'], output['input']
    intent, proposal = result.get('intent'), result.get('proposal') or {}
    action = intent.get('action') if isinstance(intent, dict) else None
    public_action = action if action in (*preparation.v3.ACTIONS, 'NoAction') else ('Unsupported' if intent is not None else '')
    row.update(intentEmitted=intent is not None, proposalPrepared=bool(proposal), selectedAction=public_action,
               parameters=json.dumps(proposal['parameters'],sort_keys=True) if proposal else '',
               target='/'.join(proposal['target'][k] for k in ('kind','name')) if proposal else '',
               recoveryChecks='|'.join(proposal['verification']) if proposal else '',
               preparationOutcome=('Constructed' if proposal else 'NoProposal' if intent else 'NoIntent'),
               confirmedResponses=result.get('confirmedResponses', 0), **usage_fields(result.get('reportedUsage') or []))
    receipt_path = folder/('path-b/planner' if row['variant']=='B' else 'planner')/'01-response.json'
    if receipt_path.is_file():
        receipt = run.get(receipt_path)
        row['seconds'] = receipt.get('elapsedSeconds')
        attempts.append(dict(slot=row['slot'], attempt=1, provider=row['provider'], confirmed='http' in receipt,
                             status=receipt.get('http'),
                             elapsedMs=round(1000*row['seconds'],3) if row['seconds'] is not None else '',
                             **usage_fields([receipt.get('reportedUsage')])))
    review.update(observations=packet['views'], symptom=packet['incident']['symptom'],
                  diagnosticInput=packet['diagnosis'],
                  output=dict(originalIntent=result.get('intent'), operationalProposal=result.get('proposal')))


def csv_file(path, data):
    fields = list(dict.fromkeys(k for row in data for k in row))
    with path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)


def blind(reviews):
    folder = Path(tempfile.mkdtemp(prefix='assessment-', dir=ROOT))
    cases = folder/'records'
    cases.mkdir()
    mapping = {}
    for slot, review in reviews.items():
        key = secrets.token_hex(16)
        raw_projection = json.dumps(review, ensure_ascii=True).encode()
        record_path = cases/f'{key}.json'
        save_json(record_path, dict(clean(review), reviewId=key))
        source_manifest = ROOT/slot/'artifacts.sha256'
        mapping[key] = dict(slot=slot, originalProjectionSha256=inputs.digest(raw_projection),
                            blindedRecordSha256=inputs.digest(record_path.read_bytes()),
                            sourceManifestSha256=inputs.digest(source_manifest.read_bytes())
                            if source_manifest.exists() else None)
    save(folder/'rubric.md', (ROOT/'rubric.md').read_bytes())
    save(folder/'HANDOFF.md', (HERE/'HANDOFF.md').read_bytes())
    run.seal(folder)
    save_json(ROOT/f'{folder.name}-mapping.json', mapping)
    print(folder)


def combined_blind(reviews, checkpoint):
    original = ROOT/'assessment-nd4zzupy'
    run.verify(original)
    if inputs.digest((original/'artifacts.sha256').read_bytes()) != checkpoint['originalAssessmentManifest']:
        raise ValueError('Original assessor snapshot differs from continuation freeze')
    mapping_path = ROOT/f'{original.name}-mapping.json'
    previous = run.get(mapping_path)
    by_slot = {item['slot']:key for key,item in previous.items()}
    if len(previous)!=len(by_slot) or set(by_slot)!=set(reviews):
        raise ValueError('Original review IDs do not cover the frozen assignment roster')
    path = Path(tempfile.mkdtemp(prefix='day120-assessment-',dir=ROOT))
    cases = path/'records'
    cases.mkdir()
    mapping = {}
    pending = {r['slot'] for r in checkpoint['pending']}
    for slot, review in reviews.items():
        key = by_slot[slot]
        original_record = original/'records'/f'{key}.json'
        prior_digest = inputs.digest(original_record.read_bytes())
        if prior_digest != previous[key]['blindedRecordSha256']:
            raise ValueError('Original record differs from its custody mapping')
        output = cases/original_record.name
        if slot not in pending:
            shutil.copyfile(original_record,output)
        else:
            review_type = review.get('kind')
            if review_type=='diagnosis':
                disposition = review['disposition']
                review = dict(review, disposition=
                    'Output available' if disposition=='Diagnosed' else
                    'Abstained investigation' if disposition=='Inconclusive' else
                    'Incomplete investigation' if review.get('output') else 'Missing diagnostic output')
            save_json(output,dict(clean(review),reviewId=key))
        source = ROOT/slot/'artifacts.sha256'
        mapping[key] = dict(slot=slot,previousRecordSha256=prior_digest,
                            finalRecordSha256=inputs.digest(output.read_bytes()),
                            projectionSha256=inputs.digest(json.dumps(review,ensure_ascii=True).encode()),
                            sourceManifestSha256=inputs.digest(source.read_bytes()) if source.exists() else None)
    if (original/'rubric.md').read_bytes() != (ROOT/'rubric.md').read_bytes():
        raise ValueError('Original rubric differs from the frozen rubric')
    save(path/'rubric.md',(ROOT/'rubric.md').read_bytes())
    save(path/'HANDOFF.md',(HERE/'HANDOFF.md').read_bytes())
    dimensions = {
        'diagnosis': ('entity','category','mechanism','decisiveEvidence','materialClaimGrounding','abstentionAppropriateness'),
        'recommendation': ('intent','target','parameters','rationaleGrounding','risk','historicalPreconditions',
                           'affectedApplicationVerification','unaffectedWorkloadVerification'),
    }
    template = []
    for key,item in sorted(mapping.items()):
        kind = reviews[item['slot']]['kind']
        template.append(dict(reviewId=key,outcome=None,dimensions=dict.fromkeys(dimensions[kind]),
                             evidenceReferences=[],justification='',
                             groundedDiagnosticAccuracy=None,fullRecommendationCorrectness=None))
    save_json(path/'ratings-template.json',template)
    for output in cases.glob('*.json'):
        payload = run.get(output)
        if payload['reviewId']!=output.stem or set(payload)&{'provider','treatment','policy','slot','path','planning','assignment'}:
            raise ValueError('Review projection includes identifiers outside the assessor contract')
    run.seal(path,'SHA256SUMS')
    save_json(ROOT/f'{path.name}-mapping.json',mapping)
    for output in path.rglob('*'):
        if output.is_file():
            output.chmod(0o400)
    cases.chmod(0o500)
    path.chmod(0o500)
    print(path,flush=True)


def figure(rows):
    groups = [
        ('Diagnostic B1', [r for r in rows if r['variant']=='B1']),
        ('Diagnostic C1', [r for r in rows if r['variant']=='C1']),
        ('Planner Qwen', [r for r in rows if r['provider']=='groq']),
        ('Planner Sol', [r for r in rows if r['provider']=='openai' and r['block'].startswith('Planner')]),
    ]
    dispositions = (
        ('Admitted / Policy accepted', '#287163', lambda r: r.get('admission')=='Admitted' or r['outcome']=='PolicyAccepted'),
        ('Other recorded outcome', '#bc6535', lambda r: r['outcome'] not in
         ('Unstarted','Unresolved','BlockedProviderHold','BlockedMatchedProviderHold',
          'BlockedBudget','BlockedDiagnosticIntegrity','HistoricalIdentityUnavailable','PolicyAccepted') and r.get('admission')!='Admitted'),
        ('Blocked / Unstarted', '#a7b2c2', lambda r: r['outcome'] in
         ('Unstarted','Unresolved','BlockedProviderHold','BlockedMatchedProviderHold','BlockedBudget','BlockedDiagnosticIntegrity')),
        ('Ineligible', '#e4e9ef', lambda r: r['eligible']=='no'),
    )
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="780" height="286" viewBox="0 0 780 286" role="img">',
           '<title>Day 1.19 technical outcomes by experiment arm</title>',
           '<rect width="780" height="286" fill="#ffffff"/>',
           '<g fill="#17283c" font-family="sans-serif" font-size="15">',
           '<text x="20" y="30" font-size="21" font-weight="bold">Day 1.19 technical outcomes</text>']
    for i, (name, group) in enumerate(groups):
        y, x = 54 + 37*i, 175
        svg.append(f'<text x="20" y="{y+17}">{name} (n={len(group)})</text>')
        for label, color, match in dispositions:
            count = sum(match(r) for r in group)
            width = count*34
            if count:
                svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="24" fill="{color}"><title>{escape(label)}: {count}</title></rect>')
                fill = '#17283c' if color in ('#a7b2c2','#e4e9ef') else '#fff'
                svg.append(f'<text x="{x+width/2}" y="{y+17}" text-anchor="middle" fill="{fill}">{count}</text>')
                x += width
    for i, (label, color, _) in enumerate(dispositions):
        x, y = 20 + (i%2)*360, 215 + (i//2)*25
        svg += [f'<rect x="{x}" y="{y}" width="12" height="12" fill="{color}"/>',
                f'<text x="{x+19}" y="{y+11}" font-size="13">{escape(label)}</text>']
    svg += ['<text x="20" y="274" font-size="12">Denominator = assigned slots. Demonstration excluded. Independent semantic scores pending.</text>',
            '</g></svg>']
    (HERE/'technical-outcomes.svg').write_text('\n'.join(svg)+'\n')


def planner_latency_figure(rows):
    pairs = list(dict.fromkeys(r['pair'] for r in rows if r['eligible']=='yes'))
    by_pair = {pair: {r['provider']:r.get('seconds') for r in rows if r['pair']==pair}
               for pair in pairs}
    upper = max(5, max((seconds for pair in by_pair.values() for seconds in pair.values() if seconds), default=0))
    upper = 5*(int(upper/5)+1)
    height = 118 + 25*len(pairs)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="{height}" viewBox="0 0 760 {height}" role="img">',
        '<title>Planner provider response latency on matched evidence packets</title>',
        '<rect width="100%" height="100%" fill="#fff"/>',
        '<g fill="#17283c" font-family="sans-serif" font-size="13">',
        '<text x="20" y="30" font-size="21" font-weight="bold">Planner latency by historical packet</text>',
        '<text x="20" y="51">Circles show Qwen and squares show Sol. Seconds from POST dispatch to receipt.</text>',
    ]
    origin, width = 145, 575
    for value in range(0,upper+1,5):
        x = origin + width*value/upper
        svg.append(f'<path d="M {x} 65 V {height-45}" stroke="#d7dee7"/>')
        svg.append(f'<text x="{x}" y="{height-23}" text-anchor="middle">{value} s</text>')
    for i, pair in enumerate(pairs):
        y = 76+25*i
        svg.append(f'<text x="20" y="{y+4}">{pair.replace("P", "R", 1)}</text>')
        groq, sol = (by_pair[pair].get(provider) for provider in ('groq','openai'))
        x = {provider:origin+width*seconds/upper
             for provider,seconds in by_pair[pair].items() if isinstance(seconds,(int,float))}
        if groq is not None and sol is not None:
            svg.append(f'<path d="M {x["groq"]} {y} H {x["openai"]}" stroke="#a7b2c2" stroke-width="2"/>')
        if 'groq' in x:
            svg.append(f'<circle cx="{x["groq"]}" cy="{y}" r="5" fill="#287163"><title>Qwen {groq:.2f} s</title></circle>')
        if 'openai' in x:
            svg.append(f'<rect x="{x["openai"]-4}" y="{y-4}" width="8" height="8" fill="#bc6535"><title>Sol {sol:.2f} s</title></rect>')
        if not x:
            svg.append(f'<text x="{origin+8}" y="{y+4}" fill="#536679">No latency recorded</text>')
    svg.append('</g></svg>')
    (HERE/'planner-latency.svg').write_text('\n'.join(svg)+'\n')



def aggregate(rows):
    usage = {k:[r[k] for r in rows if type(r.get(k)) in (int,float)] for k in (*FIELDS,'seconds')}
    return dict(assigned=len(rows), eligible=sum(r['eligible']=='yes' for r in rows),
                outcomes=dict(Counter(r['outcome'] for r in rows)),
                postsFromFullyReconciledAssignments=sum(r['posts'] for r in rows if type(r['posts']) is int),
                confirmedResponses=sum(r.get('confirmedResponses',0) for r in rows),
                postReservations=sum(r.get('postReservations',r['posts'] or 0) for r in rows),
                unknownPostCount=sum(type(r['posts']) is not int for r in rows),
                accountedMicroUsd=sum(r['microUsd'] for r in rows),
                consumption={k:dict(n=len(v), sum=sum(v), median=median(v), range=[min(v),max(v)])
                             for k,v in usage.items() if v},
                semanticQualityAdjustedDenominator=None)


def preview(report):
    """Preserve every section of the sealed report and place the advisory before uncertainty."""
    parts = re.split(r'(?m)(?=^## )', report.read_text())
    uncertainty = next(i for i, section in enumerate(parts) if section.splitlines()[0]=='## Remaining uncertainty')
    section = parts.pop(uncertainty)
    metrics = next(i for i, value in enumerate(parts) if value.splitlines()[0]=='## Investigation metrics')
    parts.insert(metrics, section)
    print(''.join(parts), end='')



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blind', action='store_true')
    parser.add_argument('--continuation', action='store_true', help='Use Day 1.19.1 receipts and retain original dispositions')
    parser.add_argument('--preview', type=Path, help='Reorder the local Markdown report for a defense preview')
    args = parser.parse_args()
    if args.preview:
        preview(args.preview)
        return
    run.verify(ROOT, 'freeze.sha256')
    oracle = run.get(run.FORMAL/'oracle.json')
    technical, attempts, reviews = [], [], {}
    assignments = run.rows()
    checkpoint, pending, original_rows, recorded = None, set(), {}, {}
    if args.continuation:
        continuity = ROOT/'continuation-v1'
        run.verify(continuity,'continuation-freeze.sha256')
        if (continuity/'artifacts.sha256').exists():
            run.verify(continuity)
        checkpoint = run.get(continuity/'checkpoint.json')
        pending = {r['slot'] for r in checkpoint['pending']}
        prior_csv = subprocess.check_output(['git','show','c2f587f:docs/research/post-evaluation/execution.csv'],text=True)
        original_rows = {r['slot']:r for r in csv.DictReader(prior_csv.splitlines())}
        for slot,item in checkpoint['original'].items():
            run.verify(ROOT/slot)
            if inputs.digest((ROOT/slot/'artifacts.sha256').read_bytes()) != item['manifestSha256']:
                raise ValueError('Original assignment was changed')
        recorded = {p.stem:run.get(p)['outcome'] for p in (continuity/'dispositions').glob('*.json')
                    if not p.stem.endswith('-failure')}
    holds = {}
    for assignment in assignments:
        folder = ROOT/assignment['slot']
        if (folder/'artifacts.sha256').exists():
            run.verify(folder)
            if run.get(folder/'status.json').get('stopProvider'):
                holds[assignment['provider']] = assignment
    for assignment in assignments:
        name = assignment['slot']
        folder = ROOT/name
        diag = name.startswith('D') and assignment['block']!='Demonstration'
        outcome = ('HistoricalIdentityUnavailable' if assignment['eligible']=='no' else
                   'Unresolved' if folder.exists() else 'Unstarted')
        if checkpoint:
            if outcome=='Unstarted':
                outcome = recorded.get(name,'Unstarted')
        else:
            hold = assignment['provider'] in holds
            matched_hold = any(r['pair']==assignment['pair'] and r['provider'] in holds for r in assignments)
            if outcome=='Unstarted' and (hold or matched_hold):
                outcome = 'BlockedProviderHold' if hold else 'BlockedMatchedProviderHold'
        row = dict(assignment, outcome=outcome, posts=0 if not folder.exists() else '',
                   microUsd=run.maximum(assignment) if folder.exists() else 0)
        if checkpoint:
            row.update(cohort='continuation' if name in pending else 'original',
                       originalDisposition=original_rows[name]['outcome'])
        ref = dict(oracle[assignment['scenario']])
        if not diag:
            ref['remediation'] = CRITERIA[assignment['scenario']]
            ref['commonChecks'] = 'Include a successful item lookup and health of the unaffected workload.'
        review = dict(kind='diagnosis' if diag else 'recommendation', caseReference=ref)
        if (folder/'artifacts.sha256').exists():
            run.verify(folder)
            row.update(run.get(folder/'status.json'))
            if diag:
                diagnostic(folder, row, review, attempts)
            elif (folder/'result.json').is_file():
                recommendation(folder, row, review, attempts)
        if diag:
            review['disposition'] = row['outcome']
        elif (review.get('output') or {}).get('originalIntent') is None:
            review['disposition'] = {
                'HistoricalIdentityUnavailable': 'Missing output. Required historical identity unavailable.',
                'Unstarted': 'Missing output. Assignment unstarted.',
                'Unresolved': 'Missing output. Execution custody unresolved.',
                'BlockedProviderHold': 'Missing output. Assignment unstarted after a provider hold.',
                'BlockedMatchedProviderHold': 'Missing output. Assignment unstarted after a provider hold.',
                'BlockedDiagnosticIntegrity': 'Missing output. Assignment unavailable.',
                'BlockedBudget': 'Missing output. Assignment unavailable.',
                'DesignatedDiagnosisUnavailable': 'Missing output. Diagnostic input unavailable.',
            }.get(row['outcome'], 'Missing assessable model output.')
        else:
            review['disposition'] = 'Output available'
        reviews[name] = review
        technical.append(row)
    if checkpoint:
        cohort_by_slot = {r['slot']:r['cohort'] for r in technical}
        for attempt in attempts:
            attempt['cohort'] = cohort_by_slot[attempt['slot']]
    csv_file(HERE/'execution.csv', technical)
    figure(technical)
    csv_file(HERE/'provider-attempts.csv', attempts)
    consistency = []
    for scenario in CRITERIA:
        for treatment in ('B1','C1'):
            a,b = [r for r in technical if r['scenario']==scenario and r['variant']==treatment]
            consistency.append(dict(scenario=scenario, treatment=treatment,
                **{f'{key}R{index}': r.get(key,'') for index,r in enumerate((a,b),1)
                   for key in ('outcome','termination','entity','category','toolRequests','controlRejections',
                               'finalizationReserves','terminalTransportViews','backendTemplateTerminal','citedTools',
                               'input','output','seconds')}))
    csv_file(HERE/'consistency.csv', consistency)
    planner_rows = [r for r in technical if r['block'].startswith('Planner')]
    planner_latency_figure(planner_rows)
    pairs = []
    for name in dict.fromkeys(r['pair'] for r in planner_rows):
        pair = [r for r in planner_rows if r['pair']==name]
        pair.sort(key=lambda r:r['provider'])
        pairs.append(dict(pair=name, scenario=pair[0]['scenario'], path=pair[0]['variant'],
                          eligible=pair[0]['eligible'], **{
            f'{r["provider"]}_{key}':r.get(key,'') for r in pair
            for key in ('outcome','selectedAction','intentEmitted','proposalPrepared','posts','input','output',
                        'seconds','microUsd')}))
    csv_file(HERE/'planner-pairs.csv', pairs)
    summary = {block: aggregate([r for r in technical if r['block']==block])
               for block in dict.fromkeys(r['block'] for r in technical)}
    summary['diagnosticByTreatment'] = {
        treatment: aggregate([r for r in technical if r['variant']==treatment]) for treatment in ('B1','C1')
    }
    summary['plannerByRoundPathProvider'] = {
        f'{block} / {path} / {provider}': aggregate([r for r in planner_rows if
           (r['block'],r['variant'],r['provider'])==(block,path,provider)])
        for block,path,provider in dict.fromkeys((r['block'],r['variant'],r['provider']) for r in planner_rows)
    }
    if checkpoint:
        summary['cohorts'] = {cohort: {
            'diagnostics': aggregate([r for r in technical if r['variant'] in ('B1','C1')
                                      and r['cohort']==cohort]),
            'matchedPlanner': aggregate([r for r in planner_rows if r['cohort']==cohort]),
            'demonstration': aggregate([r for r in technical if r['block']=='Demonstration'
                                        and r['cohort']==cohort]),
        } for cohort in ('original','continuation')}
        summary['accounting'] = dict(priorMicroUsd=checkpoint['priorMicroUsd'],
            cumulativeMicroUsd=sum(r['microUsd'] for r in technical),
            remainingMicroUsd=checkpoint['budgetMicroUsd']-sum(r['microUsd'] for r in technical),
            continuedReservations=sum(r.get('postReservations',r['posts'] or 0) for r in technical
                                      if r['cohort']=='continuation'))
    (HERE/'metrics.json').write_text(json.dumps(summary, indent=2)+'\n')
    if args.blind:
        if checkpoint:
            run.verify(ROOT/'continuation-v1')
            combined_blind(reviews,checkpoint)
        else:
            blind(reviews)


if __name__ == '__main__':
    os.umask(0o077)
    main()
