"""Cross-check production writer trajectories and digest-resealed treatment mutations."""
import base64
import copy
import itertools
import sys
import unittest

from foundation_trace import ALTERNATIVE, PRIMARY, verified_normalized_diagnosis
from test_foundation_trace import edit_requests, repack
from verify_first_investigation import parse_json, require, trace


def writer_fixtures(lines):
    expected = set(itertools.product((PRIMARY, ALTERNATIVE), ('B1', 'C1'),
                   ('revise', 'premature', 'last', 'stall', 'recover', 'packed', 'invalid', 'replan', 'withheld',
                    'packed-unavailable', 'packed-equivalent', 'control-last', 'control-correction',
                    'finalization-only', 'finalization-control', 'finalization-envelope', 'binding', 'truncated')))
    verified = rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        start = records[0]
        require(start['treatmentVersion'] == 3, 'expected corrected treatment journal')
        mode, controlled = fixture['mode'], start['treatment'] == 'C1'
        expected.remove((start['model'], start['treatment'], mode))
        verified += 1

        def event(entries, kind):
            return next(r for r in entries if r.get('type') == kind)

        mutations = [lambda r: r[0].update(treatment='B1' if controlled else 'C1')]
        progress = [r['streak'] for r in records if r.get('type') == 'progress']
        if progress:
            mutations.append(lambda r: event(r, 'progress').update(streak=77))
        if mode == 'revise':
            require(progress == [0, 1, 0, 0], 'resourceVersion churn, changed values or new UID misclassified')
            normalized = verified_normalized_diagnosis(raw, fixture['incident'], fixture['result'])
            require(normalized['diagnosis']['causalMechanism'] == fixture['result']['causalMechanism'],
                    'normalized admission changed the candidate')
            if controlled:
                terminal = event(records, 'terminalDecision')
                require([h['status'] for h in terminal['control']['updates']] == ['Contradicted', 'Supported']
                        and terminal['assertions'], 'missing revision or typed fact')
                mutations.extend([
                    lambda r: event(r, 'terminalDecision')['control']['assessment'].update(mechanismViews=[]),
                    lambda r: event(r, 'proposedTools')['control'].update(question=None),
                    lambda r: event(r, 'terminalDecision')['control']['updates'][1].update(support=['never-exposed']),
                ])
        if mode == 'withheld':
            require(event(records, 'reserveFinal')['withheld']['intent'] == 'Investigate' and not progress and
                    fixture['result']['terminationReason'] == 'ModelAbstained', 'withheld batch consumed state or budget')
        if mode == 'replan':
            require(progress == [1, 2, 0] and fixture['result']['terminationReason'] == 'ModelAbstained',
                    'new observation after replanning was lost')
        if mode.startswith('packed'):
            requests = {r['iteration']: parse_json(parse_json(r['body'])['messages'][1]['content'])
                        for r in records if r.get('type') == 'request'}
            proposal = next(r for r in records if r.get('type') == 'proposedTools'
                            and r['decision']['toolRequests'][0]['request']['tool'] == 'get_evidence')
            read = next(r for r in records if 'originalCallId' in r)
            ctx = requests[proposal['iteration']]
            entry = next(v for v in ctx['evidenceIndex'] if v['viewId'] == read['viewId'])
            require(not any(v['viewId'] == read['viewId'] for v in ctx['views']), 'full projection was not packed')
            if mode == 'packed':
                require(entry['recoverWith'] == 'get_evidence' and progress[-1] == 0
                        and fixture['result']['terminationReason'] == 'ModelAbstained', 'useful omitted evidence lost progress')
            else:
                representative = next(v for v in ctx['views'] if v['viewId'] == entry['sameProjectionAs'])
                require(representative['status'] == ('Unavailable' if mode == 'packed-unavailable' else 'Success'),
                        'missing equivalent projection in request')
                if mode == 'packed-unavailable':
                    require(not representative['rows'] and progress[-3:] == [1, 2, 3] and
                            fixture['result']['terminationReason'] == ('NoProgress' if controlled else 'ModelAbstained'),
                            'recovering an unavailable alias reset progress')
                else:
                    require(progress[-1] == 1, 'recovering an equivalent successful view inflated progress')
                def false_recovery(entries):
                    next(r for r in reversed(entries) if r.get('type') == 'progress')['streak'] = 0
                mutations.append(false_recovery)
        if mode == 'recover':
            require(progress[:4] == [0, 1, 2, 3], 'repeated visible history credited as new evidence')
        if mode == 'stall' and controlled:
            require(progress == [1, 2, 3] and fixture['result']['outcome'] == 'NoProgress', 'incorrect stall outcome')
            mutations.append(lambda r: r[-1]['result'].update(outcome='Inconclusive', terminationReason='ModelAbstained'))
        if mode == 'premature' and not controlled:
            terminal = event(records, 'terminalDecision')
            require(terminal['control']['updates'] and not terminal['decision']['diagnosis']['factualClaims'][0]['evidenceViews']
                    and fixture['result']['terminationReason'] == 'ModelFinalized', 'voluntary notes enabled baseline gate')
        if mode == 'premature' and controlled:
            require(event(records, 'rejected')['reason'] == 'InsufficientEvidence'
                    and fixture['result']['terminationReason'] == 'ModelAbstained', 'gate rejection lost model choice')
        if mode in ('last', 'control-last'):
            require(records[-1]['attempts'] == 1 and fixture['result']['terminationReason'] ==
                    ('InvalidFinalDecision' if controlled else 'ModelFinalized'), 'final reserve bypassed gate')
        if controlled and mode in ('premature', 'last', 'control-last', 'control-correction'):
            reason = 'ControlContract' if mode.startswith('control') else 'InsufficientEvidence'
            rejection = event(records, 'rejected')
            require(rejection['reason'] == reason and set(rejection['controlInput']) == {'claimViews', 'control'},
                    'controlled rejection without reconstructable inputs')
            if mode == 'control-last':
                require(rejection['controlInput']['control']['leading'] == 3, 'fixture must reference an unregistered slot')
            if mode == 'control-correction':
                require(rejection['controlInput']['control']['hasQuestion'] is False
                        and progress == [0] and records[-1]['attempts'] == 3
                        and fixture['result']['terminationReason'] == 'ModelAbstained',
                        'invalid investigatory control was committed or prevented correction')

            def missing_input(entries):
                event(entries, 'rejected').pop('controlInput')

            def swapped_reason(entries):
                changed = event(entries, 'rejected')
                if reason == 'InsufficientEvidence':
                    changed.update(reason='ControlContract', rule='Include control in the decision.')
                else:
                    changed.update(reason='InsufficientEvidence', rule='Provide sufficient evidence.')

            def swap_and_remove_input(entries):
                swapped_reason(entries)
                missing_input(entries)

            def changed_rule(entries):
                event(entries, 'rejected')['rule'] = 'Include control in the decision.' if mode != 'control-last' else 'Correct the candidate.'

            def downgrade(entries):
                entries[0]['treatmentVersion'] = 1

            mutations.extend((missing_input, swapped_reason, swap_and_remove_input, changed_rule, downgrade))
            if mode == 'control-correction':
                def supply_question(entries):
                    event(entries, 'rejected')['controlInput']['control']['hasQuestion'] = True
                mutations.append(supply_question)
        if mode in ('finalization-only', 'finalization-control', 'finalization-envelope', 'binding', 'truncated'):
            rejection = event(records, 'rejected')
            reason = {
                'finalization-only': 'FinalizationOnly',
                'finalization-control': 'ControlContract' if controlled else 'FinalizationOnly',
                'finalization-envelope': 'IntentPayloadMismatch',
                'binding': 'SessionBinding',
                'truncated': 'Truncated',
            }[mode]
            stage = {'binding': 'binding', 'truncated': 'provider', 'finalization-envelope': 'envelope'}.get(mode, 'policy')
            require((rejection['reason'], rejection['validationStage']) == (reason, stage)
                    and (records[-1]['attempts'], fixture['result']['terminationReason']) ==
                    ((1, 'InvalidFinalDecision') if mode.startswith('finalization-') else (2, 'ModelAbstained')),
                    'wrong rejection or wrong correction accounting')
            if mode == 'binding':
                def bind_existing(entries):
                    event(entries, 'rejected')['bindingTools'][0] = {'tool': 'list_workloads', 'cursor': None}
                def empty_evidence_id(entries):
                    event(entries, 'rejected')['bindingTools'][0]['evidenceId'] = '00000000-0000-0000-0000-000000000000'
                mutations.extend((bind_existing, empty_evidence_id))
            if mode == 'finalization-control' and controlled:
                def ignore_question(entries):
                    event(entries, 'rejected').update(reason='FinalizationOnly', rule='Choose Finalize or Abstain.')
                mutations.append(ignore_question)
            if mode == 'finalization-only':
                def ignore_final_mode(entries):
                    rejection = event(entries, 'rejected')
                    rejection.update(validationStage='binding', reason='SessionBinding',
                                     rule='Use an existing session evidenceId and an in-range offset.',
                                     bindingTools=[{'tool': 'get_evidence', 'evidenceId': 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
                                                    'offset': 0}])
                mutations.append(ignore_final_mode)
        if mode == 'control-correction' and controlled or mode in ('binding', 'truncated'):
            def change_correction_feedback(entries):
                rule = event(entries, 'rejected')['rule']
                correction = next(r for r in entries if r.get('type') == 'request' and r['attempt'] == 2)
                require(rule in correction['body'] and rule.endswith('.'), 'correction fixture lacks feedback')
                correction['body'] = correction['body'].replace(rule, rule[:-1] + '!', 1)
            mutations.append(change_correction_feedback)
        if controlled and mode in ('last', 'control-correction'):
            def falsify_finalization_only(entries):
                rejected = event(entries, 'rejected')
                rejected.update(reason='FinalizationOnly')
                rejected.pop('controlInput')
            def falsify_complete_finalization_check(entries):
                event(entries, 'rejected').update(reason='FinalizationOnly', rule='Choose Finalize or Abstain.')
            def change_stage(entries):
                event(entries, 'rejected').update(validationStage='envelope', reason='FinalizationOnly',
                                                  rule='Choose Finalize or Abstain.', controlInput=None)
            mutations.extend((falsify_finalization_only, falsify_complete_finalization_check, change_stage))
        if mode == 'invalid':
            require(event(records, 'rejected')['reason'] == 'ToolArguments' and
                    records[-1]['attempts'] == 2 and not progress and fixture['result']['terminationReason'] == 'CorrectionLimit',
                    'invalid decisions changed state or exceeded correction allowance')
        for change in mutations:
            altered = copy.deepcopy(records)
            change(altered)
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
    require(not expected, 'missing treatment fixture')
    print(f'Accepted {verified} treatment journals and rejected {rejected} resealed mutations.')


