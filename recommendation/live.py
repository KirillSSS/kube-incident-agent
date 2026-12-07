"""One bounded Groq Planner decision source with a durable reservation per POST."""
import http.client
import json
import os
import re
import signal
from time import monotonic

from .inputs import digest, parse_json
from .planner import plan, replay, wire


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


def credential(path):
    with path.open('rb') as stream:
        data = stream.read(1025)
    key = data.strip().decode('ascii')
    if len(data) > 1024 or not re.fullmatch(r'[!-~]{1,512}', key):
        raise ValueError('invalid Planner credential file')
    return key


def tokens(value):
    return value if type(value) is int and 0 <= value <= 2147483647 else None


def mapping(value):
    return value if isinstance(value, dict) else {}


def decode(raw, status, body, key, estimate):
    try:
        envelope = mapping(parse_json(raw))
    except (ValueError, RecursionError):
        envelope = {}
    usage = mapping(envelope.get('usage'))
    inp, out, total = [tokens(usage.get(field)) for field in ('prompt_tokens', 'completion_tokens', 'total_tokens')]
    cached = tokens(mapping(usage.get('prompt_tokens_details')).get('cached_tokens'))
    reasoning = tokens(mapping(usage.get('completion_tokens_details')).get('reasoning_tokens'))
    completion = body['max_completion_tokens']
    overrun = out is not None and out > completion
    inconsistent = (overrun or None not in (cached, inp) and cached > inp or
                    None not in (reasoning, out) and reasoning > out or
                    None not in (total, inp, out) and total != inp + out)
    billed_input = estimate if inp is None else inp
    billed_output = completion if out is None else out
    receipt = dict(http=status, reportedUsage=dict(input=inp, output=out, total=total, cached=cached, reasoning=reasoning),
                   accountedInput=max(estimate, billed_input) if inconsistent else billed_input,
                   accountedOutput=max(completion, billed_output) if inconsistent else billed_output)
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
    if (choice.get('finish_reason') != 'stop' or message.get('role') != 'assistant' or message.get('refusal')
            or message.get('tool_calls') or message.get('function_call')):
        finish = choice.get('finish_reason')
        return dict(receipt, outcome='IncompleteOrUnexpectedChoice',
                    finish=finish if finish in ('length', 'content_filter', 'tool_calls', 'stop') else None)
    if not isinstance(content, str) or key in content:
        return dict(receipt, outcome='InvalidProviderContent')
    return dict(receipt, outcome='Received', finish='stop', reportedModel=body['model'], content=content)


def run(packet, details, export, key_path, limit, *, metrics=None, receipt_root=None):
    # A missing diagnosis has zero provider activity, including credential loading.
    if packet['diagnosis'] is None:
        return plan(packet, None)
    if type(limit) is not int or limit not in (1, 2):
        raise ValueError('Planner requires a separate explicit dispatch allowance of one or two')
    directory = (receipt_root or export.parent) / 'planner'
    directory.mkdir(mode=0o700)
    sync_directory(directory.parent)
    save_json(directory / 'authorization.json', dict(maximumDispatches=limit, exportSha256=details['exportSha256'],
                                                      diagnosisRef=packet['diagnosisRef'], deadlineSeconds=45))
    receipts = []
    started = 0
    try:
        key = credential(key_path)
    except (OSError, ValueError):
        result = replay(packet, [])
        result.update(mode='Supervised Groq planning', reason='Planner credential could not be loaded.',
                      dispatchReservations=0, confirmedResponses=0)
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
        connection = http.client.HTTPSConnection('api.groq.com', timeout=remaining)
        previous = signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, remaining)
        dispatched = monotonic()
        try:
            connection.request('POST', '/openai/v1/chat/completions', data,
                               {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'Connection': 'close'})
            reply = connection.getresponse()
            raw = reply.read(128 * 1024 + 1)
            receipt = decode(raw if len(raw) <= 128 * 1024 else b'', reply.status, body, key, estimate)
            receipt['quota'] = {name: value for name in ('x-ratelimit-remaining-requests', 'x-ratelimit-remaining-tokens', 'retry-after')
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
    result = plan(packet, choose)
    if metrics is not None:
        metrics['elapsedSeconds'] = monotonic() - begin
    confirmed = sum('http' in receipt for receipt in receipts)
    uncertain = any(receipt['outcome'] == 'DeliveryUncertain' for receipt in receipts) or len(receipts) != started
    result.update(mode='Supervised Groq planning', dispatchReservations=started, confirmedResponses=confirmed,
                  physicalDispatches=None if uncertain else confirmed,
                  reportedUsage=[receipt['reportedUsage'] for receipt in receipts])
    save_json(directory / 'planning.json', result)
    return result
