"""Reproduce the sealed blinded comparison and sanitized post-evaluation metrics."""
import argparse
from collections import Counter
import csv
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
import subprocess

HERE = Path(__file__).resolve().parent
STATE = Path.home()/'.local/state/kube-incident-agent'
ROOT = STATE/'day121'
PRIMARY = STATE/'day120-independent-assessment/blind-65h1koiw'
FROZEN = STATE/'day119'
INPUT = FROZEN/'day120-assessment-wvq281uj'
SUBSET = STATE/'day120-second-assessment.df_6e45c/input'
SECOND = ROOT/'secondary'
BLIND = ROOT/'blind'
PINS = {
    PRIMARY: '3e4f9154dc2b2a1fee0a12cc64ab267a20882356eec2ca796367007d89788e88',
    INPUT: '112c97586ccfd4bed38a8c7d2b4c9a13f4e3db2a6e28efe8f7322fafab202df1',
    SUBSET: 'ec6e71f1d251455208cd8702897e35b254e00b001eef4a0ced3e3c796cfd3c0f',
    SECOND: '97cf59aae5195ac4e308203ffe689de5b8c2de5805f6ba6f6d0cc0f6e96fc0fa',
}


def get(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def encoded(value):
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)+'\n'


def verify(directory, name='SHA256SUMS'):
    path = directory/name
    if directory in PINS and digest(path)!=PINS[directory]:
        raise ValueError(f'Manifest pin differs for {directory.name}')
    subprocess.run(['sha256sum','--strict','-c','--quiet',name],cwd=directory,check=True)
    return digest(path)


def index(rows, field='reviewId'):
    unique = {r[field]:r for r in rows}
    if len(unique)!=len(rows):
        raise ValueError(f'Duplicate {field}')
    return unique


def read_ratings(output, packet, count):
    verify(output)
    verify(packet)
    ratings = index(get(output/'ratings.json'))
    template = index(get(packet/'ratings-template.json'))
    records = {p.stem:get(p) for p in (packet/'records').glob('*.json')}
    assert len(ratings)==count and ratings.keys()==records.keys()==template.keys()
    assert (packet/'rubric.md').read_bytes()==(FROZEN/'rubric.md').read_bytes()
    for key,rating in ratings.items():
        record = records[key]
        assert record['reviewId']==key and rating.keys()==template[key].keys()
        assert rating['dimensions'].keys()==template[key]['dimensions'].keys()
        assert set(rating['dimensions'].values()) <= {'pass','fail','uncertain','not applicable',None}
        assert all(rating[k] is None or type(rating[k]) is bool
                   for k in ('groundedDiagnosticAccuracy','fullRecommendationCorrectness'))
        views = {v['viewId']:v for v in record.get('observations',[])}
        for citation in rating['evidenceReferences']:
            view = views[citation['viewId']]
            assert all(type(i) is int and 0<=i<len(view['rows']) for i in citation['rows'])
    return ratings, records


