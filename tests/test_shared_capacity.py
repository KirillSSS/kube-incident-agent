"""Check the shared writer's real admissions, outcomes and tamper boundaries."""
import base64
import copy
import sys
import unittest

from test_foundation_trace import edit_requests, repack
from verify_first_investigation import parse_json, require, trace


def writer_fixtures(lines):
    expected = {'zero', 'correct', 'protected', 'time', 'quota', 'aggregate', 'packed', 'indexed', 'invalid-final', 'last-quota'}
    rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        mode = fixture['mode']
        expected.remove(mode)
        changes = []
        if mode in ('zero', 'aggregate', 'time', 'quota', 'last-quota'):
            changes.append(lambda r: r[-1]['result'].update(terminationReason='ContextBudgetExceeded'))
        if mode in ('correct', 'protected'):
            changes.append(lambda r: r[0].update(dispatchLimit=8))
        if mode == 'invalid-final':
            changes.append(lambda r: r[-1]['result'].update(terminationReason='CorrectionLimit'))
        if mode in ('packed', 'indexed'):
            def change_index(r):
                def change(_, ctx, __):
                    if not ctx['evidenceIndex']:
                        return False
                    ctx['evidenceIndex'][0]['viewId'] = 'missing/0'
                    return True
                edit_requests(r, change)
            changes.append(change_index)
        for change in changes:
            altered = copy.deepcopy(records)
            change(altered)
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
    require(not expected, 'missing shared fixtures')
    print(f'Accepted ten shared writer journals and rejected {rejected} resealed mutations.')


if __name__ == '__main__':
    writer_fixtures(sys.stdin)
