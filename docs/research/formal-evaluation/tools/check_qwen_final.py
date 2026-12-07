"""Independently verify synthetic split-budget journals and reject resealed counterexamples."""
import base64
import copy
import itertools
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'tests'))
from test_foundation_trace import edit_requests, repack
from verify_first_investigation import parse_json, require, trace

EXPECTED = {
    'revise': ('ModelFinalized', [6900] * 4 + [16000]),
    'high-correction': ('ModelAbstained', [6900] * 4 + [16000]),
    'high-input-cutoff': ('TokenBudgetExhausted', [6900]),
    'expanded-early': ('ModelAbstained', [6900, 16000]),
    'expanded-invalid': ('InvalidFinalDecision', [6900, 16000]),
}


def check(lines):
    unseen = set(itertools.product(('B1', 'C1'), EXPECTED))
    rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        incident, result = fixture['incident'], fixture['result']
        trace(raw, incident, result, foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        mode = fixture['mode']
        unseen.remove((records[0]['treatment'], mode))
        bodies = [parse_json(r['body']) for r in records if r.get('type') == 'request']
        require((result['terminationReason'], [b['max_completion_tokens'] for b in bodies]) == EXPECTED[mode],
                'unexpected split-budget sequence')
        if mode == 'high-correction':
            replies = [r for r in records if r.get('type') == 'response']
            require(replies[2]['usage']['output'] is None and replies[2]['accountedOutput'] == 20700
                    and replies[-1]['accountedOutput'] == 43600, 'incorrect correction or unknown usage accounting')

        def edit_cap(body, ctx, _record):
            if ctx['allowedIntents'] == 'Finalize or Abstain':
                body['max_completion_tokens'] = 6900
                return True
            return False

        changes = [lambda rec: rec[0].update(maxFinalCompletion=15999),
                   lambda rec: rec[0].update(maxOutput=43599),
                   lambda rec: rec[0].update(inputLimit=16000),
                   lambda rec: rec[0].update(dispatchLimit=6)]
        if any(b['max_completion_tokens'] == 16000 for b in bodies):
            changes.append(lambda rec: edit_requests(rec, edit_cap))
        for mutate in changes:
            altered = copy.deepcopy(records)
            mutate(altered)
            sealed, terminal = repack(altered)
            try:
                trace(sealed, incident, terminal, foundation=True)
            except ValueError:
                rejected += 1
            else:
                raise ValueError(f'accepted a budget counterexample for {mode}')
    require(not unseen, 'incomplete writer fixture coverage')
    print(f'Verified {2 * len(EXPECTED)} Qwen split-budget fixtures and rejected {rejected} resealed mutations.')


if __name__ == '__main__':
    check(sys.stdin)
