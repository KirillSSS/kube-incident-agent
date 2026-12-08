"""Bounded Planner transport with fixed provider endpoints and durable reservations."""
import http.client
import json
import os
import re
import signal
import stat
from time import monotonic

from . import preparation
from .inputs import digest, parse_json
from .planner import configuration, plan, replay, wire
from .policy import POLICY_VERSION

ENDPOINTS = {'groq': ('api.groq.com', '/openai/v1/chat/completions'),
             'openai': ('api.openai.com', '/v1/chat/completions')}


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(path.parent)


def save_json(path, value):
    save(path, json.dumps(value, ensure_ascii=True).encode() + b'\n')


def credential(path, provider=None):
    with (os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb')
          if provider else path.open('rb')) as stream:
        if provider:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError('Planner credential file is not private')
        data = stream.read(1025)
    key = data.strip().decode('ascii')
    if len(data) > 1024 or not re.fullmatch(r'[!-~]{1,512}', key):
        raise ValueError('invalid Planner credential file')
    if provider and not key.startswith({'groq': 'gsk_', 'openai': 'sk-'}[provider]):
        raise ValueError('Planner credential does not match the selected provider')
    return key


def tokens(value):
    return value if type(value) is int and 0 <= value <= 2147483647 else None


def mapping(value):
    return value if isinstance(value, dict) else {}


def contains_secret(value, key):
    if isinstance(value, str):
        return key in value
    if isinstance(value, list):
        return any(contains_secret(item, key) for item in value)
    if isinstance(value, dict):
        return any(key in field or contains_secret(item, key) for field, item in value.items())
    return False


def decode(raw, status, body, key, estimate, *, provider='groq', prepared=False):
    try:
        envelope = mapping(parse_json(raw))
    except (ValueError, RecursionError):
        envelope = {}
    usage = mapping(envelope.get('usage'))
    inp, out, total = [tokens(usage.get(field)) for field in ('prompt_tokens', 'completion_tokens', 'total_tokens')]
    cached = tokens(mapping(usage.get('prompt_tokens_details')).get('cached_tokens'))
    cache_write = tokens(mapping(usage.get('prompt_tokens_details')).get('cache_write_tokens')) if provider == 'openai' else None
    reasoning = tokens(mapping(usage.get('completion_tokens_details')).get('reasoning_tokens'))
    completion = body['max_completion_tokens']
    overrun = out is not None and out > completion
    inconsistent = (overrun or None not in (cached, inp) and cached > inp or
                    None not in (cache_write, inp) and (cached or 0) + cache_write > inp or
                    None not in (reasoning, out) and reasoning > out or
                    None not in (total, inp, out) and total != inp + out)
    billed_input = estimate if inp is None else inp
    billed_output = completion if out is None else out
    receipt = dict(http=status, reportedUsage=dict(input=inp, output=out, total=total, cached=cached, reasoning=reasoning),
                   accountedInput=max(estimate, billed_input) if inconsistent else billed_input,
                   accountedOutput=max(completion, billed_output) if inconsistent else billed_output)
    if prepared:
        receipt['usageStatus'] = 'Inconsistent' if inconsistent else 'Missing' if None in (inp, out, total) else 'Reported'
    if provider == 'openai':
        receipt['reportedUsage']['cacheWrite'] = cache_write
    if status != 200:
        return dict(receipt, outcome='ProviderHttpError')
    if not envelope:
        return dict(receipt, outcome='InvalidProviderEnvelope')
    if envelope.get('model') != body['model'] or inconsistent:
        return dict(receipt, outcome='UnexpectedModelOrUsage')
    choices = envelope.get('choices')
    choice = mapping(choices[0]) if isinstance(choices, list) and len(choices) == 1 else {}
    message = mapping(choice.get('message'))
    content = message.get('content')
    if prepared:
        if provider == 'openai' and (
                envelope.get('object') != 'chat.completion' or not isinstance(envelope.get('id'), str)
                or not envelope['id'] or type(choice.get('index')) is not int or choice['index'] != 0):
            return dict(receipt, outcome='InvalidProviderEnvelope')
        finish = choice.get('finish_reason')
        if message.get('refusal') is not None:
            return dict(receipt, outcome='ProviderRefusal')
        if finish == 'content_filter':
            return dict(receipt, outcome='ProviderContentFiltered')
        if finish == 'length':
            return dict(receipt, outcome='Truncated', finish='length')
        if message.get('executed_tools'):
            return dict(receipt, outcome='UnexpectedProviderToolCall')
    if (choice.get('finish_reason') != 'stop' or message.get('role') != 'assistant' or message.get('refusal')
            or message.get('tool_calls') or message.get('function_call')):
        finish = choice.get('finish_reason')
        return dict(receipt, outcome='IncompleteOrUnexpectedChoice',
                    finish=finish if finish in ('length', 'content_filter', 'tool_calls', 'stop') else None)
    if not isinstance(content, str) or key in content:
        return dict(receipt, outcome='InvalidProviderContent')
    try:
        if prepared and len(content.encode()) > 24000:
            return dict(receipt, outcome='InvalidProviderContent')
        if contains_secret(parse_json(content), key):
            return dict(receipt, outcome='InvalidProviderContent')
    except (ValueError, RecursionError):
        if prepared:
            return dict(receipt, outcome='InvalidModelJson')
        # Preserve the v3 Planner's classification of malformed proposals.
    return dict(receipt, outcome='Received', finish='stop', reportedModel=body['model'], content=content)


