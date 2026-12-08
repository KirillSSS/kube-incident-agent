"""Offline sensitivity analysis of withheld batches in the four verified Day 1.5 journals."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

import shared_capacity
from verify_first_investigation import parse_json, require, trace


def reconstruct(slot):
    result = []
    original = shared_capacity.withhold
    admission = shared_capacity.admission

    def compare_ordinary(start, *args):
        observed = admission(start, *args)
        if not result:
            candidate = admission(dict(start, inputLimit=16000), *args)
            require(candidate[:2] == observed[:2], '16k changed an earlier admission')
        return observed

    def capture(start, base, tools, attempts, spent_input, spent_output, ms, quota, recover):
        args = (attempts, spent_input, spent_output, ms, quota, recover)
        blocked = original(start, base, tools, *args)
        if blocked:
            require(all(t['tool'] != 'get_evidence' for t in tools), 'unexpected historical read')
            page = (1 + sum(shared_capacity.future_view_bytes(start, t) for t in tools)) // 2
            projected = dict(base, iteration=base['iteration'] + 1,
                             remainingToolRequests=base['remainingToolRequests'] - len(tools))
            estimate, _ = shared_capacity.select(dict(start, inputLimit=start['inputLimit'] - page),
                                                 projected, [None], True, attempts, spent_input + page,
                                                 len(base['views']), tools)
            result.append(dict(slot=slot.name, tools=tools, pageAllowance=page, estimatedFinal=estimate + page,
                               attempts=attempts, elapsedMs=ms, usedInput=spent_input, usedOutput=spent_output,
                               admittedAt16k=not original(dict(start, inputLimit=16000), base, tools, *args),
                               admittedAt20k=not original(dict(start, inputLimit=20000), base, tools, *args),
                               singleReadFits=[not original(start, base, [tool], *args) for tool in tools]))
        return blocked

    # The verifier supplies actual quota, proposed control state and prior usage.
    with patch.object(shared_capacity, 'withhold', capture), patch.object(shared_capacity, 'admission', compare_ordinary):
        trace((slot/'agent.jsonl').read_bytes(), parse_json((slot/'incident.json').read_bytes()),
              parse_json((slot/'result.json').read_bytes()), foundation=True)
    require(len(result) == 1, 'expected one withheld batch in verified slot')
    return result[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private_pilot', type=Path)
    args = parser.parse_args()
    for i in range(1, 5):
        print(json.dumps(reconstruct(args.private_pilot / f'A-{i:02}')))
