"""Verify an offline rehearsal or authorized-provider acceptance receipt."""
import argparse
import base64
import hashlib
from pathlib import Path
import sys

from foundation_trace import ALTERNATIVE, PRIMARY, canonical, current_evidence_journal, verified_normalized_diagnosis
from verify_first_investigation import parse_json, require, trace


def verify(receipt, raw_input, model, mode, case, reader_sha256):
    specification = parse_json(raw_input)
    require(receipt['mode'] == mode and receipt['model'] == model and receipt['readerSha256'] == reader_sha256
            and receipt['inputSha256'] == hashlib.sha256(raw_input).hexdigest(),
            'replay mode, model, assembly or input mismatch')
    incident = specification['incident']
    require(canonical(receipt['incident']) == canonical(incident), 'replay incident mismatch')
    raw = base64.b64decode(receipt['journal'], validate=True)
    records = list(map(parse_json, raw.splitlines()))
    start, *events, end = records
    require(specification['profile'] == {'diagnosis': 'paid', 'abstain': 'free'}[case]
            and start['model'] == model and current_evidence_journal(start) and start['podHandlePilot'] is False
            and start['inputLimit'] == {'free': 4500, 'paid': 12000}[specification['profile']],
            'replay journal configuration mismatch')
    result = receipt['result']
    trace(raw, incident, result, foundation=True)
    reads = {canonical(observation['tool']): observation for observation in specification['reads']}
    for event in events:
        if 'source' not in event:
            continue
        fixture = reads.get(canonical(event['source']))
        require(event['eventSubjectsAdded'] == {} and event['cursor'] is None, 'unexpected state in snapshot replay')
        if fixture is None:
            require(event['status'] == 'Unavailable' and not event['rows']
                    and event['limitation'] == 'No replay observation for this query'
                    and event['operations']['kubernetesRequests'] == 0, 'unrecorded snapshot evidence')
        else:
            require(event['status'] == 'Success' and canonical(event['rows']) == canonical(fixture['rows'])
                    and event['resourceVersion'] == fixture['resourceVersion']
                    and event['operations']['kubernetesRequests'] == 1, 'replayed evidence differs from the frozen snapshot')

    decision = next((event for event in events if event.get('type') == 'terminalDecision'), None)
    if case == 'diagnosis':
        require(reads and any(event.get('type') == 'proposedTools' for event in events)
                and decision and decision['decision']['intent'] == 'Finalize' and decision['assertions'],
                'diagnosis replay must investigate and finalize with verified typed evidence')
        verified_normalized_diagnosis(raw, incident, result)
    else:
        require(not reads and decision and decision['decision']['intent'] == 'Abstain'
                and result['outcome'] == 'Inconclusive', 'abstention replay must record a complete Abstain')
    return end['attempts']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('offline', 'authorized-provider'), required=True)
    parser.add_argument('--model', choices=(PRIMARY, ALTERNATIVE), required=True)
    parser.add_argument('--case', choices=('diagnosis', 'abstain'), required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--reader-sha256', required=True)
    args = parser.parse_args()
    require(len(args.reader_sha256) == 64 and all(char in '0123456789abcdef' for char in args.reader_sha256),
            'reader assembly hash must be lowercase SHA-256')
    attempts = verify(parse_json(sys.stdin.buffer.read()), args.input.read_bytes(), args.model, args.mode, args.case,
                      args.reader_sha256)
    print(f'Verified {args.mode} {args.model} {args.case} replay with {attempts} provider attempt(s).')


if __name__ == '__main__':
    main()
