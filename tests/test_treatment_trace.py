"""Cross-check production writer trajectories and digest-resealed treatment mutations."""
import base64
import copy
import itertools
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from foundation_trace import ALTERNATIVE, PRIMARY, SOL, TOOL_FIELDS, verified_normalized_diagnosis
from test_foundation_trace import edit_requests, repack
from treatment_trace import Treatment
from verify_first_investigation import parse_json, require, trace


class TreatmentProgressTests(unittest.TestCase):
    def test_progress_uses_only_views_visible_before_batch(self):
        class View(dict):
            @property
            def exact(self):
                return self['rows'], self['targetIdentity']

        evidence = 'bacd599c-8a02-4035-9d51-d2083868da3c'
        detail = View(viewId=f'{evidence}/1', source={'tool': 'get_pod'}, status='Success',
                      rows=[{'name': 'backend'}], targetIdentity=None, limitation=None,
                      totalStoredRows=2, nextOffset=None)
        recovered = View(detail, viewId=f'{evidence}/0', rows=[{'kind': 'Pod'}], nextOffset=1)
        history = {'tool': 'get_evidence', 'evidenceId': evidence, 'offset': 0}
        views = [detail]
        treatment = Treatment('B1', 3)
        treatment.observe_context(views)
        views.append(recovered)

        treatment.progress([history], [recovered])
        self.assertEqual(treatment.streak, 0)
        treatment.observe_context(views)
        treatment.progress([history], [recovered])
        self.assertEqual(treatment.streak, 1)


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
        mode, controlled = fixture['mode'], start['treatment'] == 'C1'
        require(start['treatmentVersion'] == (4 if controlled else 3), 'unexpected writer treatment contract')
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


def sol_fixtures(lines, expanded=False):
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from recommendation.inputs import FIXTURES, load_export
    from recommendation.planner import plan, replay, report, request

    supervisor = runpy.run_path(str(root / 'scripts/supervise-qwen-high-s03.py'))
    export = supervisor['verify_artifacts']
    outcomes = {
        'revise': (5, 'ModelFinalized'), 'sol-repair': (2, 'ModelAbstained'),
        'sol-refused': (1, 'ProviderRefusal'), 'sol-filtered': (1, 'ProviderContentFiltered'),
        'sol-rate': (1, 'ProviderHttp429'), 'sol-malformed': (2, 'CorrectionLimit'),
        'sol-model': (1, 'UnexpectedModel'), 'sol-ambiguous': (1, 'ProviderTransportOrEnvelope'),
        'sol-cancelled': (1, 'Requested'), 'sol-timeout': (1, 'ProviderTimeout'),
        'sol-quota': (1, 'ProviderQuotaInsufficient'), 'sol-stale-quota': (2, 'ProviderQuotaInsufficient'),
        'sol-inconsistent-usage': (1, 'InconsistentProviderUsage'), 'high-overrun': (1, 'ReportedCompletionOverrun'),
    }
    if expanded:
        outcomes = {mode: outcomes[mode] for mode in ('revise', 'sol-repair')}
    settings = supervisor['SOL_20K_SETTINGS' if expanded else 'SOL_SETTINGS']
    remaining = set(itertools.product(('B1', 'C1'), outcomes))
    verified = rejected = handoffs = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        incident, result = fixture['incident'], fixture['result']
        trace(raw, incident, result, foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        start = records[0]
        mode, treatment = fixture['mode'], start['treatment']
        remaining.remove((treatment, mode))
        require(start['model'] == SOL and start['budgetVersion'] == settings['budgetVersion'],
                'wrong Sol configuration')
        attempts = [e for e in records if e.get('type') == 'request']
        responses = [e for e in records if e.get('type') == 'response']
        require((len(attempts), result['terminationReason']) == outcomes[mode], 'wrong Sol outcome or physical allowance')
        if mode == 'revise':
            body = parse_json(attempts[0]['body'])
            schema = body['response_format']['json_schema']
            branches = {b['properties']['intent']['enum'][0]: b['properties']
                        for b in schema['schema']['properties']['decision']['anyOf']}
            require(set(branches) == {'Investigate', 'Finalize', 'Abstain'}, 'missing intent in strict schema')
            tools = branches['Investigate']['toolRequests']['items']['properties']['request']['anyOf']
            require({t['properties']['tool']['enum'][0] for t in tools} == set(TOOL_FIELDS), 'missing tool branches')
            final = parse_json(parse_json(attempts[-1]['body'])['messages'][1]['content'])
            require(final['allowedIntents'] == 'Finalize or Abstain' and final['remainingDispatches'] == 1
                    and [r['accountedOutput'] for r in responses] == list(range(6900, 34501, 6900)),
                    'Sol reserve or completion accounting mismatch')
            require(all(r['usage']['cached'] == 200 and r['usage']['cacheWrite'] == 100
                        and r['usage']['reasoning'] == 300 for r in responses), 'missing token detail')
        if mode in ('sol-repair', 'sol-rate', 'sol-malformed'):
            r = responses[0]
            require(all(r['usage'][k] is None for k in ('input', 'output', 'total', 'reasoning', 'cached'))
                    and r['accountedInput'] == attempts[0]['estimate'] and r['accountedOutput'] == 6900,
                    'missing usage did not consume the reservation')
            if mode == 'sol-rate':
                require(r['quota']['retryAfterSeconds'] == 7 and r['errorMessage'] is None, 'unsafe rate-limit receipt')
        if mode == 'sol-inconsistent-usage':
            require(responses[0]['usage']['inconsistent'] and responses[0]['accountedOutput'] == 6900,
                    'inconsistent usage released completion capacity')
        require(b'private refusal canary' not in raw and b'private error canary' not in raw
                and b'private transport canary' not in raw, 'provider text entered the journal')

        # Exercise the actual export writer and consumer. Only the ACTIVE interval is simulated.
        if treatment == 'B1' and mode in ('revise', 'sol-repair', 'sol-refused', 'sol-malformed'):
            with tempfile.TemporaryDirectory() as work, patch.dict(export.__globals__, verify_active=lambda *_: None):
                directory = Path(work)
                details = export(directory, {}, incident, raw, result, settings)
                packet, checked = load_export(directory / 'export.json', details['exportSha256'])
                require(details == checked, 'different admission at the Planner boundary')
                if mode == 'revise':
                    require(details['status'] == 'Admitted' and request(packet)['model'] == ALTERNATIVE,
                            'Sol did not reach the existing Groq Planner')
                    proposal = parse_json((FIXTURES / 'diagnosed-reply.json').read_bytes())
                    proposal['diagnosisRef'] = packet['diagnosisRef']
                    proposal['precondition']['viewId'] = packet['views'][-1]['viewId']
                    accepted = replay(packet, [json.dumps(proposal)])
                    denied = replay(packet, [json.dumps(dict(proposal, parameters={'replicas': 4}))])
                    failed = replay(packet, [])
                    require((accepted['status'], denied['status'], failed['status']) ==
                            ('PolicyAccepted', 'DeniedByPolicy', 'PlanningFailed')
                            and 'Proposed parameters' in report(packet, details, accepted),
                            'unexpected recommendation policy or report')
                else:
                    def unexpected(*_):
                        raise AssertionError('unadmitted diagnosis reached Planner')
                    expected = 'Abstained' if mode == 'sol-repair' else 'IncompleteInvestigation'
                    require(details['status'] == expected and plan(packet, unexpected)['status'] == 'NoAction'
                            and result['terminationReason'] in report(packet, details, replay(packet, [])),
                            'unexpected noncompletion report')
                handoffs += 1
        elif mode == 'revise':
            verified_normalized_diagnosis(raw, incident, result)

        def first_response(entries):
            return next(e for e in entries if e.get('type') == 'response')

        changes = [lambda rec, d=d: rec[0].update(d) for d in (
            dict(budgetVersion=4), dict(provider='groq'), dict(providerEndpoint='https://api.groq.com/'),
            dict(providerProfile='free'), dict(modelEffort='high'), dict(maxCompletion=3000))]
        if expanded:
            changes += [lambda rec, d=d: rec[0].update(d) for d in (
                dict(budgetVersion=5), dict(inputLimit=16000), dict(dispatchLimit=6),
                dict(providerProfile='development-sol-medium'))]

        def add_sampling(body, _ctx, _record):
            body['temperature'] = 0
            return True
        changes.append(lambda rec: edit_requests(rec, add_sampling))
        if responses:
            changes.append(lambda rec: first_response(rec)['quota'].update(remainingDailyRequests=7))
            if mode == 'revise':
                changes.append(lambda rec: first_response(rec).update(reportedModel=ALTERNATIVE))
                changes.append(lambda rec: first_response(rec)['usage'].update(cacheWrite=7000))
        for mutate in changes:
            modified = copy.deepcopy(records)
            mutate(modified)
            sealed, altered = repack(modified)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, incident, altered, foundation=True)
            rejected += 1
        verified += 1
    require(not remaining, 'missing Sol fixtures')
    print(f'Accepted {verified} Sol journals and {handoffs} mock Path A exports. Rejected {rejected} resealed mutations.')


