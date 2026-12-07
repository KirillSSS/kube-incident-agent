"""Verify and reconcile sealed assessments before access to assignment identities."""
import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
import re
import statistics
import sys
import tempfile

DATA = Path(__file__).resolve().parents[1] / 'data'
STATE = Path.home() / '.local/state/kube-incident-agent'
FORMAL = STATE / 'day115/formal'
SNAP = FORMAL / 'assessment-3e98e813d6e647f4a67554c8f242a583'
SECOND = STATE / 'day116-2-second-assessment-oeebr0g6'
PRIMARY_NAME = 'day116-blind-assessment-pqlfbl43'
SECOND_NAME = 'day116-3-assessment-ApZC1A31'
PRIMARY_ARCHIVE = STATE / 'day116-primary-assessment-pqlfbl43'
SECOND_ARCHIVE = STATE / SECOND_NAME
PRIVATE = STATE / 'day117-reconciliation'
POSITIVE = {'correct', 'supported', 'sufficient', 'adequate', 'complete', 'complete_with_prose'}
NOT_RATED = {'unrated', 'unassessable', 'not_applicable', 'not applicable', 'unused'}


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'expected regular file: {path.name}')
    return path.read_bytes()


def load(path):
    return json.loads(read(path))


def digest(path):
    return hashlib.sha256(read(path)).hexdigest()


def verify(root, expected, *, exact=False):
    if exact:
        assert {file.name for file in root.iterdir()} == set(expected)
    for name, value in expected.items():
        assert Path(name).name == name and digest(root / name) == value, f'Hash mismatch: {name}'


def index(rows, key):
    result = {row[key]: row for row in rows}
    assert len(result) == len(rows), f'duplicate {key}'
    return result


def write_json(path, obj):
    with path.open('x') as out:
        json.dump(obj, out, sort_keys=True, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())
    path.chmod(0o400)


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def judgments(row):
    return {key: value['judgment'] for key, value in row['dimensions'].items()}


def binary(judgment):
    return None if judgment in NOT_RATED else judgment in POSITIVE


def complete(row):
    return row['task'] == 'recommendation' and all(j in POSITIVE for j in judgments(row).values())


def agreement(pairs):
    count = Counter(pairs)
    n = sum(count.values())
    if not n:
        return dict(n=0, agree=0, kappa=None)
    agree = sum(x == y for x, y in pairs)
    expected = sum(sum(a == k for a, _ in pairs) * sum(b == k for _, b in pairs)
                   for k in {v for pair in pairs for v in pair}) / n**2
    return dict(n=n, agree=agree, kappa=(agree/n-expected)/(1-expected) if expected != 1 else None,
                cross_tab={f'{a}/{b}': v for (a, b), v in sorted(count.items())})


