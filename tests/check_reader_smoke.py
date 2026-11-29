"""Check an acceptance batch and report Service and direct Pod reachability separately."""
import argparse
import json
import sys


def validate(views, external=False):
    inventory, service, pod = views
    if inventory['status'] != 'Success' or {r['identity']['name'] for r in inventory['rows']} != {'api', 'backend'}:
        raise ValueError('Incomplete workload inventory')
    for view, target in ((service, 'backend'), (pod, 'backend-pod')):
        if view['source']['target'] != target:
            raise ValueError('Unexpected probe target')
        row, = view['rows']
        code = row.get('statusCode')
        print(target, view['status'], code, view.get('limitation'))
        if external and view['status'] in ('Timeout', 'Unavailable') and (
                row['target']['freshConnection'] is True and 'statusCode' in row and code is None
                and row.get('failurePhase') == 'beforeResponse' and row.get('failureKind') in ('interrupted', 'transportError')):
            continue
        if view['status'] != 'Success' or code != 200 or row.get('body') != {'status': 'ready'}:
            raise ValueError('Unexpected baseline probe result')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--external', action='store_true')
    args = parser.parse_args()
    validate(json.load(sys.stdin), args.external)