def run(packet, details, export, key_path, limit, *, metrics=None, receipt_root=None,
        policy_version=POLICY_VERSION, provider='groq', model=None, engineering=False, stabilized=False,
        identity_columns=False):
    model = configuration(policy_version, provider, model)
    options = dict(policy_version=policy_version, provider=provider, model=model, engineering=engineering,
                   stabilized=stabilized, identity_columns=identity_columns)
    prepared = policy_version != POLICY_VERSION
    mode = 'Supervised OpenAI planning' if provider == 'openai' else 'Supervised Groq planning'
    if type(limit) is not int or limit not in ((1,) if prepared else (1, 2)):
        raise ValueError('Planner dispatch allowance does not match the selected contract')
    # A missing diagnosis has zero provider activity, including credential loading.
    if packet['diagnosis'] is None:
        return plan(packet, None, **options)
    directory = (receipt_root or export.parent) / 'planner'
    directory.mkdir(mode=0o700)
    sync_directory(directory.parent)
    authorization = dict(maximumDispatches=limit, exportSha256=details['exportSha256'],
                         diagnosisRef=packet['diagnosisRef'], deadlineSeconds=45)
    if prepared:
        authorization.update(provider=provider, model=model, policyVersion=policy_version)
    if engineering:
        authorization['promptRevision'] = 'day122'
    if stabilized:
        authorization.update(promptRevision='day124b' if identity_columns else 'day124',
                             policyRevision=preparation.POLICY_REVISION)
    save_json(directory / 'authorization.json', authorization)
    receipts = []
    started = 0
    try:
        key = credential(key_path, provider if prepared else None)
    except (OSError, ValueError):
        result = replay(packet, [], **options)
        result.update(mode=mode, reason='Planner credential could not be loaded.',
                      dispatchReservations=0, confirmedResponses=0)
        if prepared:
            result['providerOutcome'] = 'CredentialUnavailable'
        save_json(directory / 'planning.json', result)
        return result

    def expired(_signum, _frame):
        raise TimeoutError('Planner request deadline')

    def choose(body, remaining):
        nonlocal started
        if started >= limit:
            raise StopIteration
        deadline = monotonic() + remaining
        data = wire(body)
        estimate = 64 + (len(data) + 1) // 2
        if receipts:
            quota = receipts[-1].get('quota', {})
            remaining_tokens = quota.get('x-ratelimit-remaining-tokens')
            if quota.get('x-ratelimit-remaining-requests') == '0' or (
                    remaining_tokens is not None and int(remaining_tokens) < estimate + body['max_completion_tokens']):
                raise OSError('Planner provider quota insufficient')
        slot = f'{started + 1:02}'
        save_json(directory / f'{slot}-reserved.json',
                  dict(request=body, requestSha256=digest(data), reservedInputEstimate=estimate,
                       reservedOutput=body['max_completion_tokens']))
        started += 1
        remaining = deadline - monotonic()
        if remaining <= 0:
            receipt = dict(outcome='DeadlineBeforeDispatch', reportedUsage=None, accountedInput=0, accountedOutput=0)
            save_json(directory / f'{slot}-response.json', receipt)
            receipts.append(receipt)
            raise TimeoutError('Planner request deadline')
        host, path = ENDPOINTS[provider]
        connection = http.client.HTTPSConnection(host, timeout=remaining)
        previous = signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, remaining)
        dispatched = monotonic()
        try:
            connection.request('POST', path, data,
                               {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'Connection': 'close'})
            reply = connection.getresponse()
            raw = reply.read(128 * 1024 + 1)
            receipt = decode(raw if len(raw) <= 128 * 1024 else b'', reply.status, body, key, estimate,
                             provider=provider, prepared=prepared)
            quota_headers = ('x-ratelimit-remaining-requests', 'x-ratelimit-remaining-tokens', 'retry-after')
            if provider == 'openai':
                quota_headers += ('x-ratelimit-remaining-project-tokens',)
            receipt['quota'] = {name: value for name in quota_headers
                                if (value := reply.getheader(name)) and re.fullmatch(r'[0-9]{1,10}', value)}
            request_id = reply.getheader('x-request-id')
            if request_id and re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', request_id) and key not in request_id:
                receipt['requestId'] = request_id
        except (OSError, http.client.HTTPException):
            receipt = dict(outcome='DeliveryUncertain', reportedUsage=None, accountedInput=estimate,
                           accountedOutput=body['max_completion_tokens'])
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
            connection.close()
        receipt['elapsedSeconds'] = monotonic() - dispatched
        save_json(directory / f'{slot}-response.json', receipt)
        receipts.append(receipt)
        if receipt['outcome'] != 'Received':
            raise OSError(receipt['outcome'])
        return receipt['content']

    begin = monotonic()
    result = plan(packet, choose, **options)
    if metrics is not None:
        metrics['elapsedSeconds'] = monotonic() - begin
    confirmed = sum('http' in receipt for receipt in receipts)
    uncertain = any(receipt['outcome'] == 'DeliveryUncertain' for receipt in receipts) or len(receipts) != started
    result.update(mode=mode, dispatchReservations=started, confirmedResponses=confirmed,
                  physicalDispatches=None if uncertain else confirmed,
                  reportedUsage=[receipt['reportedUsage'] for receipt in receipts])
    if prepared:
        result.update(providerOutcome=receipts[-1]['outcome'] if receipts else 'NotDispatched',
                      usageStatus=receipts[-1].get('usageStatus', 'Unknown') if receipts else 'Unknown',
                      accountedUsage=dict(input=sum(r['accountedInput'] for r in receipts),
                                          output=sum(r['accountedOutput'] for r in receipts)))
    if stabilized and len(receipts) == 1 and 'elapsedSeconds' in receipts[0]:
        result['providerElapsedSeconds'] = receipts[0]['elapsedSeconds']
    save_json(directory / 'planning.json', result)
    return result