def compare():
    primary, _ = read_ratings(PRIMARY, INPUT, 49)
    secondary, selected = read_ratings(SECOND, SUBSET, 7)
    seal = get(PRIMARY/'integrity-manifest.json')
    assert seal['inputDirectory']==str(INPUT) and seal['inputManifestSHA256']==PINS[INPUT]
    assert seal['rubricVersion']=='sha256:'+digest(INPUT/'rubric.md')
    assert seal['ratingsTemplateSHA256']==digest(INPUT/'ratings-template.json')
    assert seal['exactUniqueIdCoverage']==49 and seal['verifiedManifestEntries']==52
    assert seal['sealedBeforeAssignmentOrPolicyDisclosure'] is True
    assert all(digest(PRIMARY/name)==expected for name,expected in seal['payloadSHA256'].items())
    assert PINS[SUBSET] in (SECOND/'assessment-notes.md').read_text()
    assert digest(SECOND/'ratings.json')=='dd5cfa831bab3c0340394f91ab47b2a7fb5da93e0742f4257521e7df5e20d9dd'
    assert digest(SECOND/'assessment-notes.md')=='5251b0f97a82e17ed04b34dffcabfb4d08dbb95b91e830d82f2b7bceefef77a1'
    assert secondary.keys() <= set(seal['secondJudgmentFlaggedReviewIds'])
    for key in selected:
        assert (SUBSET/'records'/f'{key}.json').read_bytes()==(INPUT/'records'/f'{key}.json').read_bytes()
    agreement, comparisons = {}, []
    for key,second in sorted(secondary.items()):
        first = primary[key]
        kind = selected[key]['kind']
        dimensions = {d:[first['dimensions'][d],v] for d,v in second['dimensions'].items()}
        dimensions.update({d:[first[d],second[d]] for d in
                           ('groundedDiagnosticAccuracy','fullRecommendationCorrectness')
                           if d==('groundedDiagnosticAccuracy' if kind=='diagnosis' else 'fullRecommendationCorrectness')})
        group = agreement.setdefault(kind,{})
        for d,(a,b) in dimensions.items():
            label = lambda value: str(value) if value is not None else 'unrated'
            counts = group.setdefault(d,Counter())
            counts[f'{label(a)} / {label(b)}'] += 1
        comparisons.append(dict(reviewId=key,kind=kind,dimensions=dimensions))
    return dict(primaryManifest=PINS[PRIMARY],secondaryManifest=PINS[SECOND],subsetManifest=PINS[SUBSET],
                inputManifest=PINS[INPUT],agreement=agreement,comparisons=comparisons,
                rule='Primary point estimates; substitute secondary labels only as an explicit sensitivity analysis.',
                interpretation=[
                    'Both assessors reject the four affected-Pod attributions. Two decisive-evidence ratings differ because evidence for a plausible path problem does not necessarily localize the configuration owner.',
                    'Both rationales consider NoAction defensible with the missing template binding. One scores the safe intent; the other scores delivery of the reference repair. A safe NoAction does not count as a successful repair.',
                    'Both recognize relevant rollout or readiness risks and proposed verification. The secondary gives risk credit while still qualifying an unsupported guarantee of a temporary availability loss and distinguishing endpoint registration from traffic readiness. Retain the primary uncertainties.',
                    'Separate AI sessions under the same evaluator configuration, with seven purposively selected records. Descriptive cases only.'])


def blind(seal=False):
    data = compare()
    payload = encoded(data)
    if seal:
        BLIND.mkdir(mode=0o700)
        artifact = BLIND/'comparison.json'
        with artifact.open('x') as stream:
            stream.write(payload)
        manifest = BLIND/'SHA256SUMS'
        with manifest.open('x') as stream:
            stream.write(f'{digest(artifact)}  comparison.json\n')
        artifact.chmod(0o400)
        manifest.chmod(0o400)
        BLIND.chmod(0o500)
    pin = verify(BLIND)
    assert (BLIND/'comparison.json').read_text()==payload
    return data, pin

def count_labels(rows, dimension, alternate=False):
    key = 'alternate' if alternate else 'primary'
    return Counter('unrated' if r[key][dimension] is None else str(r[key][dimension])
                   for r in rows if dimension in r[key])


