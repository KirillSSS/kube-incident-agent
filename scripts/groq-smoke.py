"""Run one approved synthetic inference and persist a private diagnostic receipt."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess


MODELS = ('openai/gpt-oss-120b', 'qwen/qwen3.8-27b')


def attempt(image, model, keyfile):
    try:
        info = keyfile.stat()
    except OSError:
        return dict(stage='credential', failure='CredentialFileUnavailable', exitStatus=1, valid=False)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        return dict(stage='credential', failure='CredentialFileOwnershipOrMode', exitStatus=1, valid=False)

    command = ['docker', 'run', '--rm', '--read-only', '--cap-drop', 'ALL',
               '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
               '--mount', f'type=bind,src={keyfile},dst=/run/groq/key,readonly',
               image, 'provider-smoke', model]
    try:
        run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=70)
    except OSError:
        return dict(stage='containerLaunch', failure='DockerUnavailable', exitStatus=127, valid=False)
    except subprocess.TimeoutExpired:
        return dict(stage='containerExecution', failure='DockerDeadline', exitStatus=124, valid=False)
    except KeyboardInterrupt:
        return dict(stage='containerExecution', failure='Interrupted', exitStatus=130, valid=False)
    try:
        receipt = json.loads(run.stdout)
        if (isinstance(receipt, dict) and receipt.get('model') == model
                and receipt.get('exitStatus') == run.returncode
                and receipt.get('valid') is (run.returncode == 0) and receipt.get('stage')):
            return receipt
    except (ValueError, UnicodeError):
        pass
    return dict(stage='containerLaunch' if run.returncode in (125, 126, 127) else 'containerExecution',
                failure='NoValidApplicationReceipt', processExitStatus=run.returncode,
                exitStatus=run.returncode or 1, valid=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image')
    parser.add_argument('model', choices=MODELS)
    parser.add_argument('keyfile', type=Path)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    # Reserve the receipt before starting Docker. Exclusive creation also guards repeats.
    with os.fdopen(os.open(args.receipt, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
        result = dict(attempt(args.image, args.model, args.keyfile.absolute()), model=args.model, image=args.image)
        json.dump(result, stream)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    print(json.dumps(result))
    return result['exitStatus']


if __name__ == '__main__':
    raise SystemExit(main())
