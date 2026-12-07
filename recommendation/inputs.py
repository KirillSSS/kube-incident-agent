"""Project verified Path A exports and pinned offline examples to the same Planner contract."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from foundation_trace import CATEGORIES, text, verified_normalized_diagnosis
from verify_first_investigation import parse_json, require, trace
from .policy import SCOPE, exact, identifier

FIXTURES = ROOT / 'tests/fixtures/recommendation'
# Pins cover the complete exported triple, including the independent result.
PINS = {
    'diagnosed': '340eba2a271915442b3e3f2ded4113dc045fde82d0f64813de7343d94dd79cb9',
    'incomplete': 'dbf6ab992a8ecddce2edaea3a4823f69f1653626749c2b2b53e1e98daa056bae',
    'abstained': 'f5cb3ac2db0c270fb2f74c4beaf31d86751ff63ec0f28a29afbfdcd02740a266',
    'ground-truth': '469ef3284cdc87ff48fe501bed7088651bbf15dc247546695fa180758c473160',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(source, *, with_metrics=False):
    require(source in PINS, 'unsupported custody source')
    oracle = source == 'ground-truth'
    data = ((FIXTURES/'ground-truth.json').read_bytes() if oracle else
            gzip.decompress((FIXTURES/f'{source}.json.gz').read_bytes()))
    require(digest(data) == PINS[source], 'custody fingerprint mismatch')
    receipt = parse_json(data)
    if oracle:
        details = dict(source='Offline Path B', artifact=digest(data), session=None,
                       outcome='Trusted ground truth', claims=[], limitations=receipt['limitations'])
        return packet_for(receipt['incident'], receipt['diagnosis'], receipt['views']), details
    return admit(receipt, 'Offline Path A fixture', with_metrics=with_metrics)


def load_export(path, expected_sha256, *, with_metrics=False):
    # The supervisor supplies this pin after durable export and lifecycle verification.
    # A caller who controls the bytes and the expected pin remains inside the custody boundary.
    with path.open('rb') as stream:
        data = stream.read(24 * 1024 * 1024 + 1)
    require(len(data) <= 24 * 1024 * 1024 and digest(data) == expected_sha256, 'export custody fingerprint mismatch')
    return admit(parse_json(data), 'Verified Path A export', expected_sha256, with_metrics=with_metrics)


def reference_packet(packet, details, path, expected_sha256):
    """Use a custodian-pinned normalized oracle on the already admitted context."""
    with path.open('rb') as stream:
        data = stream.read(4097)
    require(len(data) <= 4096 and digest(data) == expected_sha256, 'reference custody fingerprint mismatch')
    ref = parse_json(data)
    require(exact(ref, 'exportSha256', 'incidentId', 'diagnosis')
            and ref['incidentId'] == packet['incident']['incidentId']
            and ref['exportSha256'] == details['exportSha256'], 'reference does not bind to this incident and export')
    diagnosis = ref['diagnosis']
    matched = packet_for(packet['incident'], diagnosis, packet['views'])
    require(diagnosis is not None, 'reference has no diagnosis')
    root = diagnosis['rootCauseEntity']
    require(identifier(root['uid']) and any(
        row.get('kind') == root['kind'] and (identity := row.get('identity') or {}).get('uid') == root['uid']
        and identity.get('name') == root['name'] and identity.get('namespaceProperty') == root['namespace']
        for view in packet['views'] for row in view['rows']), 'reference identity is absent from the exposed historical views')
    require(all(json.dumps(matched[key]) == json.dumps(packet[key]) for key in ('incident', 'views')),
            'matched operational context changed')
    return matched, dict(details, source='Verified Path B reference', status='Reference admitted',
                         outcome='Reference diagnosis', normalized=None, claims=[], limitations=[], alternatives=[],
                         referenceSha256=expected_sha256)


def admit(receipt, source, export_sha256=None, *, with_metrics=False):
    require(exact(receipt, 'incident', 'result', 'journal'), 'invalid Path A export')
    incident, result = receipt['incident'], receipt['result']
    raw = base64.b64decode(receipt['journal'], validate=True)
    start = parse_json(raw.split(b'\n', 1)[0])
    require(export_sha256 is None or 'replayMode' not in start, 'replay cannot be used as a supervised Path A export')
    normalized = None
    if result['outcome'] == 'Diagnosed':
        normalized = verified_normalized_diagnosis(raw, incident, result)
    else:
        trace(raw, incident, result, foundation=True)
    views = []
    for line in reversed(raw.splitlines()):
        record = parse_json(line)
        if record.get('type') == 'request':
            messages = parse_json(record['body'])['messages']
            views = parse_json(messages[1]['content'])['views']
            break
    details = dict(source=source, artifact=result['traceSha256'], session=result['sessionId'],
                   outcome=result['terminationReason'], claims=result['factualClaims'],
                   limitations=result['limitations'], alternatives=result['alternativeHypotheses'])
    if export_sha256 is not None:
        details.update(exportSha256=export_sha256, normalized=normalized,
                       status='Admitted' if normalized else
                       'Abstained' if result['terminationReason'] == 'ModelAbstained' else 'IncompleteInvestigation')
    if with_metrics:
        details['investigationMetrics'] = investigation_metrics(raw)
    return packet_for(incident, normalized['diagnosis'] if normalized else None, views), details


def investigation_metrics(raw):
    records = [parse_json(line) for line in raw.splitlines()]
    start, end = records[0], records[-1]
    requests = [r for r in records if r.get('type') == 'request']
    responses = [r for r in records if r.get('type') == 'response']
    usage = [r['usage'] for r in responses]
    tokens = {}
    for key in ('input', 'output', 'reasoning', 'cached', 'cacheWrite'):
        values = [u[key] for u in usage if type(u.get(key)) is int]
        tokens[key] = dict(total=sum(values), reported=len(values)) if values else None
    operations = [r['operations'] for r in records if 'operations' in r]
    return dict(started=start.get('started'), ended=end.get('ended'),
                executedTools=end.get('executedTools'),
                operations={key: sum(op[key] for op in operations)
                            for key in ('kubernetesRequests', 'httpProbes', 'evidenceRetrievals')
                            if all(type(op.get(key)) is int for op in operations) and
                            len(operations) == end['result']['recordedTools']},
                model=start['model'], provider=start.get('provider', 'groq'), effort=start.get('modelEffort'),
                treatment=start.get('treatment'), profile=start.get('providerProfile'), elapsedMs=end.get('elapsedMs'),
                requests=len(requests), responses=len(responses), tools=end['result']['recordedTools'],
                inputEstimate=sum(r['estimate'] for r in requests) if all('estimate' in r for r in requests) else None,
                tokens=tokens)


def packet_for(incident, diagnosis, views):
    require(incident['namespace'] == SCOPE and identifier(incident['incidentId']), 'invalid incident scope')
    if diagnosis is not None:
        require(exact(diagnosis, 'rootCauseEntity', 'faultCategory', 'causalMechanism')
                and diagnosis['faultCategory'] in CATEGORIES and text(diagnosis['causalMechanism']),
                'invalid normalized diagnosis')
        root = diagnosis['rootCauseEntity']
        require(exact(root, 'kind', 'name', 'namespace', 'uid') and root['namespace'] == SCOPE
                and (root['uid'] is None or identifier(root['uid'])), 'invalid normalized subject')
    # Same bounded projection on both paths. Keep original IDs, order, acquisition time and omissions.
    require(len(views) <= 20, 'planner view cap exceeded')
    packet = dict(version=1, incident=incident, diagnosis=diagnosis, views=views)
    canonical = json.dumps(packet, sort_keys=True, separators=(',', ':')).encode()
    packet['diagnosisRef'] = digest(canonical)
    return packet
