"""One evidence-only reference screening. Default action is offline preparation."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import time

from foundation_trace import ALTERNATIVE, PRIMARY, validate_decision
import reference_evaluation
from verify_first_investigation import parse_json, require

FIXTURES = Path(__file__).parent / 'fixtures' / 'reference-screen'
STATE = Path.home() / '.local/state/kube-incident-agent'
SOL = 'gpt-6.2-sol'
ASTRA = 'gpt-6.2-astra'
PROFILES = [(PRIMARY, 'medium'), (PRIMARY, 'high'), (ALTERNATIVE, 'medium'),
            (ALTERNATIVE, 'high'), (SOL, 'medium')]
INSTRUCTIONS = (
    'Interpret only the supplied Kubernetes evidence and reported symptom. Return one JSON decision. '
    'Choose Finalize if the scoped root entity and underlying mechanism have decisive support. '
    'Cite view IDs for observed facts. Distinguish observation from inference in causalMechanism, '
    'address alternatives and state unverified links. Otherwise choose Abstain and explain specific '
    'missing evidence and any plausible, unconfirmed mechanism. No additional tools are available. '
    'Use schemaVersion 1, toolRequests=[], and null for an unobserved UID. JSON schema: '
)

def wire(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False).encode()

def plan(astra=False, version=1):
    schema = parse_json((FIXTURES / 'terminal-schema.json').read_bytes())
    profiles = [(ASTRA, 'medium')] if astra else PROFILES
    slots = []
    for case in range(4 if version == 1 else 8):
        source = FIXTURES if case < 4 else FIXTURES / 'v2'
        evidence = parse_json((source / f'{case+1}.json').read_bytes())
        messages = [dict(role='system', content=INSTRUCTIONS + wire(schema).decode()),
                    dict(role='user', content=wire(evidence).decode())]
        for offset in range(len(profiles)):
            model, effort = profiles[(case+offset) % len(profiles)]
            body = dict(model=model, reasoning_effort=effort, messages=messages,
                        max_completion_tokens=6000 if version == 1 else 6900, stream=False)
            if model == ALTERNATIVE:
                body.update(reasoning_format='hidden', response_format={'type': 'json_object'})
            else:
                body['response_format'] = dict(type='json_schema', json_schema=dict(
                    name='diagnosis', strict=True, schema=schema))
            if model in (SOL, ASTRA):
                body.update(store=False, service_tier='default')
            require(len(wire(body)) < 15000, 'request exceeds frozen screening size')
            slots.append((body, evidence))
    return slots

def descriptor(slots):
    return [hashlib.sha256(wire(body)).hexdigest() for body, _ in slots]

def validate(content, evidence):
    envelope = parse_json(content)
    require(isinstance(envelope, dict) and set(envelope) == {'decision'}, 'invalid decision envelope')
    decision = envelope['decision']
    require(isinstance(decision, dict) and decision.get('intent') in ('Finalize','Abstain'), 'invalid terminal intent')
    validate_decision(decision, decision['intent'], evidence['views'], evidence['namespace'])
    if decision['intent'] == 'Finalize':
        claims = decision['diagnosis']['factualClaims']
        require(claims and all(c['evidenceViews'] for c in claims), 'missing cited factual evidence')
    return decision['intent']

def field_map(value):
    return value if isinstance(value, dict) else {}


class UniqueFields(dict):
    """Keep distinct siblings while recording keys with ambiguous values."""

    def __init__(self, pairs):
        super().__init__()
        self.duplicates = set()
        for key, value in pairs:
            if key in self:
                del self[key]
                self.duplicates.add(key)
            elif key not in self.duplicates:
                self[key] = value


def usage_fields(raw):
    """Project numeric usage even when another usage field or the reply is malformed."""
    prompt = field_map(raw).get('prompt_tokens_details')
    completion = field_map(raw).get('completion_tokens_details')
    counts = dict(input=field_map(raw).get('prompt_tokens'), output=field_map(raw).get('completion_tokens'),
                  total=field_map(raw).get('total_tokens'), cached=field_map(prompt).get('cached_tokens'),
                  cacheWrite=field_map(prompt).get('cache_write_tokens'),
                  reasoning=field_map(completion).get('reasoning_tokens'))
    malformed = any(
        (value is not None and not isinstance(value, dict)) or bool(getattr(value, 'duplicates', ()))
        for value in (raw, prompt, completion)
    )
    for name, value in counts.items():
        if value is not None and (type(value) is not int or value < 0):
            counts[name] = None
            malformed = True
    return counts, malformed


def assess(envelope, status, body, evidence):
    usage = envelope['usage']
    complete = all(usage[k] is not None for k in ('input', 'output', 'total'))
    consistent = not envelope['usageMalformed']
    for part, whole in [('cached', 'input'), ('cacheWrite', 'input'), ('reasoning', 'output')]:
        if usage[part] is not None and usage[whole] is not None:
            consistent &= usage[part] <= usage[whole]
    if complete:
        consistent &= usage['total'] == usage['input'] + usage['output']
    if usage['output'] is not None:
        consistent &= usage['output'] <= body['max_completion_tokens']
    receipt = dict(http=status, model=envelope.get('model'), usage=usage, usageConsistent=consistent,
                   usageComplete=complete)
    if status != 200:
        return dict(receipt, outcome='ProviderHttpError', envelopeIssue=envelope.get('envelopeIssue'), **envelope['error'])
    receipt['finish'] = field_map(envelope.get('choice')).get('finish', envelope.get('finish'))
    if envelope.get('envelopeIssue'):
        return dict(receipt, outcome='InvalidProviderEnvelope', diagnostic=envelope['envelopeIssue'])
    model, returned = body['model'], envelope.get('model') or ''
    if returned != model and not (model in (SOL, ASTRA) and re.fullmatch(re.escape(model)+r'-\d{4}-\d{2}-\d{2}', returned)):
        return dict(receipt, outcome='ModelMismatch')
    choice = envelope['choice']
    if choice['refusal']:
        return dict(receipt, outcome='Refusal')
    if choice['role'] != 'assistant' or choice['nativeTool'] or choice['finish'] != 'stop':
        return dict(receipt, outcome='IncompleteOrUnexpectedChoice')
    receipt['content'] = choice.get('content')
    try:
        receipt['intent'] = validate(receipt['content'], evidence)
    except (ValueError, KeyError, TypeError, RecursionError):
        return dict(receipt, outcome='InvalidDecision')
    return dict(receipt, outcome='ValidDecision')


def sensitive(text, key):
    return (bool(key and key in text) or
            bool(re.search(r'(?i)\b(?:sk-[a-z0-9_-]{12,}|gsk_[a-z0-9_-]{12,}|bearer\s+\S+)', text)))


def safe_id(value, key):
    if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_./:-]{1,160}', value) and not sensitive(value, key):
        return value
    return None


def error_summary(error, key):
    """Retain fixed diagnostics and shape metadata. Provider errors can echo arbitrary inputs."""
    error = field_map(error)
    message = error.get('message')
    generation = error.get('failed_generation')
    summary = dict(code=safe_id(error.get('code'), key), errorType=safe_id(error.get('type'), key),
                   diagnostic=None, failedGeneration=None)
    if isinstance(message, str):
        label = message[:2048].lower()
        summary['diagnostic'] = next((name for pattern, name in (
            (r'json.schema|response_format', 'SchemaOrResponseFormat'),
            (r'json|generat', 'GenerationFormat'),
            (r'rate.limit|quota', 'RateOrQuota'),
            (r'invalid request', 'InvalidRequest'),
        ) if re.search(pattern, label)), 'ProviderMessageWithheld')
    if generation is not None:
        details = dict(shape='NonText', bytes=None, intent=None)
        if isinstance(generation, str):
            details.update(shape='NonJson', bytes=len(generation.encode('utf-8', errors='replace')))
            try:
                parsed = parse_json(generation)
            except (ValueError, RecursionError):
                pass
            else:
                details['shape'] = 'JsonObject' if isinstance(parsed, dict) else 'JsonOther'
                intent = field_map(field_map(parsed).get('decision')).get('intent')
                if intent in ('Finalize', 'Abstain', 'Investigate'):
                    details['intent'] = intent
        summary['failedGeneration'] = details
    return summary


def receipt_envelope(data, status, key=None, parse_issue=None):
    """Project usage first and preserve enough sanitized material to replay assessment."""
    usage, malformed = usage_fields(field_map(data).get('usage'))
    malformed |= 'usage' in getattr(data, 'duplicates', ())
    envelope = dict(model=safe_id(field_map(data).get('model'), key), usage=usage, usageMalformed=malformed)
    if status != 200:
        envelope['error'] = error_summary(field_map(data).get('error'), key)
        if parse_issue:
            envelope['envelopeIssue'] = parse_issue
        return envelope
    if parse_issue:
        return dict(envelope, envelopeIssue=parse_issue)
    choices = field_map(data).get('choices')
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return dict(envelope, envelopeIssue='ExpectedOneChoice')
    choice = choices[0]
    message = choice.get('message')
    if not isinstance(message, dict):
        return dict(envelope, envelopeIssue='ExpectedMessageObject', finish=safe_id(choice.get('finish_reason'), key))
    projected = dict(finish=safe_id(choice.get('finish_reason'), key), role=safe_id(message.get('role'), key),
                     refusal=bool(message.get('refusal')), nativeTool=bool(message.get('tool_calls') or message.get('function_call')))
    if projected == dict(finish='stop', role='assistant', refusal=False, nativeTool=False):
        content = message.get('content')
        if isinstance(content, str) and len(json.dumps(content).encode()) <= 65536:
            try:
                content.encode('utf-8')
                decoded = json.dumps(parse_json(content), ensure_ascii=False)
            except UnicodeEncodeError:
                return dict(envelope, envelopeIssue='InvalidContentEncoding')
            except (ValueError, RecursionError):
                decoded = content
            if not sensitive(content, key) and not sensitive(decoded, key):
                projected['content'] = content
    return dict(envelope, choice=projected)


def decode_reply(raw, status, key):
    duplicate = False

    def collect(pairs):
        nonlocal duplicate
        fields = UniqueFields(pairs)
        duplicate |= bool(fields.duplicates)
        return fields

    data = json.loads(raw, object_pairs_hook=collect)
    return receipt_envelope(data, status, key, 'DuplicateProviderFields' if duplicate else None)


def verify_receipts(slots, directory, evaluation=None, *, diagnostics=True):
    """Recheck frozen request bytes and replay structural assessment without credentials."""
    outcomes = []
    for index, (body, evidence) in enumerate(slots, 1):
        path = directory / f'{index:02}.jsonl'
        if not path.exists():
            if diagnostics:
                print(index, 'Unstarted')
            outcomes.append({'outcome': 'Unstarted'})
            continue
        with path.open('rb') as stream:
            data = stream.read(524289)
        require(len(data) <= 524288, 'receipt exceeds size bound')
        records = [parse_json(line) for line in data.splitlines()]
        require(1 <= len(records) <= 2 and isinstance(records[0], dict), 'slot reservation missing')
        expected = dict(reserved=1, slot=index, request=body)
        if evaluation is not None:
            expected['evaluationSha256'] = evaluation
        elif 'evaluationSha256' in records[0]:
            package_id = records[0]['evaluationSha256']
            require(isinstance(package_id, str) and re.fullmatch(r'[0-9a-f]{64}', package_id),
                    'invalid evaluation package fingerprint')
            expected['evaluationSha256'] = package_id
        require(records[0] == expected, 'slot reservation mismatch')
        outcome = 'ReservedDeliveryUnknown'
        assessment = {'outcome': outcome}
        if len(records) == 2:
            result = records[1]
            outcome = result['outcome']
            if 'envelope' in result:
                envelope = result['envelope']
                require(result.get('envelopeSha256') == hashlib.sha256(wire(envelope)).hexdigest(),
                        'receipt projection digest mismatch')
                replayed = assess(envelope, result['http'], body, evidence)
                require(all(result.get(k) == v for k, v in replayed.items()), 'assessment mismatch')
                assessment = replayed
            else:
                require(outcome == 'TransportOrEnvelopeFailure' and result['usage'] == usage_fields(None)[0]
                        and result['usageComplete'] is False, 'missing assessment evidence')
                assessment = {'outcome': outcome}
            assessment = dict(assessment, elapsedSeconds=result['elapsedSeconds'],
                              requestId=result.get('requestId'), rateLimits=result.get('rateLimits'))
        if diagnostics:
            print(index, outcome)
        outcomes.append(assessment)
    return outcomes


def experiment_name(astra, version):
    base = 'day16-conditional-astra' if astra else 'day16-reference-screen'
    return base if version == 1 else base + '-v2'


def run_one(body, evidence, slot, astra, evaluation=None, version=1):
    openai = body['model'] in (SOL, ASTRA)
    keyfile = STATE / 'openai-api-key' if openai else Path.home()/'.config/kube-incident-agent/groq-api-key'
    with os.fdopen(os.open(keyfile, os.O_RDONLY | os.O_NOFOLLOW)) as src:
        info = os.fstat(src.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
                'expected private owner-only key file')
        key = src.read(513).strip()
    require(key and len(key) <= 512 and key.isascii() and not any(c.isspace() for c in key), 'invalid key')
    directory = STATE / experiment_name(astra, version)
    directory.mkdir(mode=0o700, exist_ok=True)
    require(not directory.is_symlink() and directory.stat().st_uid == os.getuid() and
            not directory.stat().st_mode & 0o077, 'unsafe receipt directory')
    path = directory / f'{slot:02}.jsonl'
    start = time.monotonic()
    with os.fdopen(os.open(path, os.O_WRONLY|os.O_EXCL|os.O_CREAT, 0o600),'wb') as out:
        def record(event):
            out.write(wire(event)+b'\n')
            out.flush()
            os.fsync(out.fileno())
        reservation = dict(reserved=1, slot=slot, request=body)
        if evaluation is not None:
            reservation['evaluationSha256'] = evaluation
        record(reservation)
        fd = os.open(directory, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        host = 'api.openai.com' if openai else 'api.groq.com'
        conn = http.client.HTTPSConnection(host, timeout=60 if version == 1 else 180)
        result = {}
        try:
            conn.request('POST', '/v1/chat/completions' if openai else '/openai/v1/chat/completions',
                         body=wire(body), headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            reply = conn.getresponse()
            request_id = reply.getheader('x-request-id')
            result.update(http=reply.status, requestId=safe_id(request_id, key))
            if version == 2:
                names = ('retry-after', 'x-ratelimit-remaining-requests', 'x-ratelimit-remaining-tokens',
                         'x-ratelimit-reset-requests', 'x-ratelimit-reset-tokens')
                result['rateLimits'] = {name: safe_id(reply.getheader(name), key) for name in names}
            raw = reply.read(262145)
            require(len(raw)<=262144, 'oversize response')
            result['responseSha256'] = hashlib.sha256(raw).hexdigest()
            envelope = decode_reply(raw, reply.status, key)
            assessment = assess(envelope, reply.status, body, evidence)
            result.update(assessment, envelope=envelope, envelopeSha256=hashlib.sha256(wire(envelope)).hexdigest())
        except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
            unknown, _ = usage_fields(None)
            result.update(outcome='TransportOrEnvelopeFailure', errorClass=type(exc).__name__,
                          usage=unknown, usageComplete=False, usageConsistent=True)
        finally:
            conn.close()
        record(dict(result, elapsedSeconds=time.monotonic()-start))
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', type=int, choices=(1, 2), default=1)
    parser.add_argument('--conditional-astra', action='store_true')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--authorized-slot', type=int)
    modes.add_argument('--verify-receipts', action='store_true')
    modes.add_argument('--freeze-evaluation', action='store_true')
    modes.add_argument('--blind-packets', action='store_true')
    modes.add_argument('--results', action='store_true', help='Private paired technical results keyed by blind ID')
    parser.add_argument('--evaluation-dir', type=Path)
    args = parser.parse_args()
    slots = plan(args.conditional_astra, args.version)
    digest = hashlib.sha256(wire(descriptor(slots))).hexdigest()
    pin = 'astra' if args.conditional_astra else 'primary'
    fixture_dir = FIXTURES if args.version == 1 else FIXTURES / 'v2'
    expected = parse_json((fixture_dir/'pins.json').read_bytes())
    require(digest == expected[pin], 'screening request bytes differ from freeze')
    name = experiment_name(args.conditional_astra, args.version)
    directory = args.evaluation_dir or STATE / (name + '-evaluation')
    freeze_options = {} if args.version == 1 else dict(requests=[wire(body).decode() for body, _ in slots],
                                                       rubric_digest=expected['rubric'])
    if args.freeze_evaluation:
        require(not (STATE / name).exists(), 'freeze evaluation before reserving any slots')
        print('Evaluation SHA-256', reference_evaluation.freeze(directory, digest, len(slots), **freeze_options))
    elif args.blind_packets or args.results:
        evaluation, mapping = reference_evaluation.load(directory, digest, len(slots), **freeze_options)
        outcomes = verify_receipts(slots, STATE / name, evaluation, diagnostics=not args.results)
        if args.results:
            print(json.dumps(reference_evaluation.paired(mapping, slots, outcomes), indent=2))
        else:
            print('Blind packets SHA-256', reference_evaluation.export(directory, mapping, slots, outcomes))
    elif args.verify_receipts:
        evaluation = (reference_evaluation.load(directory, digest, len(slots), **freeze_options)[0]
                      if args.evaluation_dir or args.version == 2 else None)
        verify_receipts(slots, STATE / name, evaluation)
    elif args.authorized_slot is None:
        print(f'{len(slots)} frozen requests verified offline, SHA-256 {digest}')
    else:
        require(1 <= args.authorized_slot <= len(slots), 'slot outside matrix')
        evaluation, _ = reference_evaluation.load(directory, digest, len(slots), **freeze_options)
        result = run_one(*slots[args.authorized_slot-1], args.authorized_slot,
                         args.conditional_astra, evaluation, args.version)
        if args.version == 2 and result.get('http') == 429:
            parser.exit(3, 'Rate-limited slot preserved. Review capacity before starting a new slot.\n')
