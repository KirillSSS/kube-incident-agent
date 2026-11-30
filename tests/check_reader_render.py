"""Check ConfigMap resourceNames against the canonical kubectl kustomize output."""
import re
import sys
from pathlib import Path


def documents(path, kind):
    return [doc for doc in Path(path).read_text().split('\n---\n')
            if f'\nkind: {kind}\n' in doc]


workloads, access = sys.argv[1:]
names = [re.search(r'^  name: (.+)$', doc, re.M)[1] for doc in documents(workloads, 'ConfigMap')]
role, = documents(access, 'Role')
allowed = re.search(r'  resourceNames:\n((?:  - [^\n]+\n)+)  resources:\n  - configmaps\n', role)
if not allowed or names != ['api-config'] or allowed[1].splitlines() != ['  - ' + names[0]]:
    raise SystemExit('Rendered ConfigMap name and reader allowlist diverge')
