"""Offline recommendation policy v1. All outcomes are advisory."""
import json
import re
from datetime import datetime
from uuid import UUID

SCOPE = 'incident-lab'
APPS = ('api', 'backend')
ACTIONS = {
    'ScaleDeployment': 'Deployment', 'UpdateReadinessProbe': 'Deployment',
    'UpdateServiceSelector': 'Service', 'UpdateUpstreamConfiguration': 'Deployment',
}
CHECKS = {
    'ReadyReplicas': 'Read the Deployment and confirm the intended replicas are available.',
    'ReadyEndpoints': 'Inspect the Service endpoints and confirm Ready targets match the selected Pods.',
    'LocalReadiness': 'Check local readiness on the affected workload.',
    'ItemLookup': 'Verify a sample API item lookup returns the expected item and HTTP success.',
    'UnaffectedHealth': 'Check local health on the other workload for regression.',
}
POLICY_VERSION = 3
TARGET_CHECK = {
    'ScaleDeployment': 'ReadyReplicas',
    'UpdateServiceSelector': 'ReadyEndpoints',
    'UpdateReadinessProbe': 'LocalReadiness',
    'UpdateUpstreamConfiguration': 'LocalReadiness',
}
KEYS = ('BACKEND_BASE_URL', 'UPSTREAM_TIMEOUT_MS')
ORIGIN = 'http://backend.incident-lab.svc.cluster.local:8080'


def exact(value, *keys):
    return isinstance(value, dict) and set(value) == set(keys)


def number(value, low, high):
    return type(value) is int and low <= value <= high


