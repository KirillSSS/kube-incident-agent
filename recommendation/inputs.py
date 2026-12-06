"""Trusted offline examples. New sources need their own custody and admission integration."""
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


def load(source):
    require(source in PINS, 'unsupported custody source')
    oracle = source == 'ground-truth'
    data = ((FIXTURES/'ground-truth.json').read_bytes() if oracle else
            gzip.decompress((FIXTURES/f'{source}.json.gz').read_bytes()))
    require(digest(data) == PINS[source], 'custody fingerprint mismatch')
    receipt = parse_json(data)
    incident = receipt['incident']
    if oracle:
        diagnosis, views = receipt['diagnosis'], receipt['views']
        details = dict(source='Offline Path B', artifact=digest(data), session=None,
                       outcome='Trusted ground truth', claims=[], limitations=receipt['limitations'])
    else:
        raw = base64.b64decode(receipt['journal'], validate=True)
        result = receipt['result']
        if result['outcome'] == 'Diagnosed':
            diagnosis = verified_normalized_diagnosis(raw, incident, result)['diagnosis']
        else:
            trace(raw, incident, result, foundation=True)
            diagnosis = None
        requests = [r for r in map(parse_json, raw.splitlines()) if r.get('type') == 'request']
        views = []
        if requests:
            messages = parse_json(requests[-1]['body'])['messages']
            views = parse_json(messages[1]['content'])['views']
        details = dict(source='Offline Path A fixture', artifact=result['traceSha256'], session=result['sessionId'],
                       outcome=result['terminationReason'], claims=result['factualClaims'],
                       limitations=result['limitations'], alternatives=result['alternativeHypotheses'])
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
    return packet, details