def verified_assessments(first, second):
    m1, m2 = (load(p/'integrity-manifest.json') for p in (first, second))
    assert m1['algorithm'] == m2['algorithm'] == 'SHA-256'
    assert Path(m1['inputRoot']) == SNAP/'review' and Path(m2['inputDirectory']) == SECOND/'review'
    p1_inputs = load(SNAP/'custodian/review-sha256.json')
    assert m1['inputs'] == p1_inputs and m1['records'] == 72 and m1['unblinding'] == 'none'
    verify(SNAP/'review', p1_inputs, exact=True)
    package = load(SECOND/'custodian/integrity-manifest.json')
    assert digest(SECOND/'custodian/integrity-manifest.json') == 'f934dc598e855d8ed75f215d722da5c2aa70741be735049a5b036b1f81084f81'
    inputs = index(m2['inputs'], 'file')
    assert {k: v['sha256Before'] for k, v in inputs.items()} == package['review']
    assert all(v['sha256Before'] == v['sha256After'] and (SECOND/'review'/k).stat().st_size == v['bytes']
               for k, v in inputs.items())
    verify(SECOND/'review', package['review'], exact=True)
    checksums = {}
    for line in read(second/'SHA256SUMS').decode().splitlines():
        value, name = line.split('  ', 1)
        assert name not in checksums
        checksums[name] = value
    assert set(checksums) == {'ratings.json', 'assessment-uk.md', 'integrity-manifest.json'}
    assert checksums['ratings.json'] == '3953b0bb10460ae9443b2be19940642b7063b45f1f3b3c7051ebcf4f33c742a8'
    verify(second, checksums)
    verify(second, {v['file']: v['sha256'] for v in m2['outputs']})
    verify(first, m1['outputs'])
    p1, p2 = (index(load(p/'ratings.json'), 'reviewId') for p in (first, second))
    available = index(load(SNAP/'review/rating-template.json'), 'reviewId')
    unavailable = index(load(SNAP/'review/nonreviewable.json'), 'reviewId')
    assert len(available) == 47 and len(unavailable) == 25 and not available.keys() & unavailable.keys()
    assert p1.keys() == available.keys() | unavailable.keys()
    assert all(p1[key]['disposition']=='unavailable' for key in unavailable)
    selection = load(SECOND/'custodian/selection.json')
    assert digest(SECOND/'custodian/selection.json') == package['custodianSelectionSha256']
    assert digest(first/'integrity-manifest.json') == package['primarySealSha256']
    prospective = set(load(SNAP/'custodian/second-review-ids.json'))
    flagged = {k for k, row in p1.items() if row.get('additionalIndependentJudgment') is True}
    assert prospective == set(selection['prospective']) and flagged == set(selection['allPrimaryFlags'])
    assert len(prospective) == 8 and len(flagged) == 10 and len(prospective & flagged) == 3
    assert p2.keys() == prospective | flagged and p2.keys() <= available.keys()
    assert p2.keys() == index(load(SECOND/'review/rating-template.json'), 'reviewId').keys()
    assert digest(FORMAL/'rubric.json') == load(FORMAL/'sol-freeze.json')['rubricSha256']
    rubric = load(FORMAL/'rubric.json')
    for assessments, directory in ((p1, SNAP/'review'), (p2, SECOND/'review')):
        for key in assessments.keys() & available.keys():
            row, name = assessments[key], key+'.json'
            assert digest(directory/name) == p1_inputs[name]
            case = load(directory/name)
            assert case['reviewId'] == key and row['task'] == case['task']
            assert row['rubricVersion'] == case['rubricVersion'] == rubric['version']
            assert set(judgments(row)) == set(rubric[row['task']]['dimensions'])
    assert all(row['unblinding'] == 'none' for row in p1.values())
    assert all(row['unblinding'] == 'None observed. No assignment sought or inferred.' for row in p2.values())
    return p1, p2, prospective, flagged


def archive(source, destination, names):
    if not destination.exists():
        stage = Path(tempfile.mkdtemp(prefix='.day117-archive-', dir=STATE))
        for name in sorted(names):
            with (stage/name).open('xb') as out:
                out.write(read(source/name))
                out.flush()
                os.fsync(out.fileno())
            (stage/name).chmod(0o400)
        sync(stage)
        stage.rename(destination)
        sync(STATE)
    assert destination.is_dir() and not destination.is_symlink() and destination.stat().st_mode & 0o077 == 0
    verify(destination, {name: digest(source/name) for name in names}, exact=True)


