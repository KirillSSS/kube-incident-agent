"""Operator CLI. Use scripts/experiment from any directory."""
import argparse
import json
import os
import signal
import sys
import time

from .cluster import Cluster
from .lifecycle import Lifecycle, describe
from .scenarios import REGISTRY
from .store import DEFAULTS, STATE, Failure, clean, lock, read, settings

COMMANDS = {
    'list': 'List implemented scenarios and baseline profiles.',
    'check': 'Verify the current stateless baseline.',
    'status': 'Read durable state and report current target reachability.',
    'inject': 'Establish the fault and leave the incident active.',
    'inspect': 'Measure the current incident and replace the latest manual snapshot.',
    'reset': 'Restore the active run or verify an idle baseline.',
    'validate': 'Establish, measure and recover one incident.',
    'clean': 'Delete one finalized successful local validation record.'}
EXITS = 'Exit codes: 0 success, 2 input, 3 preflight, 4 conflict, 5 operation, 6 recovery, 130 interrupted.'


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure(2, 'Invalid arguments', 'See scripts/experiment --help')


def parse(argv):
    p = Parser(prog='experiment', description='Host-side incident experiment controller',
               epilog='Example: experiment validate S01 --json. ' + EXITS)
    subs = p.add_subparsers(dest='command', required=True)
    for name, doc in COMMANDS.items():
        sub = subs.add_parser(name, allow_abbrev=False, help=doc, description=doc, epilog=EXITS)
        sub.add_argument('--json', action='store_true', help='write one JSON result')
        sub.add_argument('--verbose', action='store_true', help='show command timings on stderr')
        if name in ('inject','validate'):
            sub.add_argument('scenario', choices=REGISTRY)
        if name == 'clean':
            sub.add_argument('--run', required=True)
            sub.add_argument('--yes', required=True, action='store_true')
        if name in ('check','reset','validate','inject','inspect','status'):
            for key, default in DEFAULTS.items():
                if key.endswith('_seconds'):
                    flag = '--' + key.removesuffix('_seconds').replace('_','-')
                    sub.add_argument(flag, dest=key, help=f'seconds (default {default})')
    return p.parse_args(argv)


def execute(argv, root, result):
    args = parse(argv)
    cmd = args.command
    if cmd == 'list':
        return {'scenarios': [{k: m.META[k] for k in ('id','title','profile')} for m in REGISTRY.values()]}
    with lock(root):
        c = Cluster(DEFAULTS, args.verbose)
        manager = Lifecycle(root, c)
        def update():
            a = manager.active
            result.update(state=a['phase'] if a else 'IDLE', runId=manager.run.name if manager.run else None)
            if manager.run:
                result['data'].update(artifacts=str(manager.run))
        try:
            overrides = {k: getattr(args,k) for k in DEFAULTS if getattr(args,k,None) is not None}
            mismatch = False
            saved = manager.active and cmd in ('reset','inspect','status')
            try:
                config = root / 'config.json'
                effective = settings(read(config) if config.exists() else {})
                for key, value in overrides.items():
                    try:
                        effective[key] = int(value)
                    except ValueError:
                        raise ValueError(f'{key} must be an integer') from None
                current = settings(effective)
                mismatch = bool(saved and manager.meta['config'] != current)
            except (ValueError, OSError) as exc:
                if not saved:
                    raise Failure(2, 'Configuration: ' + describe(exc), 'Correct config.json or options')
                mismatch = True
            c.config = manager.meta['config'] if saved else current
            c.phase('verify')
            if saved:
                result['data']['currentConfigDiffers'] = mismatch
            if cmd in ('inject','validate'):
                return manager.start(args.scenario, 'manual' if cmd=='inject' else 'validation')
            if cmd == 'status':
                try:
                    c.guard(manager.meta['identities'] if saved else None)
                    target = 'reachable'
                except Exception:
                    target = 'unavailable or identity mismatch'
                return dict(target=target, recoveryRequired=bool(manager.active),
                            lastVerified=bool(saved and manager.active['verified']))
            if cmd == 'clean':
                clean(root,args.run,manager.active)
                return {'removed': args.run}
            if cmd == 'inspect':
                if not saved:
                    raise Failure(4,'No outstanding run','Use scripts/experiment status')
                c.guard(manager.meta['identities'])
                shot = manager.observe(allow_missing_http=True)
                checks = manager.scenario.predicates(shot)
                manager.evidence('manual', shot, checks)
                return dict(faultPresent=all(v['passed'] for v in checks.values()), predicates=checks,
                            http=shot['http'])
            if cmd == 'reset' and saved:
                return manager.reset()
            try:
                c.guard()
                return manager.healthy()['baseline']
            except Exception as exc:
                raise Failure(3, 'Baseline: ' + describe(exc), 'Check the T01/T02 prerequisites')
        finally:
            update()


def main(argv=None, root=STATE / 'experiments'):
    argv = sys.argv[1:] if argv is None else argv
    os.umask(0o077)
    start = time.monotonic()
    result = dict(schemaVersion=1, command=argv[0] if argv and argv[0] in COMMANDS else None,
                  ok=False, exitCode=0, state='UNKNOWN', runId=None, data={}, error=None)
    try:
        data = execute(argv,root,result)
        result['data'].update(data)
        result['ok'] = True
    except (Exception, KeyboardInterrupt) as exc:
        code = exc.code if isinstance(exc, Failure) else 130 if isinstance(exc, KeyboardInterrupt) else 5
        if result['state'] in ('RESETTING','RECOVERY_REQUIRED','INJECTING','VERIFYING','PREFLIGHT'):
            code = 6
        if code == 6:
            result['state'] = 'RECOVERY_REQUIRED'
        if isinstance(exc,Failure) and str(exc)=='Controller is busy':
            result['state'] = 'BUSY'
            if result['command']=='status':
                result.update(ok=True)
                code = 0
        if code:
            action = exc.action if isinstance(exc,Failure) else 'Check status and the private run records'
            result['error'] = dict(code=code, message=describe(exc), nextAction=action)
        result['exitCode'] = code
    result['data']['elapsedSeconds'] = round(time.monotonic()-start, 3)
    if '--json' in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"{result['command']} {result['state']} {result['runId'] or ''}".rstrip())
        for key, value in (result['data'] | (result['error'] or {})).items():
            if key == 'scenarios':
                for scenario in value:
                    print(f"{scenario['id']}  {scenario['profile']:12}  {scenario['title']}")
            elif key == 'predicates':
                for name, check in value.items():
                    print(f"  {name:20} expected={check['expected']} observed={check['observed']}")
            else:
                print(key, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value)
    return result['exitCode']


def interrupt(*unused):
    raise KeyboardInterrupt()


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupt)
    sys.exit(main())
