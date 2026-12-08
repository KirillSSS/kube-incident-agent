"""Checks for the Day 1.3 review counterexamples on both writer profiles."""
import base64
import copy
import sys
import unittest

from foundation_trace import ALTERNATIVE, PRIMARY
from shared_capacity import packed
from test_foundation_trace import edit_requests, repack
from verify_first_investigation import parse_json, precise_project, require, row_lengths, trace


def writer_fixtures(lines):
    expected = {(model, mode) for model in (PRIMARY, ALTERNATIVE) for mode in (
        'growth', 'neighbor', 'escaped', 'property-order', 'uid-change', 'timeout', 'transport', 'interrupted')}
    verified = rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        raw_records = raw.splitlines()
        records = list(map(parse_json, raw_records))
        mode, model = fixture['mode'], records[0]['model']
        expected.remove((model, mode))
        verified += 1
        requests = [r for r in records if r.get('type') == 'request']
        ctx = parse_json(parse_json(requests[-1]['body'])['messages'][1]['content'])
        reason = fixture['result']['terminationReason']
        mutations = []
        if mode in ('growth', 'neighbor'):
            reads = (1 if model == PRIMARY else 4) if mode == 'growth' else 3
            require(reason == 'ModelAbstained' and len(requests) == 3 and fixture['reads'] == reads
                    and ctx['allowedIntents'] == 'Finalize or Abstain', 'batch lost the protected request')
            require(all(row_lengths(l) == [3850] for l, r in zip(raw_records, records) if 'source' in r),
                    'fixture must exercise the reported 3850-byte row')
        elif mode == 'escaped':
            view, = ctx['views']
            require(view['totalStoredRows'] == 2 and view['nextOffset'] == 1 and len(view['rows']) == 1,
                    'wire-escaped rows did not paginate')
        elif mode == 'property-order':
            require(len(ctx['views']) == 2 and len(ctx['evidenceIndex']) == 4 and len(requests) == 7,
                    'object order affected packing or changed values were merged')
            observed = [precise_project(r, row_lengths(l), 0, parse_json(l, exact=True), row_lengths(l, wire=True))
                        for l, r in zip(raw_records, records) if 'source' in r]
            historical, aliases = packed(observed)
            require(len(historical) == 4 and len(aliases) == 2, 'missing property-order counterexample')
            def change_index(entries):
                def change(_, context, __):
                    if not context['evidenceIndex']:
                        return False
                    context['evidenceIndex'][0]['sameProjectionAs'] = 'another-view/0'
                    return True
                edit_requests(entries, change)
            mutations.append(change_index)
        elif mode == 'uid-change':
            observed = [precise_project(r, row_lengths(l), 0, parse_json(l, exact=True), row_lengths(l, wire=True))
                        for l, r in zip(raw_records, records) if 'source' in r]
            old_full, old_index = packed(observed, older=1)
            full, index = packed(observed, older=1, current=True)
            require(len(old_full) == len(old_index) == 1 and len(full) == 2 and not index,
                    'packing hid the earlier UID for the same resource name')
        else:
            expected_reason = 'ProviderTimeout' if mode == 'timeout' else 'ProviderTransportOrEnvelope'
            alternative = 'ProviderTransportOrEnvelope' if mode == 'timeout' else 'ProviderTimeout'
            require(reason == expected_reason and len(requests) == 1 and ctx['allowedIntents'] == 'Finalize or Abstain',
                    'attempt failure did not reflect the local timer')
            mutations.append(lambda r: r[-1]['result'].update(terminationReason=alternative))
        for mutate in mutations:
            altered = copy.deepcopy(records)
            mutate(altered)
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
    require(not expected, f'missing review fixtures: {expected}')
    print(f'Accepted {verified} review journals and rejected {rejected} resealed mutations.')


if __name__ == '__main__' and sys.argv[1:] == ['--writer-fixtures']:
    writer_fixtures(sys.stdin)
