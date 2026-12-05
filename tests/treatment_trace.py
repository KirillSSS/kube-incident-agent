"""Reconstruct version-one treatment state using only the verified journal prefix."""
from foundation_trace import (canonical, integer, text, tool_binding_failure, validate_tool_arguments,
                              validate_tool_identity)
from shared_capacity import projection_key
from verify_first_investigation import require


def references(ids, visible):
    return isinstance(ids, list) and len(ids) <= 5 and all(isinstance(i, str) and i in visible for i in ids) and len(ids) == len(set(ids))


def observed(v):
    return (v['status'] == 'Success' or v['status'] == 'Partial' and bool(v['rows'])
            or v['status'] == 'NotFound' and v['source']['tool'] in ('get_deployment', 'get_service', 'get_config_map', 'get_pod'))


def validate_notes(control, visible):
    require(isinstance(control, dict) and set(control) == {'updates', 'leading', 'question', 'assessment'},
            'invalid controlled decision fields')
    updates = control['updates']
    require(isinstance(updates, list) and len(updates) <= 5, 'invalid hypothesis updates')
    updated = set()

    for h in updates:
        require(set(h) == {'slot', 'statement', 'status', 'support', 'refute'} and integer(h['slot'], 1, 5)
                and h['slot'] not in updated and text(h['statement'], 240)
                and h['status'] in ('Plausible', 'Supported', 'Contradicted', 'Unresolved')
                and all(references(h[k], visible) for k in ('support', 'refute')), 'invalid hypothesis')
        updated.add(h['slot'])
    lead, question, a = (control[k] for k in ('leading', 'question', 'assessment'))
    require(lead is None or integer(lead, 1, 5), 'invalid slot')
    require(question is None or text(question, 240), 'invalid question')
    if a is not None:
        require(isinstance(a, dict) and set(a) == {'symptomViews', 'mechanismViews', 'alternatives',
                'contradictions', 'uncertainty', 'sufficient', 'justification'} and type(a['sufficient']) is bool
                and all(references(a[k], visible) for k in ('symptomViews', 'mechanismViews'))
                and all(text(a[k], 240) for k in ('alternatives', 'contradictions', 'uncertainty', 'justification')),
                'invalid assessment fields')


def control_result(prior, intent, control, claims, visible):
    if control is None:
        return 'ControlContract', 'Include control in the decision.'

    def grounded(ids):
        return bool(ids) and all(observed(visible[ref]) for ref in ids)

    updates, lead, assessment = (control[k] for k in ('updates', 'leading', 'assessment'))
    slots = {h['slot']: h for h in prior['hypotheses']}
    slots.update((h['slot'], h) for h in updates)
    rule = None
    if any(h['status'] == 'Supported' and not grounded(h['support'])
           or h['status'] == 'Contradicted' and not grounded(h['refute']) for h in updates):
        rule = 'Ground Supported or Contradicted status with observed evidence.'
    elif lead is not None and lead not in slots:
        rule = 'Select a registered leading slot or null.'
    elif intent == 'Investigate' and not control['hasQuestion']:
        rule = 'Supply a concise discriminating question for Investigate.'
    elif intent != 'Finalize' and assessment is not None:
        rule = 'Supply assessment only on Finalize.'
    if rule:
        return 'ControlContract', rule
    if intent == 'Finalize' and not (
        lead in slots and slots[lead]['status'] == 'Supported'
        and assessment and assessment['sufficient'] and grounded(assessment['symptomViews'])
        and grounded(assessment['mechanismViews'])
        and bool(set(slots[lead]['support']) & set(assessment['mechanismViews']))
        and claims and all(grounded(refs) for refs in claims)
    ):
        return 'InsufficientEvidence', (
            'Finalize needs a supported leading cause, observed symptom and mechanism references linked to its support, '
            'grounded claims and an explicit assessment of alternatives, contradictions, uncertainty and sufficiency. '
            'Revise, investigate or abstain.')
    return None, None


