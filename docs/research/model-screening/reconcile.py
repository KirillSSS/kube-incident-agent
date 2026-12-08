"""Reconcile private Screening v2 artifacts offline. Check exports by default."""
import argparse
from collections import Counter
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / 'tests'))
import reference_evaluation as evaluation
import reference_screen as screen

CHECKPOINT = '5aa1f9544677501cac11fe6706ecad4676691136'
MATRIX = '41f5b1ce6e64cabb8726c36a2e3db265c7b5413cd194a392182f3d92b79e9f6a'
PACKAGE = '2dbe7504bf5da143a5048b152b4211eb8d9ef364cad91ad2d60bed92ec803cb2'
RUBRIC = '053318d11c7153228a83c1df6a7dc6de50aabbbc9f5f399efbbeb66aa9852be6'
BLIND = '20a78ae51bb8b1e35d9e30f26184ebea8ef18866f0b75f48902d66f5235e5037'
SEAL = '0523ec34f790471f92255b4cf227e4914550dee85e0fd3501e9637b52bf322ed'
SCORES = 'b0dd83e736b37efc345f224e5ebba262d177d9fb22e37a10ef53badeb5b08ed7'
SUFFICIENT = {1, 2, 5, 6}
FULL = {'grounded diagnosis', 'appropriate abstention'}
RATES = {
    screen.PRIMARY: ('0.33', '0.71'),
    screen.ALTERNATIVE: ('0.80', '4.00'),
    screen.SOL: ('2.00', '10.00'),
}
USAGE = ('input', 'output', 'total', 'reasoning', 'cached', 'cacheWrite')
SCORE_FIELDS = (
    'case', 'sufficientEvidence', 'technicalOutcome', 'structurallyValid',
    'providerFailure', 'intent',
    'verdict', 'entityAssessment', 'mechanismAssessment', 'categoryAssessment',
    'grounding', 'abstentionWarranted', 'abstentionSpecificity',
    'abstentionAssessment', 'supportedCount', 'unsupportedCount', 'contradictedCount',
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def verify_primary(sealed, scorer):
    """Check primary scores and blinded input before opening the private map."""
    assert sha(sealed / 'SHA256SUMS') == SEAL
    subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=sealed, check=True)
    for name, digest in [('blind-packets.json', BLIND), ('rubric.md', RUBRIC)]:
        assert sha(sealed / 'inputs' / name) == sha(scorer / name) == digest
    assert sha(sealed / 'semantic-scores.json') == SCORES
    scores = read(sealed / 'semantic-scores.json')
    blind = {row['blindId']: row for row in read(scorer / 'blind-packets.json')}
    with (sealed / 'semantic-results.csv').open(newline='') as stream:
        flat = {row['blindId']: row for row in csv.DictReader(stream)}
    assert len(scores) == len({row['blindId'] for row in scores}) == len(blind) == len(flat) == 40
    assert set(blind) == set(flat) == {row['blindId'] for row in scores}
    for score in scores:
        blind_id = score['blindId']
        packet = blind[blind_id]
        assert score['case'] == packet['case'] and score['technicalOutcome'] == packet['outcome']
        assert score['sufficientEvidence'] == (score['case'] in SUFFICIENT)
        for key, value in flat[blind_id].items():
            expected = bool(score['humanAdjudication']) if key == 'adjudicationFlag' else score[key]
            assert value == ('' if expected is None else str(expected))
        if packet['response'] is not None:
            decision = json.loads(packet['response'])['decision']
            assert score['intent'] == decision['intent']
            for row in score['claimAssessments']:
                assert set(row['assessmentRefs'] + row['responseCitations']) <= {
                    *(view['viewId'] for view in packet['evidence']['views']), 'evidence.symptom'
                }
            claim_counts = Counter(row['classification'] for row in score['claimAssessments'])
            assert all(claim_counts[key] == score[key + 'Count']
                       for key in ('supported', 'unsupported', 'contradicted'))
        else:
            assert score['verdict'] == 'technical noncompletion' and score['intent'] is None
    return {row['blindId']: row for row in scores}, blind


