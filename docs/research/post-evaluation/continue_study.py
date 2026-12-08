"""One authorized continuation using the sealed Day 1.19 runner contracts."""
import fcntl
import hmac
import http.client
import json
import os
import subprocess
from collections import Counter

import run
from recommendation.live import ENDPOINTS, credential, save, save_json, wire
from recommendation.inputs import digest

ROOT = run.ROOT
RECORD = ROOT / 'continuation-v1'
ORIGINAL_REVIEW = 'assessment-nd4zzupy'
LIMIT = 6500000
BLOCKS = ('Diagnostic Core', 'Diagnostic Extension', 'Planner Extension', 'Demonstration')


def authenticated_model(provider, key):
    """Use a fixed metadata route and retain only the model and status."""
    model = run.planner.MODELS[provider]
    host, completion = ENDPOINTS[provider]
    connection = http.client.HTTPSConnection(host, timeout=15)
    try:
        connection.request('GET', completion.removesuffix('chat/completions') + 'models/' + model,
                           headers={'Authorization': f'Bearer {key}'})
        response = connection.getresponse()
        payload = response.read(65536)
        return dict(model=model, http=response.status,
                    verified=response.status == 200 and json.loads(payload).get('id') == model)
    except (OSError, ValueError, http.client.HTTPException):
        return dict(model=model, verified=False)
    finally:
        connection.close()


def checkpoint(rows):
    run.verify(ROOT, 'freeze.sha256')
    run.verify(ROOT/ORIGINAL_REVIEW)
    run.verify(ROOT/'defense-replay.uBSgTd')
    published = run.HERE/'run.py'
    runner = run.get(ROOT/'runner-amendment.json')
    run.require(digest(published.read_bytes()) == runner['revised'] and
                published.read_bytes() == (ROOT/'runner-amended.py').read_bytes(), 'Original runner drift')
    subprocess.run(['sha256sum','-c','--strict','--quiet',str(ROOT/'source.sha256')], check=True)
    original, pending = {}, []
    for row in rows:
        slot = ROOT/row['slot']
        if slot.exists():
            run.verify(slot)
            status = run.get(slot/'status.json')
            original[row['slot']] = dict(status=status, manifestSha256=digest((slot/'artifacts.sha256').read_bytes()))
        elif row['eligible'] != 'no':
            pending.append(row)
    observed = Counter(r['block'] for r in pending)
    run.require(observed == dict(zip(BLOCKS,(2,8,14,1))), 'Pending scope differs from owner authorization')
    prior = sum(item['status']['microUsd'] for item in original.values())
    run.require(len(original)==22 and prior==1570915 and
                original['D1-S03-C1']['status']['termination']=='ProviderTimeout' and
                original['D1-S03-C1']['status']['stopProvider'], 'Original interruption differs from checkpoint')
    return original, pending, prior