def update(prior, control, decision, visible, gate_failure=False):
    validate_notes(control, visible)
    diagnosis = decision['diagnosis']
    claims = [c['evidenceViews'] for c in diagnosis['factualClaims']] if diagnosis else None
    reason, _ = control_result(prior, decision['intent'], dict(control, hasQuestion=control['question'] is not None),
                               claims, visible)
    require(reason == ('InsufficientEvidence' if gate_failure else None), 'controlled gate mismatch')
    slots = {h['slot']: h for h in prior['hypotheses']}
    slots.update((h['slot'], h) for h in control['updates'])
    return dict(hypotheses=[slots[k] for k in sorted(slots)], leading=control['leading'], question=control['question'])


def valid_shape(shape):
    intent = shape['intent']
    return (intent in ('Investigate', 'Finalize', 'Abstain') and shape['hasDiagnosis'] is (intent == 'Finalize')
            and (integer(shape['toolCount'], 1, 3) if intent == 'Investigate' else integer(shape['toolCount'], 0, 0))
            and integer(shape['limitationCount'], 1 if intent == 'Abstain' else 0, 12))


def control_inputs(data, intent, visible):
    require(set(data) == {'claimViews', 'control'}, 'invalid controlled rejection input')
    claims = data['claimViews']
    if intent == 'Finalize':
        require(isinstance(claims, list) and len(claims) <= 16 and all(
            isinstance(refs, list) and len(refs) <= 16 and all(isinstance(ref, str) and ref in visible for ref in refs)
            for refs in claims), 'invalid candidate references')
    else:
        require(claims is None, 'unexpected candidate references')

    control = data['control']
    if control is not None:
        require(set(control) == {'updates', 'leading', 'hasQuestion', 'assessment'}
                and type(control['hasQuestion']) is bool, 'invalid control input')
        lead = control['leading']
        require(lead is None or integer(lead, 1, 5), 'invalid leading slot')
        updates = control['updates']
        require(isinstance(updates, list) and len(updates) <= 5, 'invalid rejected updates')
        seen = set()
        for h in updates:
            require(set(h) == {'slot', 'status', 'support', 'refute'} and integer(h['slot'], 1, 5)
                    and h['slot'] not in seen and h['status'] in ('Plausible', 'Supported', 'Contradicted', 'Unresolved')
                    and references(h['support'], visible) and references(h['refute'], visible), 'invalid rejected hypothesis')
            seen.add(h['slot'])
        assessment = control['assessment']
        if assessment is not None:
            require(set(assessment) == {'symptomViews', 'mechanismViews', 'sufficient'}
                    and type(assessment['sufficient']) is bool
                    and references(assessment['symptomViews'], visible)
                    and references(assessment['mechanismViews'], visible), 'invalid rejected assessment')
    return control, claims


def verify_control_rejection(event, state, visible):
    shape = event['shape']
    require(valid_shape(shape), 'invalid controlled rejection shape')
    intent = shape['intent']
    control, claims = control_inputs(event['controlInput'], intent, visible)
    reason, rule = control_result(state, intent, control, claims, visible)
    require(reason is not None and (event['reason'], event['rule']) == (reason, rule), 'incorrect controlled rejection')


FINAL_ONLY_RULE = 'Choose Finalize or Abstain.'
TRUNCATED_RULE = 'Completion limit reached. Return one concise, complete decision. Keep claims and alternatives brief.'
RETENTION_SHAPE = 'Use retainViews=[] or up to five exposed viewIds.'
RETENTION_REFERENCE = 'Copy only previously exposed viewIds.'
INTENT_RULES = {
    'Investigate': 'Investigate requires 1-3 toolRequests and diagnosis=null.',
    'Finalize': 'Finalize requires toolRequests=[] and a complete diagnosis.',
    'Abstain': 'Abstain requires toolRequests=[] and diagnosis=null and at least 1 limitation(s).',
}
NOTE_RULES = {
    'HypothesisShape': 'Use unique slots 1-5, a valid status, concise text and exposed viewIds.',
    'AssessmentShape': 'Use exposed references and concise text for each assessment field.',
}


def verify_finalization_only(event, phase, final_only):
    shape = event['shape']
    require(phase == 'decision' and final_only and valid_shape(shape) and shape['intent'] == 'Investigate'
            and event['rule'] == FINAL_ONLY_RULE and event['argumentErrors'] is None, 'impossible finalization-only rejection')


