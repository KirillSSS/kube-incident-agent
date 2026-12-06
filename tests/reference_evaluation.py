"""Private freeze and blinding for the existing reference screen."""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import stat
from uuid import uuid4

from verify_first_investigation import parse_json, require

RUBRIC_SHA256 = '50d7f692cd7111946fe4264c1a2b1a18665e00fa6fc8ab76a4267fe2b70114f4'


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def write_new(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def existing_rubric():
    docs = Path(__file__).resolve().parents[1] / 'docs/T05_2_VERIFICATION.md'
    source = docs.read_bytes()
    start = source.index(b'| Case | Frozen observations | Independent scoring anchor |')
    end = source.index(b'\n\nEach slot allows one non-streaming', start)
    rubric = source[start:end] + b'\n'
    require(fingerprint(rubric) == RUBRIC_SHA256, 'the existing scoring rubric changed')
    return rubric, source


def freeze(directory, matrix, count, *, requests=None, rubric_digest=None):
    rubric, source = existing_rubric()
    if requests is not None:
        start = source.index(b'<!-- screen-v2-rubric:start -->\n') + len(b'<!-- screen-v2-rubric:start -->\n')
        end = source.index(b'<!-- screen-v2-rubric:end -->', start)
        rubric += b'\n' + source[start:end]
        require(fingerprint(rubric) == rubric_digest, 'v2 scoring rubric changed')
    directory.mkdir(mode=0o700)
    slots, cases = [], 4 if requests is None else 8
    rng = random.SystemRandom()
    for case in range(cases):
        block = [dict(slot=i+1, case=case+1, blindId=str(uuid4()))
                 for i in range(case * (count//cases), (case+1) * (count//cases))]
        rng.shuffle(block)
        slots.extend(block)
    mapping = json.dumps(slots, indent=2).encode()
    manifest = manifest_data(matrix, count, mapping, requests, rubric_digest)
    write_new(directory / 'rubric.md', rubric)
    write_new(directory / 'slot-map.json', mapping)
    if requests is not None:
        write_new(directory / 'requests.json', request_bytes(requests))
    payload = json.dumps(manifest, indent=2).encode()
    write_new(directory / 'manifest.json', payload)
    parent = os.open(directory.parent, os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    return fingerprint(payload)


def request_bytes(requests):
    return json.dumps(requests, ensure_ascii=False, separators=(',', ':')).encode()


def manifest_data(matrix, count, mapping, requests, rubric_digest):
    manifest = dict(version=1, matrixSha256=matrix, rubricSha256=RUBRIC_SHA256,
                    mappingSha256=fingerprint(mapping), slots=count)
    if requests is not None:
        manifest.update(version=2, rubricSha256=rubric_digest, requestsSha256=fingerprint(request_bytes(requests)),
                        minimumStartIntervalSeconds=65, socketTimeoutSeconds=180, slotWatchdogSeconds=240)
    return manifest


def private_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
                'expected private owner-only evaluation file')
        return stream.read()


def load(directory, matrix, count, *, requests=None, rubric_digest=None):
    require(not directory.is_symlink() and directory.stat().st_uid == os.getuid()
            and directory.stat().st_mode & 0o077 == 0, 'expected a private evaluation directory')
    manifest = private_read(directory / 'manifest.json')
    mapping = private_read(directory / 'slot-map.json')
    expected = manifest_data(matrix, count, mapping, requests, rubric_digest)
    require(parse_json(manifest) == expected
            and fingerprint(private_read(directory / 'rubric.md')) == expected['rubricSha256'],
            'evaluation freeze mismatch')
    if requests is not None:
        require(private_read(directory / 'requests.json') == request_bytes(requests), 'frozen request bodies changed')
    slots = parse_json(mapping)
    cases = 4 if requests is None else 8
    require(sorted(entry['slot'] for entry in slots) == list(range(1, count+1))
            and len({entry['blindId'] for entry in slots}) == count
            and all(entry['case'] == (entry['slot'] - 1) // (count//cases) + 1 for entry in slots),
            'invalid blind mapping')
    return fingerprint(manifest), slots


def export(directory, mapping, slots, outcomes):
    # The scorer receives only this file and rubric.md. Keep the mapping and
    # receipts under custodian control until scores are sealed.
    packets = []
    for entry in mapping:
        index = entry['slot'] - 1
        decision = outcomes[index]
        packets.append(dict(case=entry['case'], blindId=entry['blindId'], evidence=slots[index][1],
                            outcome=decision['outcome'],
                            response=mask_identity(decision.get('content')) if decision['outcome'] == 'ValidDecision' else None))
    path = directory / 'blind-packets.json'
    write_new(path, json.dumps(packets, indent=2).encode())
    return fingerprint(path.read_bytes())


def mask_identity(content):
    if content is None:
        return None
    pattern = (r'(?i)\b(?:(?:openai/)?gpt[\s_-]*oss(?:[\s_-]*120b)?|'
               r'(?:qwen/)?qwen(?:[\s_-]*3(?:\.8)?(?:[\s_-]*27b)?)?|'
               r'gpt[\s_-]*6(?:\.2)?[\s_-]*(?:sol|astra)|openai|groq|chatgpt)\b')

    def mask(value):
        if isinstance(value, str):
            return re.sub(pattern, '[model identity masked]', value)
        if isinstance(value, list):
            return [mask(item) for item in value]
        if isinstance(value, dict):
            return {key: mask(item) for key, item in value.items()}
        return value

    try:
        original = parse_json(content)
    except ValueError:
        return re.sub(pattern, '[model identity masked]', content)
    blinded = mask(original)
    return content if blinded == original else json.dumps(blinded)


def paired(mapping, slots, outcomes):
    rows = []
    for entry in sorted(mapping, key=lambda row: row['slot']):
        index = entry['slot'] - 1
        body = slots[index][0]
        result = outcomes[index]
        used = result.get('usage', {}).get('output')
        rows.append(dict(entry, model=body['model'], effort=body['reasoning_effort'],
                         completionCap=body['max_completion_tokens'],
                         completionUtilization=used/body['max_completion_tokens'] if used is not None else None,
                         **{k: v for k, v in result.items() if k != 'content' and k != 'model'},
                         reportedModel=result.get('model')))
    return rows
