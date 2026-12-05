"""Run a versioned frozen replay suite once live, or rehearse it with no network."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from foundation_trace import ALTERNATIVE, PRIMARY, integer
from verify_first_investigation import parse_json, require
from verify_g1_replay import CASES, MODE_OFFLINE, PILOT_INPUT, verify


ROOT = Path(__file__).resolve().parents[1]
DOCKER = ['docker', 'run', '--pull=never', '--rm', '--read-only']
READER_PATHS = ('agent/Reader', 'agent/Directory.Build.props', 'agent/Dockerfile')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def output(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def private(path, directory=False):
    info = path.stat()
    require(not path.is_symlink() and (path.is_dir() if directory else path.is_file())
            and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
            f'{path.name} must be a private, owner-controlled {"directory" if directory else "file"}')
    return path


def run(suite, manifest_sha256, mode):
    private(suite, directory=True)
    suite = suite.resolve()
    raw_manifest = private(suite / 'suite.json').read_bytes()
    require(digest(raw_manifest) == manifest_sha256, 'frozen suite manifest digest mismatch')
    manifest = parse_json(raw_manifest)
    require(integer(manifest.get('version'), 2, 2), 'unknown acceptance suite contract')
    limits = manifest['dispatchLimits']
    input_limit = manifest['inputLimit']
    require(isinstance(limits, dict) and set(limits) == set(CASES)
            and all(integer(limit, 1, 16) for limit in limits.values())
            and integer(input_limit, PILOT_INPUT, PILOT_INPUT)
            and integer(manifest.get('maxCompletion'), 3000, 3000), 'invalid frozen request or dispatch limits')
    live = mode == 'authorized-provider'
    if live:
        canonical_suite = (Path.home() / '.local/state/kube-incident-agent' /
                           f'g1-frozen-{manifest["candidateRevision"][:7]}-v{manifest["version"]}')
        require(suite == canonical_suite, 'live dispatch requires the canonical frozen suite directory')
    case_bytes = {}
    for case in CASES:
        raw = private(suite / f'{case}.json').read_bytes()
        require(digest(raw) == manifest['inputs'][case], f'frozen {case} input digest mismatch')
        case_bytes[case] = raw
    require(digest(private(suite / 'rubric.md').read_bytes()) == manifest['rubricSha256'], 'frozen rubric digest mismatch')
    revision = output('git', 'rev-parse', 'HEAD')
    require(revision == manifest['candidateRevision'], 'unexpected production source revision')
    subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', *READER_PATHS], cwd=ROOT, check=True)
    test_image, release_image = manifest['testImage'], manifest['releaseImage']
    for image in (test_image, release_image):
        require(re.fullmatch(r'sha256:[a-f0-9]{64}', image) is not None, 'expected a local image ID')
        reader_hash = output(*DOCKER, '--network', 'none', '--entrypoint', 'sha256sum', image, '/app/Reader.dll').split()[0]
        require(reader_hash == manifest['readerSha256'], 'Reader.dll identity mismatch')

    options = ['--network', 'none']
    if live:
        key = Path(os.environ['G1_GROQ_KEY_FILE']).resolve(strict=True)
        require(key.is_file() and not key.is_relative_to(suite) and ',' not in str(key), 'invalid authorized key mount')
        mount = ['--mount', f'type=bind,src={key},dst=/run/groq/key,readonly']
        subprocess.run([*DOCKER, '--network', 'none', *mount, '--entrypoint', 'test', test_image,
                        '-r', '/run/groq/key'], cwd=ROOT, check=True)
        options = ['--network', 'bridge', *mount]
        # A bind to this suite makes this a one-use live invocation. No automatic
        # restarts, replenishment, or redistribution after an unsuccessful trial.
        receipts = suite / 'authorized-provider'
        receipts.mkdir()
        directory = os.open(suite, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    else:
        receipts = Path(tempfile.mkdtemp(prefix=f'{mode}.', dir=suite))
    print(receipts, flush=True)
    (receipts / 'suite.json').write_bytes(raw_manifest)
    (receipts / 'source-status.txt').write_text(output('git', 'status', '--porcelain') + '\n')
    (receipts / 'host-code.sha256').write_text(''.join(f'{digest(path.read_bytes())}  {path.name}\n' for path in
        (Path(__file__), ROOT / 'tests/verify_g1_replay.py', ROOT / 'tests/foundation_trace.py',
         ROOT / 'tests/verify_first_investigation.py')))

    passed = True
    for model in (PRIMARY, ALTERNATIVE):
        for case in CASES:
            limit = limits[case]
            trial = receipts / f'{model.split("/")[-1]}-{case}'
            # The full case allowance belongs to this slot even if the driver
            # crashes before it can return a receipt.
            trial.mkdir()
            (trial / 'slot.json').write_text(json.dumps({'model': model, 'case': case, 'limit': limit}) + '\n')
            with (trial / 'receipt.json').open('wb') as stdout, (trial / 'stderr.log').open('wb') as stderr:
                status = subprocess.run([*DOCKER, *options, '--tmpfs', '/tmp:rw,noexec,nosuid,size=16m',
                                         '-i', test_image, '--provider-replay', model, mode, str(input_limit), str(limit)],
                                        input=case_bytes[case], stdout=stdout, stderr=stderr, cwd=ROOT).returncode
            (trial / 'exit.txt').write_text(f'{status}\n')
            receipt = parse_json((trial / 'receipt.json').read_bytes())
            summary = verify(receipt, case_bytes[case], model, mode, case, manifest['readerSha256'],
                             dispatch_limit=limit, input_limit=input_limit)
            (trial / 'verification.json').write_text(json.dumps(summary, indent=2) + '\n')
            print(trial.name, summary, flush=True)
            require(status == (0 if summary['outcome'] in ('Diagnosed', 'Inconclusive') else 1),
                    'driver exit differs from verified terminal outcome')
            if mode == 'offline-exhaust':
                require(summary['forwarded'] == limit and summary['blocked'] == 1 and summary['corrections'] == 0,
                        'rehearsal did not exhaust the physical limit through valid decisions')
            elif mode == 'offline-http-failure':
                require(summary['forwarded'] == 1 and summary['blocked'] == 0 and summary['corrections'] == 0
                        and summary['reason'] == 'ProviderHttp429', 'failed dispatch did not consume exactly one slot')
            else:
                passed &= summary['casePassed']
                if mode == 'offline-corrections':
                    expected = 2 if case == 'diagnosis' else 1
                    require(summary['corrections'] == expected and summary['blocked'] == 0
                            and summary['forwarded'] == (5 if case == 'diagnosis' else 2),
                            'rehearsal did not exercise the intended production corrections')
                if live and summary['outcome'] == 'ProviderFailed' and not summary['blocked']:
                    raise ValueError('Provider failure. Preserve this suite and stop dispatching.')
    return 0 if passed else 1


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--mode', choices=(*MODE_OFFLINE, 'authorized-provider'), default='offline')
    args = parser.parse_args()
    raise SystemExit(run(args.suite, args.manifest_sha256, args.mode))