def blind():
    first, second = Path.cwd()/PRIMARY_NAME, Path.cwd()/SECOND_NAME
    p1, p2, prospective, flagged = verified_assessments(first, second)
    known = ['ratings.json', 'assessment-uk.md', 'integrity-manifest.json']
    for src, dst, names in ((first, PRIMARY_ARCHIVE, known), (second, SECOND_ARCHIVE, [*known, 'SHA256SUMS'])):
        assert src.is_dir() and not src.is_symlink()
        assert {p.name for p in src.iterdir()} == set(names)
        archive(src, dst, names)
    verified_assessments(PRIMARY_ARCHIVE, SECOND_ARCHIVE)
    rows = []
    for key in sorted(p2):
        a,b = p1[key],p2[key]
        first_j, second_j = judgments(a), judgments(b)
        outcomes = (a['groundedSuccess'],b['groundedSuccess']) if a['task']=='diagnosis' else (complete(a),complete(b))
        if a['task']=='recommendation':
            assert complete(b) == (b['semanticOutcome'] == 'complete recommendation')
        rows.append(dict(reviewId=key, prospective=key in prospective, flagged=key in flagged,
                         task=a['task'], overall=outcomes,
                         criteria={k:[first_j[k],second_j[k]] for k in first_j}))
    summary = {}
    for name, subset in [('prospective',[r for r in rows if r['prospective']]),
                         ('targeted_additions',[r for r in rows if not r['prospective']])]:
        by_task = {}
        for task in ('diagnosis','recommendation'):
            cases = [r for r in subset if r['task']==task]
            comparable = [tuple(r['overall']) for r in cases if None not in r['overall']]
            criteria = {}
            for k in (cases[0]['criteria'] if cases else {}):
                values = [tuple(r['criteria'][k]) for r in cases]
                scores = [tuple(map(binary,v)) for v in values]
                criteria[k] = dict(raw_label_agreements=sum(a==b for a,b in values),
                                   raw_label_denominator=len(values),
                                   harmonized=agreement([s for s in scores if None not in s]))
            by_task[task] = dict(cases=len(cases), overall=agreement(comparable),
                                 both_no_semantic_output=sum(r['overall']==(None,None) for r in cases),
                                 criteria=criteria)
        summary[name] = by_task
    PRIVATE.mkdir(mode=0o700)
    write_json(PRIVATE/'blind-reconciliation.json', dict(records=rows, summary=summary,
        scoring={'diagnostic_success':'sealed groundedSuccess', 'recommendation_success':
                 'all seven criteria fully favorable; complete_with_prose counts for semantic verification',
                 'sensitivity':'primary ratings retained; additionally vary disputed reviewed records across either judgment',
                 'policy_analysis':'complete semantic success required; rejected complete proposals split by frozen structured contract'}))
    write_json(PRIVATE/'blind-seal.json', {key:digest(path) for key,path in {
        'blind-reconciliation.json': PRIVATE/'blind-reconciliation.json',
        'primary': PRIMARY_ARCHIVE/'integrity-manifest.json',
        'second': SECOND_ARCHIVE/'integrity-manifest.json'}.items()})
    sync(PRIVATE)
    sync(STATE)
    print('Blind reconciliation sealed:', digest(PRIVATE/'blind-reconciliation.json'))


def cleanup():
    for src,dst in ((Path.cwd()/PRIMARY_NAME,PRIMARY_ARCHIVE),(Path.cwd()/SECOND_NAME,SECOND_ARCHIVE)):
        assert src.is_dir() and not src.is_symlink()
        allowed = {'ratings.json','assessment-uk.md','integrity-manifest.json'}
        if src.name == SECOND_NAME:
            allowed.add('SHA256SUMS')
        verify(src, {name:digest(dst/name) for name in allowed}, exact=True)
        src.chmod(0o700)
        for name in sorted(allowed):
            (src/name).unlink()
        src.rmdir()
    print('Removed only the two verified redundant repository-root copies.')


def table(name):
    with (DATA/name).open(newline='') as source:
        return index(list(csv.DictReader(source)), 'slot')


def truth(value):
    return str(value).lower() == 'true'


def group_outcomes(rows, success):
    return dict(assigned=len(rows), eligible=sum(r['eligible'] for r in rows),
                executed=sum(r['executed'] for r in rows), success=sum(r[success] is True for r in rows),
                dispositions=dict(Counter(r['disposition'] for r in rows)))