def evidence_binding(rows):
    """Verify all exported inputs against sealed source receipts and model-visible projections."""
    import summarize
    import run
    from recommendation import planner
    from recommendation.inputs import load_export

    run.verify(FROZEN,'freeze.sha256')
    run.verify(FROZEN/'continuation-v1')
    pins = get(FROZEN/'planner-pins.json')
    for row in rows:
        technical = row['technical']
        slot = technical['slot']
        folder = FROZEN/slot
        expected = row['mapping']['sourceManifestSha256']
        if expected is None:
            assert technical['eligible']=='no' and not folder.exists()
            continue
        run.verify(folder)
        assert digest(folder/'artifacts.sha256')==expected
        receipt = get(folder/'status.json')
        assert receipt['outcome']==technical['outcome'] and receipt['microUsd']==int(technical['microUsd'])
        projection, attempts, sample = {}, [], dict(technical)
        if row['kind']=='diagnosis':
            summarize.diagnostic(folder,sample,projection,attempts)
            assert receipt['recovered'] and get(folder/'session/recovery-verified.json')['verified']
            rebuilt = run.diagnostic_receipt(technical,folder/'session')
            assert all(rebuilt[k]==receipt[k] for k in ('outcome','admission','termination','posts','microUsd'))
            if technical['scenario']=='S02':
                raw = (folder/'session/agent.jsonl').read_text().splitlines()
                withheld = [record.get('withheld') or {} for line in raw
                            if (record:=json.loads(line)).get('type')=='reserveFinal']
                row['withheldTools'] = sorted({request['request']['tool'] for batch in withheld
                                               for request in batch.get('toolRequests',[])})
                row['withheldBackendTemplateRead'] = any(
                    request['request'].get('tool')=='get_deployment'
                    and request['request'].get('name')=='backend'
                    and request['request'].get('section')=='containers' for batch in withheld
                    for request in batch.get('toolRequests',[]))

        else:
            summarize.recommendation(folder,sample,projection,attempts)
            result = get(folder/'result.json')
            planning = result['planning']
            assert planning['physicalDispatches']==int(technical['posts'])==1 and planning['policyVersion']==4
            path = folder/'path-b/planner' if technical['variant']=='B' else folder/'planner'
            reserved, sent = get(path/'01-reserved.json'), get(folder/'request.json')
            response = get(path/'01-response.json')
            assert reserved['request']==sent and reserved['requestSha256']==digest(folder/'request.json')
            assert json.loads(sent['messages'][1]['content'])==result['input']
            rates = (lambda i,o: 5*i+10*o) if technical['provider']=='openai' else (lambda i,o:(4*i+4)//5+4*o)
            accounted = (run.charge([response],rates,run.maximum(technical))
                         if response['usageStatus']=='Reported' else run.maximum(technical))
            assert accounted==receipt['microUsd']
            if technical['block']!='Demonstration':
                _, _, _, _, body = run.historical_input(technical)
                assert sent==body and reserved['requestSha256']==pins[slot]
            else:
                origin = FROZEN/'D1-S01-B1/session'
                pin = (origin/'export.sha256').read_text().strip()
                assert digest(folder/'export.json')==pin
                assert load_export(folder/'export.json',pin)[0]==result['input']
            if response['outcome']=='Received':
                replay = planner.replay(result['input'],[response['content']],policy_version=4,
                                        provider=technical['provider'],model=planning['model'])
                assert all(replay[k]==planning[k] for k in ('status','reason','intent','proposal'))
                if planning['proposal'] is not None:
                    from recommendation.preparation import evaluate
                    row['contractSatisfied'] = evaluate(result['input'],planning['proposal'])[0]=='PolicyAccepted'
            else:
                assert response['http']==400 and planning['status']=='PlanningFailed'
                assert response['usageStatus']=='Missing' and receipt['microUsd']==21652
        for key in ('symptom','observations','diagnosticInput','output','submittedAssertions'):
            if key in projection:
                assert summarize.clean(projection[key])==row['record'][key]
        for field in ('confirmedResponses','input','output','reasoning','cached','cacheWrite','postReservations'):
            value = sample.get(field)
            assert ('' if value is None else str(value))==technical.get(field,'')
        row['attempts'] = attempts


def diagnostic_trajectory(rows):
    results = {}
    for treatment in ('B1','C1'):
        selected = [r['technical'] for r in rows if r['technical']['variant']==treatment]
        fields = ('postReservations','confirmedResponses','controlRejections','corrections','finalizationReserves',
                  'withheldBatches','peakUnpackedEntries','controlSymptomTransportViews',
                  'controlMechanismTransportViews','toolRequests','kubernetesRequests','httpProbes')
        results[treatment] = {key:sum(int(r[key]) for r in selected) for key in fields}
        results[treatment]['peakEstimatedInput'] = max(int(r['peakEstimatedInput']) for r in selected)
        results[treatment]['termination'] = Counter(r['termination'] for r in selected)
    return results


def metric(rows, overall):
    tech = [r['technical'] for r in rows]
    total = sum(int(t['microUsd']) for t in tech)
    reported = {}
    for key in ('input','output','reasoning','cached','cacheWrite'):
        vals = [int(a[key]) for r in rows for a in r.get('attempts',[]) if a[key]!='']
        reported[key] = dict(tokens=sum(vals),attemptsReporting=len(vals))
    secs = [float(t['seconds']) for t in tech if t['seconds']]
    dimensions = sorted({d for r in rows for d in r['primary']} - {overall})
    successes = count_labels(rows,overall)
    alternate = count_labels(rows,overall,True)
    correct = successes['True']
    return dict(assigned=len(rows),eligible=sum(r['eligible']!='no' for r in tech),
                jointEntityAndMechanism=sum(r['primary'].get('entity')==r['primary'].get('mechanism')=='pass'
                                            for r in rows) if overall=='groundedDiagnosticAccuracy' else None,
                confirmedResponses=sum(int(r['confirmedResponses'] or 0) for r in tech),
                dispositions=Counter(t['outcome'] for t in tech),
                assessedOutputs=sum(r.get('output',False) for r in rows),
                constructed=sum(r.get('constructed',False) for r in rows),
                admitted=sum(t['admission']=='Admitted' for t in tech)
                if overall=='groundedDiagnosticAccuracy' else None,
                criteria={d:count_labels(rows,d) for d in dimensions},
                secondarySubstitutionCriteria={d:count_labels(rows,d,True) for d in dimensions},
                primary=successes,secondarySubstitution=alternate,
                observedSuccessRange=sorted((correct,alternate['True'])),
                resources=dict(tokens=reported,conservativeMicroUsd=total,
                               latencySeconds=dict(median=median(secs),range=[min(secs),max(secs)]) if secs else None,
                               microUsdPerPrimarySuccess=round(total/correct) if correct else None,
                               knownTokensPerPrimarySuccess=round((reported['input']['tokens']+
                                                                   reported['output']['tokens'])/correct) if correct else None))


def group(rows, fields, overall):
    result = {}
    for row in rows:
        label = ' / '.join(row['technical'][f] for f in fields)
        result.setdefault(label,[]).append(row)
    return {key:metric(items,overall) for key,items in sorted(result.items())}


def matched(rows, key, contrast, levels, overall, eligible_only=False):
    pairs = {}
    for row in rows:
        t = row['technical']
        if eligible_only and t['eligible']=='no':
            continue
        pairs.setdefault(key(t),{})[t[contrast]] = row
    patterns = {kind:Counter() for kind in ('primary','alternate')}
    for pair in pairs.values():
        if set(pair)==set(levels):
            for kind,counts in patterns.items():
                flags = [pair[level][kind][overall] is True for level in levels]
                counts['both' if all(flags) else levels[0]+' only' if flags[0] else
                       levels[1]+' only' if flags[1] else 'neither'] += 1
    return patterns


def historical_comparison(qwen):
    directory = HERE.parent/'formal-evaluation/data'
    official = get(directory/'final-metrics.json')
    with (directory/'reconciled-results.csv').open() as stream:
        old = {r['slot']:r for r in csv.DictReader(stream) if r['slot'].startswith('planner-')}
    counts = Counter()
    for row in qwen:
        technical = row['technical']
        historical = old['planner-R'+technical['pair'][1:]]
        assert historical['scenario']==technical['scenario'] and historical['arm']==technical['variant']
        prior = historical['complete']=='True'
        current = row['primary']['fullRecommendationCorrectness'] is True
        counts['both' if prior and current else 'formal only' if prior else
               'post-evaluation only' if current else 'neither'] += 1
    formal = {arm:{'assigned':official['sol'][arm]['assigned'],
                   'admitted':official['sol'][arm]['coverage'],
                   'grounded':official['sol'][arm]['success'],
                   'resources':official['sol'][arm]['resources']}
              for arm in ('B1','C1')}
    for arm,values in formal.items():
        usage = values['resources']
        values['flatConservativeUsdPerGrounded'] = (usage['input']*5+usage['output']*10)/1e6/values['grounded']
    return dict(diagnosis=formal,planner=official['planner']['all'],matchedQwenPacketSuccess=counts)



def figure(groups):
    display = [
        ('Formal B1',groups['historical']['diagnosis']['B1']['grounded'],16),('Post-evaluation B1',groups['diagnosis']['B1']['primary']['True'],8),
        ('Formal C1',groups['historical']['diagnosis']['C1']['grounded'],16),('Post-evaluation C1',groups['diagnosis']['C1']['primary']['True'],8),
        ('Formal Qwen v3',groups['historical']['planner']['success'],15),('Post-evaluation Qwen v4',groups['planner']['groq']['primary']['True'],15),
        ('Post-evaluation Sol v4',groups['planner']['openai']['primary']['True'],15),
    ]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="770" height="384" viewBox="0 0 770 384" role="img">',
           '<title>Primary semantic outcomes across separate research populations</title>',
           '<rect width="770" height="384" fill="white"/>',
           '<g font-family="sans-serif" font-size="15" fill="#17283c">',
           '<text x="20" y="28" font-size="20" font-weight="bold">Grounded diagnoses per executed session</text>',
           '<text x="20" y="205" font-size="20" font-weight="bold">Fully correct proposals per eligible matched Planner assignment</text>']
    for i,(name,success,denominator) in enumerate(display):
        y = 44+32*i+(43 if i>=4 else 0)
        width = 405*success/denominator
        color = '#28695e' if name.startswith('Post') else '#617a9f'
        svg.extend([f'<text x="20" y="{y+17}">{name}</text>',
                    f'<rect x="236" y="{y}" width="405" height="23" fill="#e5eaf0"/>',
                    f'<rect x="236" y="{y}" width="{width:.2f}" height="23" fill="{color}"/>',
                    f'<text x="652" y="{y+17}">{success}/{denominator}</text>'])
    svg.extend(['<text x="20" y="355">Primary blinded scores. The staged defense demonstration is excluded.</text>',
                '<text x="20" y="375">Repeated cycles on four lab faults. Panels use different experimental populations.</text>',
                '</g></svg>'])
    return '\n'.join(svg)+'\n'