def preflight():
    reports = {}
    with (run.STATE/'day15-lab-owner.lock').open('a') as lab:
        fcntl.flock(lab, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run.require(run.cmd(*run.K, 'config', 'current-context').decode().strip()==run.CONTEXT, 'Wrong context')
        reports['status'] = run.status()
        reports['baseline'] = json.loads(run.cmd('scripts/experiment','check','--json'))
        run.require(reports['baseline']['ok'], 'Unhealthy baseline')
        run.require(run.cmd('docker','image','inspect','--format','{{.Id}}',run.TAG).decode().strip()==run.IMAGE,
                    'Host candidate image drift')
        reports['isolation'] = run.cmd('python3','-B','tests/verify_reader_isolation.py','--investigator',
            '--provider','openai','--openai-profile','development-sol-medium-20k',
            '--image-ref',run.TAG,'--expected-image-id',run.IMAGE).decode().strip()
        run.require(run.cmd(*run.K,'exec','deployment/incident-agent','--','sha256sum','/app/Reader.dll').decode().split()[0]
                    ==run.READER, 'Running candidate assembly drift')
        reports['projection'] = json.loads(run.cmd(*run.K,'exec','deployment/incident-agent','--',
                                            'dotnet','Reader.dll','provider-credential-check'))
        run.require(reports['projection']==dict(credentialLoaded=True,physicalDispatches=0), 'Projection unavailable')
        reports['providers'] = {}
        for provider, path in run.KEYS.items():
            try:
                key = credential(path, provider)
                if provider=='openai':
                    projected = run.cmd(*run.K,'exec','deployment/incident-agent','--','cat','/run/openai/key').strip()
                    run.require(hmac.compare_digest(projected,key.encode()), 'OpenAI projection differs from validated credential')
                reports['providers'][provider] = authenticated_model(provider,key)
            except (OSError, ValueError):
                reports['providers'][provider] = dict(verified=False)
    return reports


def dispatch(pending, original, preflight_report):
    holds = {provider for provider, receipt in preflight_report['providers'].items() if not receipt['verified']}
    liabilities = sum(v['status']['microUsd'] for v in original.values())
    diag_halt = False
    dispositions = RECORD/'dispositions'
    dispositions.mkdir()
    for block in BLOCKS:
        budget_halt = False
        diagnostic = block.startswith('Diagnostic')
        block_rows = [r for r in pending if r['block']==block]
        for row in block_rows:
            name, provider = row['slot'], row['provider']
            slot = ROOT/name
            remaining = [r for r in block_rows if r['pair']==row['pair'] and not (ROOT/r['slot']).exists()]
            reserve = sum(run.maximum(r) for r in remaining)
            if provider in holds:
                outcome = 'BlockedProviderHold'
            elif any(r['provider'] in holds for r in remaining):
                outcome = 'BlockedMatchedProviderHold'
            elif diagnostic and diag_halt:
                outcome = 'BlockedDiagnosticIntegrity'
            elif budget_halt or liabilities+reserve>LIMIT:
                budget_halt = True
                outcome = 'BlockedBudget'
            else:
                run.require(not slot.exists(),'Existing assignment cannot be retried')
                slot.mkdir()
                cap = run.maximum(row)
                save_json(slot/'reservation.json',dict(cohort='continuation',microUsd=cap,
                           matchedRemaining=reserve,priorMicroUsd=liabilities))
                print(name,'started',flush=True)
                try:
                    result = run.diagnostic(row,slot) if diagnostic else run.plan(row,slot)
                    if diagnostic and result.get('termination') in {
                            'ProviderQuotaInsufficient','ProviderTimeout','ProviderTransportOrEnvelope'}:
                        result['stopProvider'] = True
                    save_json(slot/'status.json',result)
                    run.seal(slot)
                    liabilities += result['microUsd']
                    if result.get('stopProvider'):
                        holds.add(provider)
                    outcome = result['outcome']
                    if result['microUsd']>cap:
                        holds.add(provider)
                        budget_halt = True
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                    liabilities += cap
                    holds.add(provider)
                    diag_halt |= diagnostic
                    outcome = 'Unresolved'
                    save_json(dispositions/f'{name}-failure.json',dict(errorType=type(error).__name__))
            save_json(dispositions/f'{name}.json',dict(outcome=outcome,accountedMicroUsd=liabilities))
            print(name,outcome,f'cumulative microUSD {liabilities}',flush=True)
    save_json(RECORD/'final-status.json',run.status())


def main():
    os.umask(0o077)
    with (ROOT/'execution.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        original,pending,prior = checkpoint(run.rows())
        reports = preflight()
        pins = run.get(ROOT/'planner-pins.json')
        for row in pending:
            if row['block']=='Planner Extension':
                body = run.historical_input(row)[-1]
                run.require(digest(wire(body))==pins[row['slot']], 'Continuation request differs from the original pin')
        RECORD.mkdir()
        save(RECORD/'CONTINUATION.md',(run.HERE/'CONTINUATION.md').read_bytes())
        save(RECORD/'continue_study.py',(run.HERE/'continue_study.py').read_bytes())
        save_json(RECORD/'preflight.json',reports)
        save_json(RECORD/'checkpoint.json',dict(original=original,pending=pending,
            priorMicroUsd=prior,budgetMicroUsd=LIMIT,maxAdditionalPosts=65,
            originalAssessmentManifest=digest((ROOT/ORIGINAL_REVIEW/'artifacts.sha256').read_bytes())))
        run.seal(RECORD,'continuation-freeze.sha256')
        print('Continuation frozen', {p:r['verified'] for p,r in reports['providers'].items()}, flush=True)
        dispatch(pending,original,reports)
        run.seal(RECORD)


if __name__ == '__main__':
    main()