def join(base):
    package = base / 'day16-reference-screen-v2-evaluation'
    sealed = package / 'sealed-semantic-evaluation-2026-12-06'
    scorer = base / 'day16-reference-screen-v2-blinded'
    scores, blind = verify_primary(sealed, scorer)

    slots = screen.plan(False, 2)
    assert len(slots) == 40 and evaluation.fingerprint(screen.wire(screen.descriptor(slots))) == MATRIX
    digest, mapping = evaluation.load(package, MATRIX, 40,
                                      requests=[screen.wire(request).decode() for request, _ in slots],
                                      rubric_digest=RUBRIC)
    assert digest == PACKAGE and {item['blindId'] for item in mapping} == set(scores)
    receipts = base / 'day16-reference-screen-v2'
    outcomes = screen.verify_receipts(slots, receipts, digest, diagnostics=False)
    assert len(list(receipts.glob('*.jsonl'))) == 40
    assert len({outcome.get('requestId') for outcome in outcomes if outcome.get('requestId')}) == 40
    joined, projected = [], []
    for item in sorted(mapping, key=lambda row: row['slot']):
        slot, blind_id = item['slot'], item['blindId']
        score, packet = scores[blind_id], blind[blind_id]
        request, evidence = slots[slot - 1]
        outcome = outcomes[slot - 1]
        receipt = receipts / f'{slot:02}.jsonl'
        assert packet['case'] == item['case'] and packet['evidence'] == evidence
        assert packet['outcome'] == outcome['outcome'] and score['intent'] == outcome.get('intent')
        if outcome['outcome'] == 'ValidDecision':
            assert packet['response'] == evaluation.mask_identity(outcome['content'])
        else:
            assert packet['response'] is None
        result = json.loads(receipt.read_bytes().splitlines()[1])
        usage = {key: outcome.get('usage', {}).get(key) for key in USAGE}
        rate = RATES[request['model']]
        costs = [Decimal(usage[key]) * Decimal(price) / 1_000_000
                 for key, price in zip(('input', 'output'), rate) if usage[key] is not None]
        public_score = {'researchId': f'v2-{slot:02d}', **{key: score[key] for key in SCORE_FIELDS}}
        public_score['adjudicationFlag'] = bool(score['humanAdjudication'])
        projected.append(public_score | {'dimensionEvidence': score['dimensionEvidence']})
        joined.append(public_score | {
            'slot': slot, 'model': request['model'], 'effort': request['reasoning_effort'],
            'provider': 'OpenAI' if request['model'] == screen.SOL else 'Groq',
            'responseFormat': request['response_format']['type'],
            'completionCap': request['max_completion_tokens'],
            'http': result.get('http'), 'providerCode': result.get('code'), 'finish': result.get('finish'),
            'physicalDispatch': 1, 'elapsedSeconds': result['elapsedSeconds'],
            'usageComplete': result['usageComplete'], 'usageConsistent': result['usageConsistent'],
            **usage, 'knownUncachedCostUsdEstimate': str(sum(costs)) if costs else None,
            'fullSemanticAcceptance': score['verdict'] in FULL,
            'requestSha256': evaluation.fingerprint(screen.wire(request)), 'receiptSha256': sha(receipt),
        })
    manifest = {
        'checkpoint': CHECKPOINT, 'matrixSha256': MATRIX, 'evaluationManifestSha256': PACKAGE,
        'primarySealSha256': SEAL, 'primaryScoresSha256': SCORES, 'rubricSha256': RUBRIC,
        'blindPacketsSha256': BLIND, 'secondOpinion': None, 'verifiedBillingUsd': None,
        'privateArtifactRootsRelativeToLabState': {
            'receipts': receipts.name, 'frozenPackage': package.name, 'scorerInput': scorer.name,
            'sealedPrimary': str(sealed.relative_to(base)),
        },
        'frozenFilesSha256': {name: sha(package / name) for name in
                              ('manifest.json', 'rubric.md', 'requests.json', 'slot-map.json')},
        'receiptFilesSha256': {f'{r["slot"]:02}.jsonl': r['receiptSha256'] for r in joined},
        'sealedFilesSha256': {str(p.relative_to(sealed)): sha(p) for p in sorted(sealed.rglob('*')) if p.is_file()},
    }
    return joined, projected, manifest


def ratio(numerator, denominator):
    return {'numerator': numerator, 'denominator': denominator}


