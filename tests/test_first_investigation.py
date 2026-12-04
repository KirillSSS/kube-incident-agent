import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from verify_first_investigation import controller, initial_projection_offset, trace
from verify_reader_isolation import verify_process, verify_spec


class Acceptance(unittest.TestCase):
    def setUp(self):
        sid, iid, eid, call = [str(uuid4()) for _ in range(4)]
        self.incident = dict(incidentId=iid, namespace='incident-lab', schemaVersion=1, symptom='Item lookup request failed')
        source = {'tool':'list_workloads'}
        view = dict(source=source, rows=[{'desired':0}], viewId=eid+'/0', evidenceId=eid, totalStoredRows=1,
                    started='2026-11-30T00:01:00Z', ended='2026-11-30T00:01:01Z', status='Success',
                    limitation=None, resourceVersion='42', cursor=None, nextOffset=None, targetIdentity=None)
        def request(n, views):
            ctx = dict(iteration=n, incident=self.incident, views=views)
            body = dict(reasoning_effort='medium',max_completion_tokens=2000,model='openai/gpt-oss-120b', messages=[dict(content=json.dumps(ctx))])
            return dict(type='request', estimate=1000,iteration=n, attempt=n, body=json.dumps(body))
        def response(n):
            return dict(type='response', iteration=n, attempt=n,accountedInput=n*125,accountedOutput=n*40,status=200,finish='stop',
                        usage=dict(input=125,output=40,total=165,inconsistent=False))
        diagnosis = dict(factualClaims=[dict(statement='Zero replicas',evidenceViews=[eid+'/0'])], limitations=[],
                         rootCauseEntity=dict(kind='Deployment',namespace='incident-lab',name='backend'),
                         observedSymptom='Item lookup failed',faultCategory='WorkloadAvailability',
                         causalMechanism='Scaled down',alternativeHypotheses=[])
        self.result = dict(**diagnosis,sessionId=sid,incidentId=iid,traceComplete=True,outcome='Diagnosed',
                           admittedTools=1,startedTools=1,recordedTools=1)
        self.attempts = 2
        self.rows = [
            dict(type='start',sessionId=sid,incident=self.incident,model='openai/gpt-oss-120b',inputLimit=4500,started=view['started']),
            request(1,[]), response(1),
            dict(type='proposedTools', iteration=1,decision=dict(intent='Investigate',toolRequests=[dict(request=source)])),
            dict(type='toolStart',sessionId=sid,callId=call,tool=source),
            dict(**view,operations=dict(kubernetesRequests=1,httpProbes=0),sessionId=sid,callId=call,execution=dict(callId=call,tool=source)),
            request(2,[view]), response(2),
            dict(type='terminalDecision',iteration=2,decision=dict(intent='Finalize',toolRequests=[], limitations=[],diagnosis=diagnosis))]

    def check_rows(self, rows):
        prefix = b''.join(json.dumps(r, separators=(',', ':')).encode() + b'\n' for r in rows)
        result = dict(self.result,traceSha256=hashlib.sha256(prefix).hexdigest())
        terminal = dict(type='terminal', result=result, attempts=self.attempts,
                        toolsUsed=result['admittedTools'], executedTools=result['startedTools'],
                        recordedTools=result['recordedTools'],
                        ended='2026-11-30T00:02:00Z')
        trace(prefix + json.dumps(terminal).encode() + b'\n', self.incident,result)

    def test_trace(self):
        self.check_rows(self.rows)
        for i in range(len(self.rows)):
            with self.subTest(removed=i), self.assertRaises((ValueError,KeyError)):
                self.check_rows(self.rows[:i]+self.rows[i+1:])
        with self.assertRaises(ValueError):
            self.check_rows([])
        self.rows[5]['rows'] = []
        with self.assertRaises(ValueError):
            self.check_rows(self.rows)

    def test_correction_budget(self):
        for count in (1, 2):
            rows = copy.deepcopy(self.rows)
            request, response = rows[1:3]
            prefix = []
            for n in range(1, count + 1):
                prefix.extend([dict(request, attempt=n), dict(response, attempt=n,
                    accountedInput=125*n, accountedOutput=40*n),
                    dict(type='rejected', iteration=1, attempt=n, reason='UnknownIntent')])
            for event in rows:
                if 'attempt' in event:
                    event['attempt'] += count
                if event.get('type') == 'response':
                    event['accountedInput'] += count*125
                    event['accountedOutput'] += count*40
            rows[1:1] = prefix
            self.attempts = 2 + count
            if count == 1:
                self.check_rows(rows)
            else:
                with self.assertRaisesRegex(ValueError, 'correction budget'):
                    self.check_rows(rows)

    def test_paid_context_budget(self):
        for limit in (4500, 6000, 12000):
            with self.subTest(limit=limit):
                rows = copy.deepcopy(self.rows)
                rows[0]['inputLimit'] = limit
                rows[6]['estimate'] = limit
                self.check_rows(rows)
                rows[6]['estimate'] += 1
                with self.assertRaisesRegex(ValueError, 'request over budget'):
                    self.check_rows(rows)

        self.rows[0]['inputLimit'] = 12001
        with self.assertRaisesRegex(ValueError, 'unexpected manual investigation profile'):
            self.check_rows(self.rows)

    def test_provider_generation_correction(self):
        rows = copy.deepcopy(self.rows)
        rule = 'The response is missing the required top-level decision field.'
        rejection = 'ProviderGenerationRejected'
        response = dict(type='response', iteration=2, attempt=2, status=400, finish='http_error',
                        errorType='invalid_request_error', errorCode='json_validate_failed', errorMessage=rule,
                        rejection=rejection, accountedInput=1125, accountedOutput=2040,
                        usage=dict(input=None, output=None, total=None, cached=None, reasoning=None, inconsistent=False))
        correction = dict(rows[6], attempt=3)
        corrected_body = json.loads(correction['body'])
        corrected_body['response_format'] = dict(type='json_schema', json_schema=dict(strict=True, schema=dict(type='object')))
        corrected_body['messages'].insert(0, dict(role='system', content='Keep the decision contract.'))
        rows[6]['body'] = json.dumps(corrected_body)
        context = json.loads(corrected_body['messages'][-1]['content'])
        corrected_body['messages'][-1]['content'] = json.dumps(dict(context, feedback=rule))
        correction['body'] = json.dumps(corrected_body)
        rows[7:7] = [response, dict(type='rejected', iteration=2, attempt=2, reason=rejection, rule=rule), correction]
        rows[10].update(attempt=3, accountedInput=1250, accountedOutput=2080)
        self.attempts = 3
        self.check_rows(rows)

        for index, change in (
            (7, dict(errorCode='unsupported_parameter')),
            (7, dict(accountedOutput=40)),
            (8, dict(reason='UnknownIntent')),
            (9, dict(body=rows[6]['body'])),
        ):
            with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                altered = copy.deepcopy(rows)
                altered[index].update(change)
                self.check_rows(altered)

        for field in ('schema', 'system', 'reasoning_format', 'context'):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'correction request changed'):
                altered = copy.deepcopy(rows)
                body = json.loads(altered[9]['body'])
                if field == 'schema':
                    body['response_format']['json_schema']['schema']['additionalProperties'] = True
                elif field == 'system':
                    body['messages'][0]['content'] = 'Use a different format.'
                elif field == 'reasoning_format':
                    body['reasoning_format'] = 'hidden'
                else:
                    changed = dict(context, feedback=rule, remainingOperations=60)
                    body['messages'][-1]['content'] = json.dumps(changed)
                altered[9]['body'] = json.dumps(body)
                self.check_rows(altered)

        measured = copy.deepcopy(rows)
        measured[7]['usage'].update(input=1400, output=2000, total=3400, cached=100, reasoning=900)
        measured[7]['accountedInput'] = 1525
        measured[10]['accountedInput'] = 1650
        self.check_rows(measured)
        measured[7]['usage'].update(output=2001, total=3401, inconsistent=True)
        with self.assertRaisesRegex(ValueError, 'invalid provider error usage'):
            self.check_rows(measured)

        measured[7]['usage'].update(input=100, output=20, total=120, reasoning=21, inconsistent=True)
        measured[7]['usage']['cached'] = 0
        measured[7].update(accountedInput=1125, accountedOutput=2040)
        measured[10].update(accountedInput=1250, accountedOutput=2080)
        self.check_rows(measured)
        measured[7]['usage']['inconsistent'] = False
        with self.assertRaisesRegex(ValueError, 'usage consistency mismatch'):
            self.check_rows(measured)

    def test_controller(self):
        run = str(uuid4())
        saved = dict(runId=run, reset='verified',verification='passed',valid=True,comparable=True,
                     faultEstablished=True,evidenceComplete=True,resetAttempted=True,interrupted=False,timeout=False,reason=None)
        def verify(data):
            controller(run,dict(ok=True,state='ACTIVE',runId=run,data={'verified':True}),
                       dict(ok=True,state='IDLE',runId=run,data=data),data,dict(runId=run,scenario='S01',mode='manual'))
        verify(saved)
        for key in ('valid','comparable','faultEstablished','evidenceComplete','resetAttempted','interrupted','timeout'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(dict(saved,**{key:not saved[key]}))

    def test_exact_projection(self):
        observation = self.rows[5]
        identity = {'name': 'backend'}
        source = {'tool': 'get_deployment', 'name': 'backend', 'section': 'containers'}
        self.rows[3]['decision']['toolRequests'][0]['request'] = source
        self.rows[4]['tool'] = observation['source'] = observation['execution']['tool'] = source
        # The second row fits. Adding the third would exceed the 4,000-character budget.
        observation['rows'] = [{'kind': 'Deployment', 'identity': identity},
                               {'row': 1, 'path': '/environment/0/value', 'value': 'a' * 3900},
                               {'row': 1, 'path': '/environment/1/value', 'value': 'b' * 70}]
        observation['initialOffset'] = 1
        body = json.loads(self.rows[6]['body'])
        context = json.loads(body['messages'][0]['content'])
        view, = context['views']
        view.update(source=source, viewId=observation['evidenceId'] + '/1', rows=observation['rows'][1:2],
                    targetIdentity=identity, nextOffset=2, totalStoredRows=3)
        candidate = self.rows[-1]['decision']['diagnosis']
        candidate['factualClaims'][0]['evidenceViews'] = [view['viewId']]
        def verify(views):
            context['views'] = views
            body['messages'][0]['content'] = json.dumps(context)
            self.rows[6]['body'] = json.dumps(body)
            self.check_rows(self.rows)
        verify([view])
        for changes in (dict(rows=[]), dict(rows=observation['rows'][1:]), dict(nextOffset=None),
                        dict(nextOffset=1), dict(targetIdentity={'name':'api'}),
                        dict(viewId=observation['evidenceId']+'/2', rows=observation['rows'][2:])):
            with self.subTest(changed=tuple(changes)), self.assertRaises(ValueError):
                verify([dict(view, **changes)])
        with self.assertRaises(ValueError):
            verify([])
        # Alter the stored offset, the visible view and its citation together.
        for bad_offset, rows, next_offset in ((0, observation['rows'][:1], 1),
                                              (2, observation['rows'][2:], None), (3, [], None)):
            observation['initialOffset'] = bad_offset
            bad_view = dict(view, viewId=f"{observation['evidenceId']}/{bad_offset}", rows=rows,
                            nextOffset=next_offset)
            candidate['factualClaims'][0]['evidenceViews'] = [bad_view['viewId']]
            with self.subTest(offset=bad_offset), self.assertRaisesRegex(ValueError, 'invalid initial projection offset'):
                verify([bad_view])

    def test_initial_section_boundaries(self):
        container = dict(name='backend', readiness=None, liveness=None, environment=None, excludedEnvironmentCount=0)
        fragments = [dict(row=0, path='/kind', value='Pod'), dict(row=0, path='/containers/0/name', value='backend')]
        for tool, kind in (('get_pod', 'Pod'), ('get_deployment', 'Deployment')):
            overview = dict(kind=kind, identity={'name': 'backend'})
            for rows, expected in (([overview, container], 1), ([*fragments, container], 2),
                                   ([overview], 0), (fragments, 0), ([], 0)):
                with self.subTest(tool=tool, rows=rows):
                    source = dict(tool=tool, section='containers')
                    self.assertEqual(initial_projection_offset(dict(source=source, rows=rows)), expected)
                    source['section'] = 'overview'
                    self.assertEqual(initial_projection_offset(dict(source=source, rows=rows)), 0)
        issue = dict(identity={'name': 'backend'}, failureSource='ReplicaSet', ownership='unresolved')
        self.assertEqual(initial_projection_offset(dict(source=dict(tool='get_pod', section='containers'),
                                                        rows=[issue])), 0)

    def test_history_cannot_expose_an_unrequested_offset(self):
        first = self.rows[5]
        first['rows'].extend({'desired': n} for n in range(1, 6))
        body = json.loads(self.rows[6]['body'])
        context = json.loads(body['messages'][0]['content'])
        view = context['views'][0]
        view.update(rows=first['rows'][:5], totalStoredRows=6, nextOffset=5)
        body['messages'][0]['content'] = json.dumps(context)
        self.rows[6]['body'] = json.dumps(body)

        eid, sid = first['evidenceId'], first['sessionId']
        call = str(uuid4())
        tool = dict(tool='get_evidence', evidenceId=eid, offset=5)
        history = dict(sessionId=sid, evidenceId=eid, viewId=eid+'/5', originalCallId=first['callId'],
                       operations=dict(kubernetesRequests=0, httpProbes=0), execution=dict(callId=call, tool=tool))
        self.rows[8:8] = [
            dict(type='proposedTools', iteration=2, decision=dict(intent='Investigate', toolRequests=[dict(request=tool)])),
            dict(type='toolStart', sessionId=sid, callId=call, tool=tool),
            history,
            dict(self.rows[6], iteration=3, attempt=3),
            dict(self.rows[7], iteration=3, attempt=3, accountedInput=375, accountedOutput=120),
        ]
        context['iteration'] = 3
        context['views'].append(dict(view, viewId=eid+'/5', rows=first['rows'][5:], nextOffset=None))
        body['messages'][0]['content'] = json.dumps(context)
        self.rows[11]['body'] = json.dumps(body)
        self.rows[-1]['iteration'] = self.attempts = 3
        self.result.update(admittedTools=2, startedTools=2, recordedTools=2)
        self.check_rows(self.rows)
        history['viewId'] = eid+'/4'
        with self.assertRaisesRegex(ValueError, 'unbound history'):
            self.check_rows(self.rows)

    def test_completion_cap(self):
        self.rows[7]['usage'].update(output=2000, total=2125)
        self.rows[7]['accountedOutput'] = 2040
        self.check_rows(self.rows)
        self.rows[7]['usage'].update(output=2001, total=2126)
        self.rows[7]['accountedOutput'] = 2041
        with self.assertRaisesRegex(ValueError, 'inconsistent provider usage'):
            self.check_rows(self.rows)

    def test_duplicate_presented_views(self):
        body = json.loads(self.rows[6]['body'])
        context = body['messages'][0]['content']
        body['messages'][0]['content'] = '{"views":[],' + context[1:]
        self.rows[6]['body'] = json.dumps(body)
        with self.assertRaisesRegex(ValueError, 'duplicate JSON property'):
            self.check_rows(self.rows)


class Isolation(unittest.TestCase):
    def test_effective_settings(self):
        mounts = [{'name':n,'mountPath':p,'readOnly':n!='e'} for n,p in
                  [('e','/evidence'),('s','/var/run/secrets/kubernetes.io/serviceaccount'),('k','/run/groq')]]
        sec = dict(runAsNonRoot=True,runAsUser=1654,runAsGroup=1654,fsGroup=1654,seccompProfile={'type':'RuntimeDefault'})
        limits = dict(allowPrivilegeEscalation=False,readOnlyRootFilesystem=True,capabilities={'drop':['ALL']})
        spec = dict(serviceAccountName='incident-agent-reader',securityContext=sec,
                    containers=[dict(volumeMounts=mounts,securityContext=limits)],
                    volumes=[dict(name='e',emptyDir={'sizeLimit':'64Mi'}),
                             dict(name='s',projected={'sources':[{'serviceAccountToken':{}}]}),
                             dict(name='k',secret={'secretName':'incident-agent-groq','defaultMode':0o440,
                                                   'items':[{'key':'key','path':'key'}]})])
        verify_spec(spec,True)
        for key in ('subPath', 'subPathExpr'):
            with self.subTest(key=key), self.assertRaises(SystemExit):
                mounts[-1][key] = 'key'
                try:
                    verify_spec(spec, True)
                finally:
                    del mounts[-1][key]
        for key,value in dict(runAsUser=0,runAsGroup=0,runAsNonRoot=False,seccompProfile={'type':'Unconfined'},
                              capabilities={'drop':['ALL'],'add':['SYS_ADMIN']}).items():
            bad = copy.deepcopy(spec)
            bad['containers'][0]['securityContext'][key] = value
            with self.subTest(key=key), self.assertRaises(SystemExit):
                verify_spec(bad,True)
        spec['volumes'][0]['emptyDir'] = {}
        with self.assertRaises(SystemExit):
            verify_spec(spec,True)

    def test_kernel_status(self):
        status = 'Uid: 1654 1654 1654 1654\nGid: 1654 1654 1654 1654\nNoNewPrivs: 1\nSeccomp: 2\n'
        status += '\n'.join(f'Cap{k}: 0000' for k in ('Eff','Prm','Bnd','Inh','Amb'))
        verify_process(status)
        for value in ('Seccomp: 2','NoNewPrivs: 1','CapEff: 0000','CapBnd: 0000'):
            with self.assertRaises(SystemExit):
                verify_process(status.replace(value,value[:-1]+'3'))


class SecretPermission(unittest.TestCase):
    def test_named_secret_requires_authenticated_denial(self):
        # Exercise the exact shell check, including the newly mounted credential's namespace.
        script = (Path(__file__).parents[1]/'scripts/verify-reader.sh').read_text()
        denial = script[script.index('denied() {'):script.index('denied -n incident-lab get secrets')]
        setup = """
reader=system:serviceaccount:agent-system:incident-agent-reader
k=(fake)
fake() {
    [[ "$*" == '-n agent-system get secret/incident-agent-groq -o name' ]] || exit 7
    case $1:$RESPONSE in
      *:allowed) echo private-canary; return 0;;
      *:403) echo "Forbidden $reader" >&2; return 1;;
      *) echo NotFound >&2; return 1;;
    esac
}
"""
        for response in ('403','allowed','404'):
            result = subprocess.run(['bash','-c',setup+denial],env={'RESPONSE':response},capture_output=True)
            self.assertEqual(result.returncode == 0, response == '403')
            self.assertNotIn(b'private-canary',result.stdout+result.stderr)


class SmokeRunner(unittest.TestCase):
    def test_process_failures_without_application_receipt(self):
        module = runpy.run_path(str(Path(__file__).parents[1] / 'scripts/groq-smoke.py'))
        model = module['MODELS'][0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'key'
            path.touch(mode=0o600)
            for status, stage, stdout in ((125, 'containerLaunch', b''), (1, 'containerExecution', b''),
                                          (0, 'containerExecution', b'not a receipt')):
                with patch('subprocess.run', return_value=subprocess.CompletedProcess([], status, stdout)):
                    result = module['attempt']('fixture', model, path)
                self.assertEqual((result['stage'], result['exitStatus']), (stage, status or 1))
                self.assertNotIn('not a receipt', str(result))
            with patch('subprocess.run', side_effect=subprocess.TimeoutExpired([], 70)):
                self.assertEqual(module['attempt']('fixture', model, path)['exitStatus'], 124)
