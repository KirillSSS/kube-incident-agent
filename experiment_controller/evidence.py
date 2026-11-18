"""Recheck persisted observations before declaring a trial valid or eligible for deletion."""
from datetime import datetime
import json
import re

from .store import now, read


def healthy_predicates(shot):
    workloads = shot['workloads']
    healthy = (set(workloads) == {'api', 'backend'} and shot['http']['fixture'] is True
               and shot['http']['status'] == 200 and shot['http']['ready'] == 200)
    for w in workloads.values():
        healthy = healthy and (w['generation'] == w['observed']
                               and w['actual'] == w['desired'] == w['ready'] == 1
                               and len(w['pods']) == 1 and w['pods'][0]['ready'] is True
                               and w['readyEndpoints'] == [w['pods'][0]['uid']])
    return {'healthy': dict(expected=True, observed=healthy, passed=healthy)}


def runtime_images(shot):
    images = {name: w['pods'][0]['images'] for name, w in shot['workloads'].items()}
    if any(not ids or not all(isinstance(i, str) and i for i in ids) for ids in images.values()):
        raise ValueError('Missing runtime image identities')
    return images


TIMESTAMP = re.compile(
    r'([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})'
    r'(?:\.([0-9]{1,9}))?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])'
)


def timestamp(value):
    """Order aware timestamps exactly, including .NET ticks and Kubernetes nanoseconds."""
    match = TIMESTAMP.fullmatch(value)
    if match is None:
        raise ValueError('Expected an ISO timestamp with a timezone')
    seconds, fraction, zone = match.groups()
    whole = datetime.fromisoformat(seconds + ('+00:00' if zone == 'Z' else zone))
    return whole, int((fraction or '').ljust(9, '0'))


def phase_times(run):
    times = {}
    with (run / 'lifecycle.jsonl').open() as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue  # An incomplete journal line cannot supply a required boundary.
            times[event['event']] = timestamp(event['time'])
    return times


def fault_samples_pass(shot, scenario, run_id, begin, end):
    first, last = shot['samples']
    expected = scenario.predicates(shot)
    if scenario.META['id'] != 'S01':
        for sample in (first, last):
            observed = sample['observation']
            if (observed['time'] != sample['time'] or observed['http']['requestId'] != sample['requestId']
                    or scenario.predicates(observed) != sample['predicates']):
                return False
        if any(shot.get(key) != value for key, value in last['observation'].items()):
            return False
    return (begin <= timestamp(first['time']) < timestamp(last['time']) <= end
            and last['time'] == shot['time']
            and all(s['runId'] == run_id and isinstance(s['requestId'], str) and s['requestId']
                    and s['predicates'] == expected for s in (first, last))
            and all(p['passed'] is True for p in expected.values()) and bool(expected)
            and first['requestId'] != last['requestId'] == shot['http']['requestId'])


def recorded_evidence(run, scenario, *, before_active=False):
    checks = {'baseline': healthy_predicates, **scenario.REQUIRED_EVIDENCE}
    if not before_active:
        checks['recovery'] = healthy_predicates
    verified = dict.fromkeys(checks, False)
    try:
        meta = read(run / 'metadata.json')
        index = read(run / 'verification.json')
        if meta['runId'] != run.name or index['runId'] != run.name:
            return verified
        times = phase_times(run)
        start = timestamp(meta['start'])
        finish = timestamp(now())
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        return verified
    for phase, evaluate in checks.items():
        try:
            # All mandatory incident checks use the same enriched fault observation.
            source = phase if phase in ('baseline', 'recovery') else 'fault'
            ref = f'evidence/{source}.json'
            shot = read(run / ref)
            entry = index['phases'][phase]
            predicates = evaluate(shot)
            passed = (entry['runId'] == shot['runId'] == run.name and entry['evidence'] == ref
                      and entry['time'] == shot['time'] and entry['predicates'] == predicates
                      and bool(predicates) and all(p['passed'] is True for p in predicates.values()))
            observed = timestamp(shot['time'])
            if source == 'baseline':
                passed = passed and start <= observed <= times['PREFLIGHT'] <= times['INJECTING']
            elif source == 'fault':
                cutoff = finish if before_active else times['ACTIVE']
                passed = (passed and start <= times['INJECTING'] <= times['VERIFYING'] <= cutoff
                          and fault_samples_pass(shot, scenario, run.name, times['VERIFYING'], cutoff))
                if 'collectedAt' in shot:
                    passed = passed and observed <= timestamp(shot['collectedAt']) <= cutoff
                if not before_active:
                    passed = passed and cutoff <= times['RESETTING'] <= finish
            else:
                passed = passed and start <= times['RESETTING'] <= observed <= finish
            verified[phase] = passed
        except (AttributeError, OSError, ValueError, TypeError, KeyError, IndexError):
            continue
    return verified