def verify_rejection(event, treatment, phase, final_only, response, cursors, observations, event_subjects):
    """Check the recorded validation boundary and replay the checks after shared validation."""
    require({'validationStage', 'controlInput', 'bindingTools'} <= event.keys(), 'missing current rejection fields')
    stage = event['validationStage']
    code, rule, shape = (event[k] for k in ('reason', 'rule', 'shape'))
    require('gateCandidate' not in event and 'gateControl' not in event, 'unexpected legacy gate input')
    data, tools = event['controlInput'], event['bindingTools']
    reached_policy = stage in ('policy', 'binding')
    require((data is not None) == reached_policy and (tools is not None) == (stage == 'binding'),
            'missing or misplaced rejection inputs')
    if code != 'ToolArguments':
        require(event['argumentErrors'] is None, 'unexpected argument diagnostics')

    if stage == 'provider':
        reason = response['rejection'] or 'IncompleteChoice'
        feedback = response['errorMessage'] if phase == 'generation-rejected' else TRUNCATED_RULE if reason == 'Truncated' else None
        require(phase in ('invalid', 'generation-rejected') and shape is None and (code, rule) == (reason, feedback),
                'rejection differs from provider response')
        return
    require(phase == 'decision', 'local validation requires a complete provider response')
    if stage == 'parse':
        parse_rules = {
            'MalformedDecisionJson': {'Return one JSON object with unique fields and bounded nesting.'},
            'MalformedJson': {None},
            'InvalidEvidenceAssertion': {'Include assertions as an array of at most 16 entries.',
                                         'Each assertion requires viewId, row, subject, field and value.',
                                         'Only Finalize may include typed assertions.'},
            'RetentionContract': {RETENTION_SHAPE},
        }
        require(shape is None and (text(rule) if code == 'DecisionSchemaMismatch'
                                   else rule in parse_rules.get(code, ())), 'invalid parse rejection')
        return
    require(isinstance(shape, dict) and set(shape) == {'intent', 'toolCount', 'hasDiagnosis', 'limitationCount'}
            and shape['intent'] in ('Investigate', 'Finalize', 'Abstain', 'unrecognized')
            and type(shape['hasDiagnosis']) is bool and all(integer(shape[k]) for k in ('toolCount', 'limitationCount')),
            'invalid parsed decision shape')
    intent = shape['intent']
    if stage == 'envelope':
        if code == 'UnknownIntent':
            require(intent == 'unrecognized' and rule == 'Use exactly Investigate, Finalize, Abstain.', 'invalid intent rejection')
        elif code in ('InvalidAbstention', 'IntentPayloadMismatch'):
            require(intent != 'unrecognized' and shape['limitationCount'] <= 12 and not valid_shape(shape)
                    and (code == 'InvalidAbstention') == (intent == 'Abstain') and rule == INTENT_RULES[intent],
                    'invalid intent/payload rejection')
        elif code in ('InvalidDiagnosis', 'UnseenEvidenceView', 'UnseenRootIdentity'):
            require(intent == 'Finalize' and valid_shape(shape), 'diagnosis rejection without valid Finalize envelope')
        elif code in ('ToolArguments', 'PodWorkloadMismatch', 'UnseenPodIdentity'):
            require(intent == 'Investigate' and valid_shape(shape), 'tool rejection without valid Investigate envelope')
            if code == 'ToolArguments':
                errors = event['argumentErrors']
                require(rule is None and isinstance(errors, list) and errors
                        and all(integer(e['requestIndex'], 0, shape['toolCount'] - 1) for e in errors),
                        'tool diagnostics do not match request shape')
        else:
            valid_rules = {'schemaVersion must equal 1.'}
            if intent != 'unrecognized':
                valid_rules.add('limitations must contain up to 12 valid text entries.')
            if intent == 'Investigate' and valid_shape(shape):
                valid_rules.add('Each toolRequests entry requires a valid purpose and typed request.')
            require(code == 'InvalidEnvelope' and rule in valid_rules, 'unexpected envelope rejection')
        return
    require(valid_shape(shape), 'invalid envelope reached later validation')
    if stage == 'assertions':
        require(intent == 'Finalize' and code == 'InvalidEvidenceAssertion' and text(rule), 'unexpected factual assertion rejection')
    elif stage == 'retention':
        require((code, rule) == ('RetentionContract', RETENTION_REFERENCE), 'unexpected retention rejection')
    elif stage == 'notes':
        require(code in NOTE_RULES and rule == NOTE_RULES[code], 'unexpected note shape rejection')
    elif reached_policy:
        control, claims = control_inputs(data, intent, treatment.exposed)
        expected = (None, None)
        if treatment.controlled:
            expected = control_result(treatment.state, intent, control, claims, treatment.exposed)
        if expected[0] is None and final_only and intent == 'Investigate':
            expected = ('FinalizationOnly', FINAL_ONLY_RULE)
        if stage == 'binding':
            require(expected[0] is None and intent == 'Investigate' and isinstance(tools, list)
                    and len(tools) == shape['toolCount'], 'binding reached before prior checks passed')
            for tool in tools:
                validate_tool_arguments(tool)
            visible = list(treatment.exposed.values())
            for tool in tools:
                validate_tool_identity(tool, visible)
            for tool in tools:
                failure = tool_binding_failure(tool, cursors, observations, event_subjects)
                if failure is not None:
                    expected = ('SessionBinding', failure)
                    break
        require(expected[0] is not None and (code, rule) == expected, 'rejection differs from first failed predicate')
    else:
        require(False, 'unknown decision-validation stage')