def identifier(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def prose(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 500 and value.isprintable()


def command_text(value):
    return re.search(r'(?:`|\$\(|&&|\|\||\b(?:kubectl|curl|bash|powershell|sudo|helm)\b)', value, re.I) is not None


def recorded_time(view):
    # .NET preserves seven fractional digits. Python 3.10's fromisoformat
    # accepts fewer, so compare calendar seconds and fractional ticks separately.
    value = view['ended'].replace('Z', '+00:00')
    second, offset = value[:-6], value[-6:]
    whole, _, fraction = second.partition('.')
    return datetime.fromisoformat(whole + offset), int(fraction.ljust(7, '0'))


def parameters(action, name, p):
    if action == 'ScaleDeployment':
        return exact(p, 'replicas') and number(p['replicas'], 1, 3)
    if action == 'UpdateServiceSelector':
        return exact(p, 'selector') and exact(p['selector'], 'app') and p['selector']['app'] == name
    if action == 'UpdateReadinessProbe':
        return (exact(p, 'container', 'path', 'port', 'periodSeconds', 'failureThreshold') and
                p['container'] == name and p['path'] == '/health/ready' and number(p['port'], 8080, 8080)
                and number(p['periodSeconds'], 2, 10) and number(p['failureThreshold'], 1, 5))
    if name != 'api' or not exact(p, 'container', 'key', 'setting') or p['container'] != name or p['key'] not in KEYS:
        return False
    key, setting = p['key'], p['setting']
    if exact(setting, 'configMap', 'key'):
        return setting == {'configMap': 'api-config', 'key': key}
    if not exact(setting, 'literal'):
        return False
    return setting['literal'] == ORIGIN if key == 'BACKEND_BASE_URL' else number(setting['literal'], 100, 30000)


def scoped_rows(views, kind, name):
    """Keep row provenance. A newer read of the subject supersedes its older state."""
    candidates = []
    for view in views:
        tool = view['source']
        named = tool.get('name') == name and tool['tool'] == {'Deployment':'get_deployment', 'Service':'get_service'}[kind]
        if not named and not (kind == 'Deployment' and tool['tool'] == 'list_workloads'):
            continue
        if named and view['status'] not in ('Success', 'Partial'):
            candidates.append((view, {}, None))
            continue
        if view['status'] not in ('Success', 'Partial'):
            continue
        identities = [row['identity'] for row in view['rows'] if row.get('kind') == kind and
                      isinstance(row.get('identity'), dict) and row['identity'].get('name') == name]
        if named and not identities:
            identities = [view.get('targetIdentity') or {}]
        if (not named and not identities and view['source'].get('cursor') is None and
                view.get('cursor') is None and view.get('nextOffset') is None):
            candidates.append((view, {}, None))
        for identity in identities:
            if identity.get('namespaceProperty') == SCOPE and identity.get('name') == name:
                row = next((r for r in view['rows'] if r.get('identity') == identity and r.get('kind') == kind), {})
                candidates.append((view, row, identity))
            elif named:
                candidates.append((view, {}, None))
    return sorted(candidates, key=lambda entry: recorded_time(entry[0]))


def observed_value(action, name, params, view, row):
    if action == 'ScaleDeployment' and number(row.get('desired'), 0, 2147483647):
        return {'replicas': row['desired']}
    if action == 'UpdateServiceSelector' and row.get('selectorKeyCount') == 1 and row.get('excludedSelectorCount') == 0:
        if isinstance(row.get('appSelector'), str):
            return {'selector': {'app': row['appSelector']}}
    if view['source'].get('tool') == 'get_deployment':
        for container in view['rows']:
            if container.get('name') != name:
                continue
            if action == 'UpdateReadinessProbe':
                probe = container.get('readiness')
                if exact(probe, 'path', 'port', 'periodSeconds', 'failureThreshold') and all(v is not None for v in probe.values()):
                    return dict(container=name, **probe)
            if action == 'UpdateUpstreamConfiguration':
                for entry in container.get('environment') or []:
                    if entry.get('name') != params['key']:
                        continue
                    if entry.get('valueStatus') == 'included':
                        setting = {'literal': entry['value']}
                    elif entry.get('valueStatus') == 'reference' and entry.get('reference'):
                        setting = {'configMap': entry['reference']['name'], 'key': entry['reference']['key']}
                    else:
                        continue
                    return dict(container=name, key=params['key'], setting=setting)
    return None


def pod_snapshot_times(views):
    """Bind persisted continuation handles to the initial acquisition's time."""
    pages = {}
    for view in views:
        if view.get('cursor'):
            pages.setdefault(view['cursor'], []).append(view)

    def snapshot(view):
        source = view['source']
        version = view.get('resourceVersion')
        visited = set()
        while cursor := view['source'].get('cursor'):
            if cursor in visited or not version:
                return None
            visited.add(cursor)
            parents = [v for v in pages.get(cursor, [])
                       if v['source'].get('app') == source.get('app')
                       and v.get('resourceVersion') == version and v['status'] in ('Success', 'Partial')
                       and recorded_time(v) < recorded_time(view)]
            # Local view offsets can expose the same acquisition repeatedly.
            lineage = {(v['viewId'].rsplit('/', 1)[0], v['source'].get('cursor'), recorded_time(v))
                       for v in parents}
            if len(lineage) != 1:
                return None
            view = parents[0]
        return recorded_time(view)

    return {view['viewId']: snapshot(view) for view in views}


def ready_selector_target(views, label):
    """Track Pod names across UID replacement and retain uncertainty at the newest collection time."""
    pod_reads = [v for v in views if v['source']['tool'] in ('list_pods', 'get_pod')]
    snapshots = pod_snapshot_times([v for v in pod_reads if v['source']['tool'] == 'list_pods'])
    initial_views = {v['viewId'] for v in pod_reads if v['viewId'].endswith('/0')}
    candidates = {}
    inventories = []
    for view in pod_reads:
        source = view['source']
        named = source['tool'] == 'get_pod'
        if not named and source.get('app') not in (None, label):
            continue
        snapshot = recorded_time(view) if named else snapshots[view['viewId']]
        order = snapshot or recorded_time(view)
        seen = set()
        target = view.get('targetIdentity') or {}
        for row in view['rows']:
            identity = row.get('identity') or {}
            name, uid = identity.get('name'), identity.get('uid')
            if not name or identity.get('namespaceProperty') != SCOPE or (named and source.get('name') != name):
                continue
            seen.add(name)
            conditions = [c.get('status') for c in row.get('conditions') or [] if c.get('type') == 'Ready']
            ready = (snapshot is not None and view['status'] in ('Success', 'Partial')
                     and identifier(uid) and row.get('kind') == 'Pod'
                     and row.get('ownership') == 'verified' and identity.get('app') == label
                     and (not named or not target or (target.get('uid') == uid and target.get('name') == name
                          and target.get('namespaceProperty') == SCOPE))
                     and 'deletionTimestamp' in row and row['deletionTimestamp'] is None and conditions == ['True'])
            candidates.setdefault(name, []).append((order, uid, ready))
        if named and source.get('name') not in seen:
            # A continuation of the same acquisition can expose container rows
            # only. Its initial Pod row, if present, carries the readiness.
            if not (view['status'] in ('Success', 'Partial') and target.get('name') == source.get('name')
                    and target.get('namespaceProperty') == SCOPE and not view['viewId'].endswith('/0')
                    and view['viewId'].rsplit('/', 1)[0] + '/0' in initial_views):
                candidates.setdefault(source['name'], []).append((order, None, False))
        if (not named and view['status'] == 'Success' and not view.get('limitation')
                and source.get('cursor') is None and view.get('cursor') is None
                and view.get('nextOffset') is None and view['viewId'].endswith('/0')):
            inventories.append((order, seen))
    for name, observations in candidates.items():
        latest = max(order for order, _, _ in observations)
        states = {(uid, ready) for order, uid, ready in observations if order == latest}
        if len(states) != 1 or not next(iter(states))[1]:
            continue
        # A complete, newer inventory can supersede an older observation by
        # omission. Partial or continued results cannot establish absence.
        if any(order >= latest and name not in seen for order, seen in inventories):
            continue
        return True
    return False


def supporting_state(action, params, views):
    if action == 'UpdateServiceSelector':
        return ready_selector_target(views, params['selector']['app'])
    if action == 'UpdateUpstreamConfiguration' and 'configMap' in params['setting']:
        configs = [v for v in views if v['source'].get('tool') == 'get_config_map'
                   and v['source'].get('name') == 'api-config']
        latest = max(configs, key=recorded_time, default=None)
        if latest and latest['status'] in ('Success', 'Partial'):
            for row in latest['rows']:
                identity = row.get('identity') or {}
                if identity.get('name') != 'api-config' or identity.get('namespaceProperty') != SCOPE:
                    continue
                key = params['key']
                value = (row.get('settings') or {}).get(key)
                return value == ORIGIN if key == 'BACKEND_BASE_URL' else number(value, 100, 30000)
        return False
    return True


def evaluate(packet, proposal, *, historical_binding=None):
    """Evidence comes only from the trusted input loader. Never infer missing preconditions."""
    if packet['diagnosis'] is None:
        return 'NoAction', 'No admitted diagnosis for this incident.'
    if proposal is None:
        return 'PlanningFailed', 'No completed planning decision.'
    if not isinstance(proposal, dict) or type(proposal.get('version')) is not int or proposal['version'] != 1:
        return 'InvalidProposal', 'Malformed proposal or unsupported version.'
    if proposal.get('diagnosisRef') != packet['diagnosisRef']:
        return 'DeniedByPolicy', 'Proposal references a different diagnosis.'
    action = proposal.get('action')
    if action == 'NoAction':
        if exact(proposal, 'version', 'diagnosisRef', 'action', 'reason') and prose(proposal['reason']):
            if command_text(proposal['reason']):
                return 'DeniedByPolicy', 'Command text in the proposal.'
            return 'NoAction', proposal['reason']
        return 'InvalidProposal', 'A NoAction decision requires a bounded reason.'
    if not isinstance(action, str) or action not in ACTIONS:
        return 'DeniedByPolicy', 'Action outside the recommendation catalogue.'
    if not exact(proposal, 'version', 'diagnosisRef', 'action', 'target', 'parameters', 'precondition',
                 'rationale', 'verification', 'risk') or not all(prose(proposal[k]) for k in ('rationale','risk')):
        return 'InvalidProposal', 'Malformed action proposal.'
    if any(command_text(proposal[k]) for k in ('rationale', 'risk')):
        return 'DeniedByPolicy', 'Command text in the proposal.'
    target, p, pre = proposal['target'], proposal['parameters'], proposal['precondition']
    if not exact(target, 'kind', 'namespace', 'name', 'uid') or not exact(pre, 'viewId', 'resourceVersion', 'current'):
        return 'InvalidProposal', 'Malformed target or evidence precondition.'
    name, kind = target['name'], target['kind']
    if (kind != ACTIONS[action] or target['namespace'] != SCOPE or name not in APPS or
            not identifier(target['uid']) or not parameters(action, name, p)):
        return 'DeniedByPolicy', 'Target, identity or parameters outside the versioned lab bounds.'
    root = packet['diagnosis']['rootCauseEntity']
    if kind == root['kind'] and name == root['name'] and root['uid'] and root['uid'] != target['uid']:
        return 'DeniedByPolicy', 'Target conflicts with the admitted root identity.'
    checks = proposal['verification']
    if (not isinstance(checks, list) or not 1 <= len(checks) <= len(CHECKS) or
            any(not isinstance(c, str) or c not in CHECKS for c in checks) or len(checks) != len(set(checks))):
        return 'InvalidProposal', 'Verification steps must be distinct catalogue checks.'
    missing = [check for check in (TARGET_CHECK[action], 'ItemLookup', 'UnaffectedHealth') if check not in checks]
    if missing:
        return 'InvalidProposal', 'Missing required verification checks: ' + ', '.join(missing) + '.'
    if historical_binding is not None:
        latest_target, latest_pre, error = historical_binding(action, name, p)
        if error:
            return 'PreconditionsUnverified', error
        if target != latest_target or any(pre[field] != latest_pre[field] for field in ('viewId', 'resourceVersion')):
            return 'DeniedByPolicy', 'Proposal differs from the authoritative historical binding.'
        current = latest_pre['current']
    else:
        rows = scoped_rows(packet['views'], kind, name)
        if not rows:
            return 'PreconditionsUnverified', 'No visible state for the proposed target.'
        view, row, identity = rows[-1]
        if not identity or not identity.get('uid') or not identity.get('resourceVersion'):
            return 'PreconditionsUnverified', 'Latest target identity or resource version is unavailable.'
        if identity['uid'] != target['uid'] or pre['resourceVersion'] != identity['resourceVersion']:
            return 'DeniedByPolicy', 'Target UID or resource version is stale.'
        if view['viewId'] != pre['viewId']:
            return 'DeniedByPolicy', 'Precondition is not bound to the latest target view.'
        current = observed_value(action, name, p, view, row)
    if current is None or json.dumps(current, sort_keys=True) != json.dumps(pre['current'], sort_keys=True):
        return 'PreconditionsUnverified', 'Recorded target state does not establish the proposed precondition.'
    comparable = dict(current)
    if action == 'UpdateReadinessProbe' and comparable['port'] == '8080':
        comparable['port'] = 8080
    if comparable == p:
        return 'NoAction', 'Requested state already appears in the cited observation.'
    if not supporting_state(action, p, packet['views']):
        return 'PreconditionsUnverified', 'Matching Ready Pods or the referenced configuration value still require verification.'
    return 'PolicyAccepted', 'Target, parameters and observed precondition pass policy for the frozen evidence.'