def paired(rows, success):
    groups = {}
    for row in rows:
        groups.setdefault(row['pair'], {})[row['arm']] = row
    counts = Counter()
    for pair in groups.values():
        a,b = (pair[key] for key in sorted(pair))
        if not (a['eligible'] and b['eligible']):
            counts['not_comparable'] += 1
        else:
            counts[f'{int(a[success] is True)}/{int(b[success] is True)}'] += 1
    return dict(counts)


def resources(rows, successes):
    total = sum(r['inputTokens'] + r['outputTokens'] for r in rows)
    return dict(requests=sum(r['posts'] for r in rows), input=sum(r['inputTokens'] for r in rows),
                output=sum(r['outputTokens'] for r in rows),
                reasoning_reported_sum=sum(r['reasoningTokens'] or 0 for r in rows),
                reasoning_slots_reported=sum(r['reasoningTokens'] is not None for r in rows),
                cached_reported_sum=sum(r['cachedTokens'] or 0 for r in rows),
                cached_slots_reported=sum(r['cachedTokens'] is not None for r in rows),
                correction_posts=sum(r.get('correctionPosts', 0) for r in rows),
                tools=sum(r.get('tools', 0) for r in rows),
                kubernetes_operations=sum(r.get('kubernetesOperations', 0) for r in rows),
                http_probes=sum(r.get('httpProbes', 0) for r in rows),
                median_ms=statistics.median(r['diagnosticMs'] for r in rows),
                tokens_per_success=total/successes if successes else None,
                estimated_30m_usd=round(sum(r['estimated30mUsd'] for r in rows),8),
                estimated_12h_usd=round(sum(r['estimated12hUsd'] for r in rows),8))


