"""Measure withheld-batch capacity constraints on independently verified journals."""
import csv
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT / 'tests'))
import shared_capacity
from verify_first_investigation import parse_json, trace

STATE = Path.home() / '.local/state/kube-incident-agent/day115'
ORIGINAL_WITHHOLD = shared_capacity.withhold


def forecasts(slot, session):
    samples = []

    def observe(start, base, tools, attempts, spent_input, spent_output, ms, quota, recover):
        blocked = ORIGINAL_WITHHOLD(start, base, tools, attempts, spent_input, spent_output, ms, quota, recover)
        if not blocked:
            return False
        wire = sum(shared_capacity.future_view_bytes(start, tool) for tool in tools if tool['tool'] != 'get_evidence')
        allowance = (wire + 1) // 2
        cap = start['inputLimit'] - allowance
        views = base['views']
        recovered = [recover(tool) for tool in tools if tool['tool'] == 'get_evidence']
        projected = dict(base, views=[*views, *recovered], iteration=base['iteration'] + 1,
                         remainingToolRequests=base['remainingToolRequests'] - len(tools))
        estimate, _ = shared_capacity.select(dict(start, inputLimit=cap), projected, [None], True, attempts,
                                            spent_input + allowance, len(views), tools)
        completion = start.get('maxFinalCompletion', start['maxCompletion'])
        forecast = estimate + allowance
        limits = {
            'tool_cap': len(tools) > base['remainingToolRequests'],
            'operation_cap': not base['remainingOperations'] and any(t['tool'] != 'get_evidence' for t in tools),
            'time': ms + 8000 * len(tools) + 45000 > 180000,
            'per_request_input': estimate > cap,
            'aggregate_input': spent_input + forecast > start['maxInput'],
            'aggregate_completion': spent_output + completion > start['maxOutput'],
            'provider_quota': shared_capacity.quota_insufficient(quota, 1, forecast + completion),
        }
        active = [key for key, bound in limits.items() if bound]
        if not active:
            raise ValueError(f'Unable to explain verified withheld batch for {slot}')
        samples.append(dict(slot=slot, sourceAttempt=attempts, forecast=forecast, reservedNewViewTokens=allowance,
                            spentInput=spent_input, estimatedInputCap=start['inputLimit'],
                            aggregateInputCap=start['maxInput'], protectedCompletion=completion,
                            requestedTools=';'.join(tool['tool'] for tool in tools), binding=';'.join(active)))
        return True

    incident = parse_json((session / 'incident.json').read_bytes())
    result = parse_json((session / 'reader.stdout').read_bytes())
    with patch.object(shared_capacity, 'withhold', observe):
        trace((session / 'agent.jsonl').read_bytes(), incident, result, foundation=True)
    return samples


def main():
    records = []
    for directory in (STATE/'g5-sol-resume',STATE/'g5-qwen',STATE/'formal'):
        for slot in sorted(directory.iterdir()):
            candidate = slot/'session' if (slot/'session').is_dir() else slot
            if (candidate/'artifacts.sha256').is_file() and (candidate/'export.sha256').is_file():
                records.extend(forecasts(slot.name,candidate))
    if records:
        writer=csv.DictWriter(sys.stdout,fieldnames=list(records[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


if __name__ == '__main__':
    main()