def transport_fixtures(lines):
    remaining = {
        'narrow': 'ModelFinalized', 'corrected': 'ModelFinalized', 'abstain': 'ModelAbstained',
        'repeat': 'CorrectionLimit', 'missing': 'ModelAbstained', 'unbound': 'ModelAbstained',
        'false-status': 'ModelAbstained', 'absence': 'ModelAbstained', 'cause': 'ModelAbstained',
        'wrong-reference': 'ModelAbstained', 'wrong-endpoint': 'ModelAbstained', 'wrong-observation': 'ModelAbstained',
        'mechanism': 'ModelAbstained', 'actual-status': 'ModelFinalized',
        'baseline': 'ModelAbstained',
    }
    count = len(remaining)
    rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        mode = fixture['mode']
        require(fixture['result']['terminationReason'] == remaining.pop(mode), 'unexpected mock outcome')
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        records = list(map(parse_json, raw.splitlines()))
        if mode in ('narrow', 'corrected'):
            altered = copy.deepcopy(records)
            observation = next(e for e in altered if e.get('source', {}).get('tool') == 'probe_http')
            observation['rows'][0]['target']['requestId'] = 'unbound'
            sealed, result = repack(altered)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
        if mode == 'repeat':
            changed = next(e for e in records if e.get('type') == 'rejected')
            changed['rule'] = 'Ground Supported or Contradicted status with observed evidence.'
            sealed, result = repack(records)
            with unittest.TestCase().assertRaises(ValueError):
                trace(sealed, fixture['incident'], result, foundation=True)
            rejected += 1
    require(not remaining, 'missing mock transport fixtures')
    print(f'Accepted {count} mock transport trajectories. Rejected {rejected} resealed mutations.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--development-fixtures']:
        development_fixtures(sys.stdin)
    elif sys.argv[1:] == ['--qwen-high-fixtures']:
        qwen_high_fixtures(sys.stdin)
    elif sys.argv[1:] == ['--sol-fixtures']:
        sol_fixtures(sys.stdin)
    elif sys.argv[1:] == ['--sol-20k-fixtures']:
        sol_fixtures(sys.stdin, expanded=True)
    elif sys.argv[1:] == ['--transport-observation-fixtures']:
        transport_fixtures(sys.stdin)
    else:
        writer_fixtures(sys.stdin)