def release():
    sealed = load(PRIVATE/'blind-seal.json')
    assert sealed == {'blind-reconciliation.json':digest(PRIVATE/'blind-reconciliation.json'),
                      'primary':digest(PRIMARY_ARCHIVE/'integrity-manifest.json'),
                      'second':digest(SECOND_ARCHIVE/'integrity-manifest.json')}
    sys.path.insert(0,str(DATA.parents[3]))
    from recommendation.policy import evaluate, scoped_rows
    p1,p2,_,_ = verified_assessments(PRIMARY_ARCHIVE,SECOND_ARCHIVE)
    comparison = load(PRIVATE/'blind-reconciliation.json')
    roster = table('assignments.csv')
    frozen = load(FORMAL/'sol-freeze.json')
    assert digest(DATA/'assignments.csv') == digest(FORMAL/'assignments.csv') == frozen['assignmentsSha256']
    execution, diagnostics, plans, cost = (table(n) for n in ('execution.csv','diagnostics.csv','recommendations.csv','expenditure.csv'))
    by_id = index(load(SNAP/'custodian/identity-map.json')+load(SNAP/'custodian/nonreviewable-map.json'),'reviewId')
    assert by_id.keys() == p1.keys() and len({r['slot'] for r in by_id.values()}) == 72
    assert {r['slot'] for r in by_id.values()} == {k for k,r in roster.items() if r['phase']=='formal'}
    private_rows, public = [],[]
    planner_validation = {}
    for key, binding in by_id.items():
        slot = binding['slot']
        a,e,r = roster[slot],execution[slot],p1[key]
        alternate = p2.get(key)
        output = None
        if 'source' in binding:
            source = (FORMAL/binding['source']).resolve()
            assert source.is_relative_to(FORMAL/slot) and digest(source) == binding['sourceSha256']
            output = load(source)
        elif binding['reason']=='ReferenceIdentityUnavailable':
            assert not (FORMAL/slot/'reservation.json').exists()
            assert load(FORMAL/slot/'status.json')['outcome'] == binding['reason']
        if a['configuration']=='qwen':
            assert e['disposition']=='unstarted' and not (FORMAL/slot).exists()
        eligible, ran = truth(e['eligible']),truth(e['executed'])
        assert ran == (output is not None)
        row = dict(slot=slot,block=a['block'],configuration=a['configuration'],round=int(a['round']),
                   scenario=a['scenario'],arm=a['arm'],pair=a['pair'],eligible=eligible,executed=ran,
                   disposition=e['disposition'],reason=e['reason'],posts=int(e['confirmedResponses'] or 0),
                   policy=None,policyReason=None,admitted=None,grounded=None,jointCorrect=None,complete=None,
                   groundLower=None,groundUpper=None,completeLower=None,completeUpper=None,
                   inputTokens=None,outputTokens=None,reasoningTokens=None,cachedTokens=None,
                   diagnosticMs=None,fullWorkflowMs=None,estimated30mUsd=None,estimated12hUsd=None)
        if output and r['task']=='diagnosis':
            d = diagnostics[slot]
            row['admitted'] = truth(d['admitted'])
            assert row['admitted'] == (output['result']['outcome']=='Diagnosed')
            row['grounded'] = bool(r['groundedSuccess'])
            row['jointCorrect'] = all(judgments(r)[k]=='correct' for k in ('entity','causal mechanism'))
            scores = [row['grounded']] + ([bool(alternate['groundedSuccess'])] if alternate else [])
            row.update(groundLower=min(scores),groundUpper=max(scores))
            row.update(correctionPosts=int(d['correctionPosts']),tools=int(d['tools']),
                       kubernetesOperations=int(d['kubernetesRequests']),httpProbes=int(d['httpProbes']))
            row.update(inputTokens=int(d['reportedInput']),outputTokens=int(d['reportedOutput']),
                       reasoningTokens=int(d['reportedReasoning']) if d['reportedReasoning'] else None,
                       cachedTokens=int(d['reportedCached']) if d['reportedCached'] else None,
                       diagnosticMs=float(d['durationMs']),fullWorkflowMs=1000*float(d['fullWorkflowSeconds']))
        if output and r['task']=='recommendation':
            p = output['planning']
            d = plans[slot]
            assert p['policyVersion']==3 and p['status']==d['policy'] and row['posts']==p['confirmedResponses']
            packet, proposal = output['input'], p['proposal']
            assert evaluate(packet,proposal) == (p['status'],p['reason'])
            if p['reason']=='Target UID or resource version is stale.':
                target, pre = proposal['target'], proposal['precondition']
                view, _, identity = scoped_rows(packet['views'],target['kind'],target['name'])[-1]
                planner_validation[slot] = dict(uid_matches=target['uid']==identity['uid'],
                    resource_version_matches=pre['resourceVersion']==identity['resourceVersion'],
                    latest_view_matches=pre['viewId']==view['viewId'])
            if p['reason']=='Malformed action proposal.':
                fields={'version','diagnosisRef','action','target','parameters','precondition','rationale','verification','risk'}
                planner_validation[slot] = dict(missing_fields=sorted(fields-proposal.keys()),
                    extra_field_count=len(proposal.keys()-fields), rationale_length=len(proposal['rationale']),
                    risk_length=len(proposal['risk']))
            row.update(policy=p['status'],policyReason=p['reason'],complete=complete(r))
            scores = [row['complete']] + ([complete(alternate)] if alternate else [])
            row.update(completeLower=min(scores),completeUpper=max(scores))
            row.update(inputTokens=int(d['input']),outputTokens=int(d['output']),
                       reasoningTokens=int(d['reasoning']) if d['reasoning'] else None,
                       cachedTokens=int(d['cached']) if d['cached'] else None,diagnosticMs=1000*float(d['duration']))
        if output:
            row.update(estimated30mUsd=float(cost[slot]['listEstimate30mUsd']),
                       estimated12hUsd=float(cost[slot]['listEstimate12hUsd']))
        if output and r['task']=='diagnosis' and r['disposition']=='technical_noncompletion':
            assert all(v in NOT_RATED for v in judgments(r).values())
        row.update({f'criterion:{k}':v for k,v in judgments(r).items() if output})
        private_rows.append(dict(slot=slot,reviewId=key,binding=binding,first=r,second=alternate))
        public.append(row)
    public.sort(key=lambda r:int(roster[r['slot']]['sequence']))
    sol = [r for r in public if r['configuration']=='sol']
    planner = [r for r in public if r['configuration']=='planner']
    sent = [r for r in planner if r['executed']]
    groups = {}
    for group in ('B1','C1','all','sol-core','sol-extension','S01','S02','S03','S04',1,2,3,4):
        select = [r for r in sol if group=='all' or group in (r['arm'],r['block'],r['scenario'],r['round'])]
        groups[str(group)] = dict(group_outcomes(select,'grounded'),
            coverage=sum(r['admitted'] for r in select),joint_correct=sum(r['jointCorrect'] for r in select),
            selective_risk_numerator=sum(r['admitted'] and not r['jointCorrect'] for r in select),
            selective_risk_denominator=sum(r['admitted'] for r in select),
            grounded_risk_numerator=sum(r['admitted'] and not r['grounded'] for r in select),
            tokens_per_joint_correct=(
                sum(r['inputTokens']+r['outputTokens'] for r in select)/sum(r['jointCorrect'] for r in select)
                if any(r['jointCorrect'] for r in select) else None),
            grounded_sensitivity=[sum(r[k] for r in select) for k in ('groundLower','groundUpper')],
            diagnosis_dimensions={k:dict(Counter(r.get(f'criterion:{k}') for r in select))
                                  for k in judgments(next(r for r in p1.values() if r['task']=='diagnosis'))},
            resources=resources(select,sum(r['grounded'] for r in select)))
        if group not in ('B1','C1'):
            groups[str(group)]['pairs'] = paired(select,'grounded')
    recommendation_groups = {}
    for arm in ('A','B','all'):
        select=[r for r in planner if arm=='all' or r['arm']==arm]
        replies=[r for r in select if r['executed']]
        recommendation_groups[arm]=dict(group_outcomes(select,'complete'),
            complete_sensitivity=[sum(r[k] for r in replies) for k in ('completeLower','completeUpper')],
            grades={k:dict(Counter(r.get(f'criterion:{k}') for r in replies))
                    for k in judgments(next(r for r in p1.values() if r['task']=='recommendation'))},
            policy=dict(Counter(r['policy'] for r in replies)),resources=resources(replies,sum(r['complete'] for r in replies)))
    claims = Counter(y['judgment'] for r in p1.values() if r['task']=='diagnosis' for y in r['materialClaims'])
    result = dict(assignment_dispositions=dict(Counter(r['disposition'] for r in public)),sol=groups,
                  qwen=group_outcomes([r for r in public if r['configuration']=='qwen'],'grounded'),
                  planner=recommendation_groups,planner_pairs=paired(planner,'complete'),
                  policy_vs_complete=dict(Counter(f"{r['policy']}/{r['complete']}" for r in sent)),
                  diagnostic_claims=dict(claims),planner_validation=planner_validation,blind_agreement=comparison['summary'])
    if len(sys.argv)>2 and sys.argv[2]=='--private':
        write_json(PRIVATE/'controlled-join.json',private_rows)
        write_json(PRIVATE/'release-seal.json',{'controlledJoinSha256':digest(PRIVATE/'controlled-join.json'),
                   'blindReconciliationSha256':sealed['blind-reconciliation.json']})
        sync(PRIVATE)
    fields=list(dict.fromkeys(k for row in public for k in row))
    with (DATA/'reconciled-results.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
        writer.writeheader()
        writer.writerows(public)
    (DATA/'final-metrics.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print(f'Reconciled {len(public)} assignments and {sum(r["executed"] for r in public)} original outputs.')


if __name__ == '__main__':
    os.umask(0o077)
    tasks={'blind':blind,'release':release,'cleanup':cleanup}
    tasks[sys.argv[1]]()