class Treatment:
    def __init__(self, mode, version):
        self.version = version
        self.controlled = mode == 'C1'
        self.state = dict(hypotheses=[], leading=None, question=None)
        self.retained = []
        self.exposed = {}
        self.current = []
        self.streak = 0
        self.latest = {}
        self.recovered = set()
        self.pending_progress = False

    def observe_context(self, views):
        self.current = views
        self.exposed.update((v['viewId'], v) for v in views)

    def fields(self):
        fields = dict(retainViews=self.retained)
        if self.controlled:
            fields.update(state=self.state, replan=self.streak >= 2)
        return fields

    def decision(self, event, decision):
        retention = event['retention']
        require(references(retention, self.exposed), 'invalid retained reference')
        fields = dict(retainViews=retention)
        if self.controlled:
            fields.update(state=update(self.state, event['control'], decision, self.exposed), replan=False)
        elif event['control'] is not None:
            validate_notes(event['control'], self.exposed)
        return fields

    def commit(self, fields):
        self.retained = fields['retainViews']
        self.state = fields.get('state')
        self.pending_progress = True

    def progress(self, tools, views):
        def normalize(x, ignored):
            if isinstance(x, list):
                return [normalize(v, ignored) for v in x]
            if isinstance(x, dict):
                return {k: normalize(v, ignored) for k, v in x.items() if k not in ignored}
            return x

        def material(view):
            source = view['source']
            ignored = {'resourceVersion'}
            if source['tool'] == 'probe_http':
                ignored.update(('elapsedMs', 'requestId'))
            payload = {k: view[k] for k in ('rows', 'targetIdentity', 'status', 'limitation', 'totalStoredRows', 'nextOffset')}
            payload['rows'], payload['targetIdentity'] = view.exact
            if self.version >= 2:
                payload.update(source=source, offset=view['viewId'].split('/')[1])
            return projection_key(normalize(payload, ignored))

        represented = {material(view) for view in self.current}
        visible_ids = {view['viewId'] for view in self.current}
        changed = False
        for tool, v in zip(tools, views):
            key = canonical(tool)
            fingerprint = material(v)
            useful = v['status'] in ('Success', 'NotFound') or v['status'] == 'Partial' and v['rows']
            if tool['tool'] == 'get_evidence':
                if self.version == 1:
                    vid = v['viewId']
                    if vid not in visible_ids and vid not in self.recovered:
                        changed = True
                        self.recovered.add(vid)
                elif useful and fingerprint not in represented and fingerprint not in self.recovered:
                    changed = True
                    self.recovered.add(fingerprint)
            else:
                changed |= bool(useful and self.latest.get(key) != fingerprint)
                self.latest[key] = fingerprint
            represented.add(fingerprint)
        self.streak = 0 if changed else self.streak + 1
        self.pending_progress = False
