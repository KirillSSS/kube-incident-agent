"""Verify an offline rehearsal or authorized-provider acceptance receipt."""
import argparse
import base64
import hashlib
from pathlib import Path
import sys

from foundation_trace import ALTERNATIVE, PRIMARY, canonical, current_evidence_journal, integer, verified_normalized_diagnosis
from verify_first_investigation import parse_json, require, trace

MODE_OFFLINE = ('offline', 'offline-corrections', 'offline-exhaust', 'offline-g1-exhaust', 'offline-http-failure')
CASES = ('diagnosis', 'abstain')
HISTORICAL_LIMITS = {'diagnosis': 5, 'abstain': 3}
PILOT_INPUT = 12000


def verify(receipt, raw_input, model, mode, case, reader_sha256, *, dispatch_limit=None, input_limit=None):
    require(mode in (*MODE_OFFLINE, 'authorized-provider'), 'unknown replay mode')
    specification = parse_json(raw_input)
    require(receipt['mode'] == mode and receipt['model'] == model and receipt['readerSha256'] == reader_sha256
            and receipt['inputSha256'] == hashlib.sha256(raw_input).hexdigest(),
            'replay mode, model, assembly or input mismatch')
    incident = specification['incident']
    require(canonical(receipt['incident']) == canonical(incident), 'replay incident mismatch')
    raw = base64.b64decode(receipt['journal'], validate=True)
    records = list(map(parse_json, raw.splitlines()))
    start, *events, end = records
    require(start['model'] == model and current_evidence_journal(start) and start['podHandlePilot'] is False,
            'replay journal configuration mismatch')
    if mode == 'authorized-provider' and (dispatch_limit is not None or input_limit is not None):
        require(integer(receipt.get('replayVersion'), 3, 3) and start.get('reliabilityVersion') == 2
                and start.get('replayMode') == mode,
                'current authorized-provider verification requires replay v3')
    if dispatch_limit is None and input_limit is None:
        require('replayVersion' not in receipt and 'budgetVersion' not in start
                and specification['profile'] == {'diagnosis': 'paid', 'abstain': 'free'}[case]
                and start['inputLimit'] == {'free': 4500, 'paid': 12000}[specification['profile']],
                'historical replay configuration mismatch')
        limit = HISTORICAL_LIMITS[case]
    else:
        require(integer(receipt.get('replayVersion'), 3 if 'reliabilityVersion' in start else 2,
                        3 if 'reliabilityVersion' in start else 2) and integer(start.get('budgetVersion'), 2, 2)
                and integer(dispatch_limit, 1, 16) and integer(input_limit)
                and (input_limit == PILOT_INPUT or mode in MODE_OFFLINE and input_limit == 4500)
                and start['inputLimit'] == input_limit
                and (start.get('reliabilityVersion') != 2 or start.get('replayMode') == mode)
                and (mode != 'offline-g1-exhaust' or receipt['replayVersion'] == 2),
                'prospective replay configuration mismatch')
        limit = dispatch_limit
    result = receipt['result']
    trace(raw, incident, result, foundation=True)
    dispatch = receipt['dispatch']
    sent, blocked = dispatch['forwarded'], dispatch['blocked']
    require(type(dispatch['limit']) is int and dispatch['limit'] == limit
            and ('reliabilityVersion' not in start or start['dispatchLimit'] == limit and blocked == 0)
            and type(sent) is int and 0 <= sent <= limit and type(blocked) is int and blocked in (0, 1)
            and end['attempts'] == sent + blocked, 'dispatch ledger differs from journal attempts')
    if blocked:
        terminal_pair = result['outcome'], result['terminationReason']
        require(sent == limit and events[-1].get('type') == 'attemptFailure'
                and terminal_pair in (('ProviderFailed', 'ProviderTransportOrEnvelope'),
                                      ('Cancelled', 'Requested'), ('BudgetExceeded', 'Deadline')),
                'experimental dispatch cutoff lacks a matching failed attempt')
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
    case_passed = False
    require(bool(reads) == (case == 'diagnosis'), 'snapshot availability differs from acceptance case')
    if case == 'diagnosis' and any(event.get('type') == 'proposedTools' for event in events) and (
            decision and decision['decision']['intent'] == 'Finalize' and decision['assertions']):
        verified_normalized_diagnosis(raw, incident, result)
        case_passed = True
    if case == 'abstain' and decision and decision['decision']['intent'] == 'Abstain':
        case_passed = result['outcome'] == 'Inconclusive'
    requests = [event for event in events if event.get('type') == 'request']
    corrections = sum(parse_json(parse_json(event['body'])['messages'][-1]['content'])['feedback'] is not None
                      for event in requests[:sent])
    return {'journalAttempts': end['attempts'], 'forwarded': sent, 'blocked': blocked,
            'corrections': corrections, 'casePassed': case_passed, 'outcome': result['outcome'],
            'reason': result['terminationReason']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=(*MODE_OFFLINE, 'authorized-provider'), required=True)
    parser.add_argument('--integrity-only', action='store_true', help='Also allow a verified unsuccessful trajectory.')
    parser.add_argument('--model', choices=(PRIMARY, ALTERNATIVE), required=True)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--reader-sha256', required=True)
    parser.add_argument('--dispatch-limit', type=int, help='Independently authorized limit for a version 2 receipt.')
    parser.add_argument('--input-limit', type=int, help='Expected version 2 input cap. Defaults to 12000 with --dispatch-limit.')
    args = parser.parse_args()
    require(len(args.reader_sha256) == 64 and all(char in '0123456789abcdef' for char in args.reader_sha256),
            'reader assembly hash must be lowercase SHA-256')
    if args.dispatch_limit is not None and args.input_limit is None:
        args.input_limit = PILOT_INPUT
    checked = verify(parse_json(sys.stdin.buffer.read()), args.input.read_bytes(), args.model, args.mode, args.case,
                     args.reader_sha256, dispatch_limit=args.dispatch_limit, input_limit=args.input_limit)
    scope = ' archived' if args.dispatch_limit is None else ''
    print(f'Verified{scope} {args.mode} {args.model} {args.case}: {checked}')
    require(args.integrity_only or checked['casePassed'], 'trajectory did not meet its required decision outcome')


if __name__ == '__main__':
    main()