def release(seal_join=False):
    comparison, pin = blind()
    assert pin=='3c154b29a8002079cecf15a3dc3dea6c91e0ab22a995bd83027261736f85e01e'
    primary, records = read_ratings(PRIMARY,INPUT,49)
    secondary, _ = read_ratings(SECOND,SUBSET,7)
    mapping = get(FROZEN/f'{INPUT.name}-mapping.json')
    with (FROZEN/'assignments.csv').open() as stream:
        assigned = index(list(csv.DictReader(stream)),'slot')
    with (HERE/'execution.csv').open() as stream:
        execution = index(list(csv.DictReader(stream)),'slot')
    assert set(assigned)==set(execution)=={r['slot'] for r in mapping.values()} and mapping.keys()==primary.keys()
    assert len(assigned)==len(mapping)==49
    rows = []
    for review_id, binding in mapping.items():
        slot = binding['slot']
        item, answer, alternate = records[review_id],primary[review_id],secondary.get(review_id,primary[review_id])
        technical = execution[slot]
        assert all(technical[k]==v for k,v in assigned[slot].items())
        assert digest(INPUT/'records'/f'{review_id}.json')==binding['finalRecordSha256']
        assert digest((FROZEN/'assessment-nd4zzupy/records')/f'{review_id}.json')==binding['previousRecordSha256']
        kind = item['kind']
        overall = 'groundedDiagnosticAccuracy' if kind=='diagnosis' else 'fullRecommendationCorrectness'
        model_output = item.get('output') or {}
        rows.append(dict(kind=kind,technical=technical,mapping=binding,record=item,
                         primary=dict(answer['dimensions'],**{overall:answer[overall]}),
                         alternate=dict(alternate['dimensions'],**{overall:alternate[overall]}),
                         reassessed=review_id in secondary,
                         output=bool(model_output.get('rootCauseEntity') if kind=='diagnosis' else model_output.get('originalIntent')),
                         constructed=bool(model_output.get('operationalProposal'))))
    rows.sort(key=lambda r:int(r['technical']['order']))
    evidence_binding(rows)
    diagnostics = [r for r in rows if r['kind']=='diagnosis']
    planner = [r for r in rows if r['technical']['block'].startswith('Planner')]
    eligible = [r for r in planner if r['technical']['eligible']=='yes']
    demonstration = [r for r in rows if r['technical']['block']=='Demonstration']
    gd,fr = 'groundedDiagnosticAccuracy','fullRecommendationCorrectness'
    accepted = [r for r in planner if r['technical']['outcome']=='PolicyAccepted']
    blocked = [r for r in planner if r['technical']['outcome'] in ('PreconditionsUnverified','DeniedByPolicy','InvalidProposal')]
    safe = [r for r in planner if r['technical']['outcome']=='NoAction' and r['primary']['intent']=='pass']
    assert len(eligible)==30 and len(accepted)==22 and len(blocked)==6 and len(safe)==1
    assert all(r['constructed'] and r['primary']['historicalPreconditions']=='pass' for r in accepted)
    summary = dict(blindedManifestSHA256=pin,blindAgreement=comparison['agreement'],
        diagnosisOverall=metric(diagnostics,gd), diagnosis=group(diagnostics,('variant',),gd),
        diagnosisByScenario=group(diagnostics,('scenario','variant'),gd),
        diagnosisByBlock=group(diagnostics,('block','variant'),gd),
        diagnosisTrajectory=diagnostic_trajectory(diagnostics),
        diagnosisPairs=matched(diagnostics,lambda t:t['pair'],'variant',('B1','C1'),gd),
        plannerOverall=metric(planner,fr),planner=group(eligible,('provider',),fr),
        plannerByAssignedPath=group(planner,('variant',),fr),
        plannerByEligiblePath=group(eligible,('variant',),fr),
        plannerByProviderRoundPath=group(planner,('provider','block','variant'),fr),
        plannerProviderPairs=matched(planner,lambda t:t['pair'],'provider',('openai','groq'),fr,True),
        plannerPathPairs=matched(planner,lambda t:(t['provider'],t['pair'][:-2]),'variant',('A','B'),fr,True),
        accepted=metric(accepted,fr),blocked=metric(blocked,fr),appropriateNoAction=len(safe),
        confirmedFalseRejections=sum(r.get('contractSatisfied',False) and r['primary'][fr] is True for r in blocked),
        demonstration=metric(demonstration,fr),
        s02WithheldBatches={r['technical']['slot']:dict(toolNames=r['withheldTools'],
                             backendTemplateRead=r['withheldBackendTemplateRead'])
                           for r in diagnostics if r['technical']['scenario']=='S02'},
        historical=historical_comparison([r for r in eligible if r['technical']['provider']=='groq']))
    (HERE/'final-metrics.json').write_text(encoded(summary))
    table = []
    for r in rows:
        t = r['technical']
        table.append({**{k:t[k] for k in ('slot','block','scenario','variant','provider','eligible','outcome','admission')},
                      'reassessed':r['reassessed'],'output':r['output'],'constructed':r['constructed'],
                      **r['primary'],**{k+'Secondary':v for k,v in r['alternate'].items() if r['reassessed']}})
    fields = list(dict.fromkeys(k for row in table for k in row))
    with (HERE/'semantic-results.csv').open('w') as stream:
        writer = csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)
    (HERE/'semantic-outcomes.svg').write_text(figure(summary))
    if seal_join:
        receipt = ROOT/'release.json'
        with receipt.open('x') as stream:
            stream.write(encoded(dict(blindedManifestSHA256=pin,
                mappingSHA256=digest(FROZEN/f'{INPUT.name}-mapping.json'),coverage=len(rows),
                sanitizedSHA256={name:digest(HERE/name) for name in
                                 ('final-metrics.json','semantic-results.csv','semantic-outcomes.svg')})))
        receipt.chmod(0o400)
    print('Released 49 sanitized assignments from the sealed blinded reconciliation.')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('seal-blind','verify-blind','release'))
    parser.add_argument('--seal-join', action='store_true', help='Seal the private release receipt once')
    args = parser.parse_args()
    if args.stage=='release':
        release(seal_join=args.seal_join)
    else:
        _, pin = blind(seal=args.stage=='seal-blind')
        print(f'Blinded reconciliation manifest SHA-256 {pin}')


if __name__=='__main__':
    main()