def development_fixtures(lines):
    remaining = set(itertools.product((PRIMARY, ALTERNATIVE), ('B1', 'C1')))
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        start = records[0]
        remaining.remove((start['model'], start['treatment']))
        require(fixture['mode'] == 'development' and start['budgetVersion'] == 3 and
                start['inputLimit'] == 16000 and start['dispatchLimit'] == 5 and
                fixture['result']['recordedTools'] == 3 and fixture['result']['terminationReason'] == 'ModelAbstained',
                'development batch or final request failed')
        for change in (dict(budgetVersion=2), dict(inputLimit=12000), dict(budgetVersion=3.0)):
            altered = copy.deepcopy(records)
            altered[0].update(change)
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
    require(not remaining, 'missing development fixture')
    print('Accepted four development journals and rejected twelve resealed profile changes.')


def qwen_high_fixtures(lines):
    remaining = set(itertools.product(('B1', 'C1'), ('revise', 'high-correction', 'high-input',
                                                   'high-input-cutoff', 'high-overrun', 'high-quota')))
    verified = rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        start = records[0]
        mode = fixture['mode']
        remaining.remove((start['treatment'], mode))
        require(start['budgetVersion'] == 4 and start['dispatchLimit'] == 5, 'wrong Qwen High development profile')
        attempts = [item for item in records if item.get('type') == 'request']
        responses = [item for item in records if item.get('type') == 'response']
        if mode in ('revise', 'high-correction'):
            iterations = [1, 2, 3, 4, 5] if mode == 'revise' else [1, 1, 2, 2, 3]
            require([item['iteration'] for item in attempts] == iterations and
                    [item['accountedOutput'] for item in responses] == [6900, 13800, 20700, 27600, 34500],
                    'physical dispatch, logical decision or completion accounting mismatch')
            final = parse_json(parse_json(attempts[-1]['body'])['messages'][1]['content'])
            require(final['allowedIntents'] == 'Finalize or Abstain' and final['remainingDispatches'] == 1,
                    'Qwen High final reserve missing')
            if mode == 'revise':
                verified_normalized_diagnosis(raw, fixture['incident'], fixture['result'])
            else:
                require(responses[0]['status'] == 400 and responses[2]['finish'] == 'length' and
                        all(responses[i]['usage']['output'] is None for i in (0, 2)), 'unknown usage lost')
        else:
            expected = {'high-input': (2, 'ReportedTokenOverrun'), 'high-input-cutoff': (1, 'TokenBudgetExhausted'),
                        'high-overrun': (1, 'ReportedCompletionOverrun'), 'high-quota': (1, 'ProviderQuotaInsufficient')}
            require((len(attempts), fixture['result']['terminationReason']) == expected[mode], 'missing budget cutoff')
        mutations = [lambda rec, change=change: rec[0].update(change) for change in (
            dict(budgetVersion=3), dict(budgetVersion=4.0), dict(model=PRIMARY), dict(modelEffort='medium'),
            dict(maxCompletion=3000), dict(maxOutput=16000), dict(maxInput=120000), dict(inputLimit=12000))]
        def downgrade(body, _ctx, _record):
            body['max_completion_tokens'] = 3000
            return True
        mutations.append(lambda rec: edit_requests(rec, downgrade))
        if mode == 'high-correction':
            def erase_reservation(rec):
                next(item for item in rec if item.get('type') == 'response')['accountedOutput'] = 0
            mutations.append(erase_reservation)
        for mutate in mutations:
            altered = copy.deepcopy(records)
            mutate(altered)
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
        verified += 1
    require(not remaining, 'missing Qwen High fixtures')
    print(f'Accepted {verified} Qwen High journals and rejected {rejected} resealed mutations.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--development-fixtures']:
        development_fixtures(sys.stdin)
    elif sys.argv[1:] == ['--qwen-high-fixtures']:
        qwen_high_fixtures(sys.stdin)
    else:
        writer_fixtures(sys.stdin)
