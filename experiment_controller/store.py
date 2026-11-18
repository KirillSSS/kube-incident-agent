"""Private, crash-consistent controller records and installation-wide ownership."""
import fcntl
import json
import os
import pwd
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(pwd.getpwuid(os.getuid()).pw_dir) / '.local/state/kube-incident-agent'
LIMITS = {'command_timeout_seconds': (5, 120), 'verify_timeout_seconds': (15, 600),
          'reset_timeout_seconds': (30, 900), 'poll_interval_seconds': (1, 10),
          'log_tail_lines': (20, 1000)}
DEFAULTS = {'command_timeout_seconds': 30, 'verify_timeout_seconds': 120,
            'reset_timeout_seconds': 180, 'poll_interval_seconds': 2, 'log_tail_lines': 100}


class Failure(Exception):
    def __init__(self, code, message, action):
        super().__init__(message)
        self.code = code
        self.action = action


def now():
    return datetime.now(timezone.utc).isoformat()


def pairs(items):
    result = dict(items)
    if len(items) != len(result):
        raise ValueError('duplicate JSON key')
    return result


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=pairs)


def settings(values):
    if not isinstance(values, dict) or values.keys() - LIMITS.keys():
        raise ValueError('unknown setting or invalid object. Valid keys: ' + ', '.join(LIMITS))
    for key, value in values.items():
        lo, hi = LIMITS[key]
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError(f'{key} must be an integer in {lo}..{hi}')
    return DEFAULTS | values


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write((json.dumps(value, indent=2) + '\n').encode())
            out.flush()
            os.fsync(out.fileno())
            os.replace(temp, path)
            sync_dir(path.parent)
        finally:
            temp.unlink(missing_ok=True)


def journal(run, event, **fields):
    path = run / 'lifecycle.jsonl'
    # Keep crash fragments for forensic inspection and resume at a line boundary.
    with path.open('a+b') as stream:
        if stream.tell():
            stream.seek(-1, 2)
            if stream.read(1) != b'\n':
                stream.write(b'\n')
                stream.write((json.dumps(dict(time=now(), event='incomplete preceding journal line'))
                              + '\n').encode())
                stream.flush()
    with path.open('a') as out:
        out.write(json.dumps(dict(time=now(), monotonicSeconds=time.monotonic(), event=event, **fields)) + '\n')
        out.flush()
        os.fsync(out.fileno())


@contextmanager
def lock(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        raise ValueError('controller root must be a private owner directory')
    for name in ('controller.lock', 'active-run.json', 'runs', 'config.json'):
        if (root / name).is_symlink():
            raise Failure(6, 'Unsafe runtime path: ' + name, 'Inspect private state offline')
    with (root / 'controller.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure(4, 'Controller is busy', 'Retry status after the current command')
        yield


def run_dir(root, identifier):
    if not isinstance(identifier, str) or not re.fullmatch('[a-f0-9]{32}', identifier):
        raise ValueError('invalid run ID')
    path = root / 'runs' / identifier
    if path.resolve() != root.resolve() / 'runs' / identifier:
        raise ValueError('unsafe run directory')
    return path


def clean(root, identifier, active):
    path = run_dir(root, identifier)
    if active and active['runId'] == identifier:
        raise Failure(4, 'Run is active', 'Use experiment reset')
    if not path.is_dir() or any(p.is_symlink() for p in path.rglob('*')):
        raise ValueError('unknown or unsafe run directory')
    from .evidence import recorded_evidence
    from .scenarios import REGISTRY
    try:
        meta = read(path / 'metadata.json')
        result = read(path / 'result.json')
        ground_truth = read(path / 'ground-truth.json')
        with (path / 'lifecycle.jsonl').open() as journal_file:
            last = next(reversed(journal_file.readlines()))
        complete = (meta['runId'] == identifier and meta['mode'] == 'validation'
                    and result['runId'] == identifier and result['valid'] is True
                    and result['interrupted'] is False and result['reason'] is None
                    and result['verification'] == 'passed' and result['resetAttempted'] is True
                    and result.get('comparable', True) is True
                    and result['evidenceComplete'] is True and result['faultEstablished'] is True
                    and result['reset'] == 'verified' and ground_truth['id'] == meta['scenario']
                    and json.loads(last)['event'] == 'COMPLETED'
                    and all(recorded_evidence(path, REGISTRY[meta['scenario']]).values()))
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        complete = False
    if not complete:
        raise Failure(4, 'Only complete successful validation runs can be cleaned', 'Retain this run')
    shutil.rmtree(path)
    sync_dir(path.parent)