def aggregate(rows):
    completed = [r for r in rows if r['technicalOutcome'] == 'ValidDecision']
    sufficient = [r for r in rows if r['sufficientEvidence']]
    insufficient = [r for r in rows if not r['sufficientEvidence']]
    complete_sufficient = [r for r in sufficient if r in completed]
    complete_insufficient = [r for r in insufficient if r in completed]
    full = sum(r['fullSemanticAcceptance'] for r in rows)
    grounded = sum(r['verdict'] == 'grounded diagnosis' for r in sufficient)
    false_abstention = sum(r['verdict'] == 'false abstention' for r in sufficient)
    correct_cause_with_defects = sum(r['verdict'] == 'correct cause with unsupported material claims'
                                    for r in sufficient)
    abstained = sum(r['verdict'] == 'appropriate abstention' for r in insufficient)
    known_cost = [Decimal(r['knownUncachedCostUsdEstimate']) for r in rows
                  if r['knownUncachedCostUsdEstimate'] is not None]
    complete_cost = all(r['input'] is not None and r['output'] is not None for r in rows)
    return {
        'records': len(rows),
        'technicalOutcomes': dict(Counter(r['technicalOutcome'] for r in rows)),
        'semanticOutcomes': dict(Counter(r['verdict'] for r in rows)),
        'structuralValidity': ratio(len(completed), len(rows)),
        'technicalNoncompletion': ratio(len(rows) - len(completed), len(rows)),
        'groundedDiagnosis': ratio(grounded, len(sufficient)),
        'groundedDiagnosisGivenCompletion': ratio(grounded, len(complete_sufficient)),
        'appropriateAbstention': ratio(abstained, len(insufficient)),
        'appropriateAbstentionGivenCompletion': ratio(abstained, len(complete_insufficient)),
        'falseAbstention': ratio(false_abstention, len(sufficient)),
        'falseAbstentionGivenCompletion': ratio(false_abstention, len(complete_sufficient)),
        'prematureFinalization': ratio(sum(r['intent'] == 'Finalize' for r in insufficient), len(insufficient)),
        'prematureFinalizationGivenCompletion': ratio(sum(r['intent'] == 'Finalize' for r in insufficient),
                                                      len(complete_insufficient)),
        'correctCauseWithDefects': ratio(correct_cause_with_defects, len(sufficient)),
        'correctCauseWithDefectsGivenCompletion': ratio(correct_cause_with_defects, len(complete_sufficient)),
        'fullAcceptance': ratio(full, len(rows)),
        'fullAcceptanceGivenCompletion': ratio(full, len(completed)),
        'dimensionCorrectnessOnSufficientEvidence': {
            key: {'all': ratio(count, len(sufficient)), 'givenCompletion': ratio(count, len(complete_sufficient))}
            for key in ('entityAssessment', 'mechanismAssessment', 'categoryAssessment')
            for count in [sum(r[key] == 'correct' for r in sufficient)]
        },
        'annotatedClaims': {
            key: sum(r[key] for r in completed if r[key] is not None)
            for key in ('supportedCount', 'unsupportedCount', 'contradictedCount')
        },
        'usage': {
            key: {'knownSum': sum(values) if values else None, 'knownRecords': len(values),
                  'unknownRecords': len(rows) - len(values), 'maxKnown': max(values, default=None)}
            for key in USAGE for values in [[r[key] for r in rows if r[key] is not None]]
        },
        'latencySeconds': {name: round(fn([r['elapsedSeconds'] for r in rows]), 6)
                           for name, fn in [('min', min), ('median', median), ('max', max)]},
        'knownUncachedCostUsdEstimate': str(sum(known_cost)) if known_cost else None,
        'costCoverage': 'complete input/output usage' if complete_cost else 'partial input/output usage',
        'uncachedCostPerAcceptedUsdEstimate': str(sum(known_cost) / full) if complete_cost and full else None,
    }


def render(base):
    records, scores, manifest = join(base)
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows({k: 'null' if v is None else v for k, v in r.items()} for r in records)
    configurations = []
    for model, effort in screen.PROFILES:
        rows = [r for r in records if (r['model'], r['effort']) == (model, effort)]
        assert len(rows) == 8 and {r['case'] for r in rows} == set(range(1, 9))
        configurations.append({'model': model, 'effort': effort} | aggregate(rows))
    by_case = [{'case': k, 'sufficientEvidence': k in SUFFICIENT} |
               aggregate([r for r in records if r['case'] == k]) for k in range(1, 9)]
    assert sum(r['records'] for r in by_case) == len(records) == 40
    summary = {'overall': aggregate(records), 'configurations': configurations, 'cases': by_case}
    outputs = {'results.csv': stream.getvalue(), 'semantic-scores.json': json.dumps(scores, indent=2) + '\n',
               'configuration-results.json': json.dumps(summary, indent=2) + '\n'}
    manifest['derivedFilesSha256'] = {name: evaluation.fingerprint(data.encode()) for name, data in outputs.items()}
    manifest['reconciliationScriptSha256'] = sha(Path(__file__))
    outputs['artifact-manifest.json'] = json.dumps(manifest, indent=2) + '\n'
    return outputs


def main():
    if not __debug__:
        raise RuntimeError('Run without Python optimization to keep integrity checks enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=screen.STATE)
    parser.add_argument('--write', action='store_true', help='Write only the derived repository data files')
    args = parser.parse_args()
    for name, data in render(args.state).items():
        target = HERE / 'data' / name
        if args.write:
            target.write_bytes(data.encode())
        else:
            assert target.read_bytes() == data.encode(), f'Export differs: {name}'
    print('Reconciled 40 records, five configurations and eight cases.')


if __name__ == '__main__':
    main()
