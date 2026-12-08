"""Admit a supervised export or use a pinned fixture to produce an operator report."""
import argparse
import json
from pathlib import Path
import sys

from .inputs import PINS, load, load_export, reference_packet
from .planner import MODELS, configuration, replay, report, request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', choices=(*PINS, 'export'))
    parser.add_argument('--export', type=Path, help='Trusted supervisor export of incident, result and journal')
    parser.add_argument('--export-sha256', help='SHA-256 recorded by the trusted supervisor')
    parser.add_argument('--reference', type=Path, help='Private independently pinned normalized reference diagnosis')
    parser.add_argument('--reference-sha256', help='SHA-256 recorded by the reference custodian')
    parser.add_argument('--reply', type=Path, action='append', default=[],
                        help='One offline model-reply fixture, optionally followed by one correction')
    parser.add_argument('--format', choices=('text', 'markdown', 'json', 'request'), default='text')
    parser.add_argument('--report-file', type=Path, help='Write a new private Markdown operator report')
    parser.add_argument('--progress', action='store_true', help='Print admission, planning and policy status to stderr')
    parser.add_argument('--planner-contract', type=int, choices=(3, 4),
                        help='Select v3 historical compatibility or v4 deterministic preparation')
    parser.add_argument('--planner-provider', choices=MODELS)
    parser.add_argument('--planner-model', choices=MODELS.values())
    revisions = parser.add_mutually_exclusive_group()
    revisions.add_argument('--engineering-candidate', action='store_true',
                           help='Use Day 1.22 operational guidance; defaults to Sol Medium and policy v4')
    revisions.add_argument('--release-candidate', action='store_true',
                           help='Use the first Day 1.24 compact Planner context and revised v4 historical binding')
    revisions.add_argument('--final-candidate', action='store_true',
                           help='Use Day 1.24b view and identity compaction with revised v4 historical binding')
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument('--planner-key-file', type=Path, help='Use the host Groq credential')
    keys.add_argument('--planner-openai-key-file', type=Path, help='Use the separate host OpenAI credential')
    parser.add_argument('--planner-dispatch-limit', type=int, choices=(1, 2),
                        help='Separately authorized Planner POSTs, including a possible shape correction')
    args = parser.parse_args()
    stabilized = args.release_candidate or args.final_candidate
    candidate = args.engineering_candidate or stabilized
    args.planner_contract = args.planner_contract or (4 if candidate else 3)
    args.planner_provider = args.planner_provider or ('openai' if candidate else 'groq')
    if candidate:
        if args.planner_contract != 4:
            parser.error('engineering Planner requires policy v4')
        args.planner_model = args.planner_model or MODELS[args.planner_provider]
    with_metrics = args.format == 'markdown' or args.report_file is not None
    if args.report_file and (args.format == 'request' or args.report_file.exists() or args.report_file.is_symlink() or
                             not args.report_file.parent.is_dir()):
        parser.error('report file must be a new path in an existing directory and requires a reportable result')
    maximum = 1 if args.planner_contract == 4 else 2
    if len(args.reply) > maximum or args.planner_dispatch_limit is not None and args.planner_dispatch_limit > maximum:
        parser.error('dispatch or reply allowance exceeds the selected Planner contract')
    options = dict(policy_version=args.planner_contract, provider=args.planner_provider, model=args.planner_model)
    try:
        configuration(**options)
    except ValueError as exc:
        parser.error(str(exc))
    if (args.planner_key_file and args.planner_provider != 'groq'
            or args.planner_openai_key_file and args.planner_provider != 'openai'):
        parser.error('Planner credential option must match the selected provider')
    exported = args.source == 'export'
    if exported != (args.export is not None and args.export_sha256 is not None) or (
            not exported and (args.export is not None or args.export_sha256 is not None)):
        parser.error('export requires both --export and --export-sha256')
    key_path = args.planner_key_file or args.planner_openai_key_file
    live = key_path is not None
    if live != (args.planner_dispatch_limit is not None) or live and (
            not exported or args.reply or args.format == 'request'):
        parser.error('live planning requires an export and both Planner options, without replay replies or request mode')
    reference = args.reference is not None
    if reference != (args.reference_sha256 is not None) or reference and not exported:
        parser.error('reference requires a verified export and both reference custody arguments')
    reference_root = args.export.parent / 'path-b' if reference else None
    if reference and live and (args.planner_dispatch_limit != 1 or args.reference != reference_root / 'reference.json'):
        parser.error('live Path B requires one POST and the canonical path-b/reference.json beside the export')
    if exported:
        try:
            packet, details = load_export(args.export, args.export_sha256, with_metrics=with_metrics)
            if reference:
                packet, details = reference_packet(packet, details, args.reference, args.reference_sha256)
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            message = 'Trusted export failed custody or independent diagnosis verification.'
            if args.format == 'json':
                print(json.dumps(dict(admission=dict(status='InvalidDiagnosis', reason=message))))
            else:
                print(f'InvalidDiagnosis — {message}')
            print(str(exc), file=sys.stderr)
            return 1
    else:
        packet, details = load(args.source, with_metrics=with_metrics)
    options.update(engineering=args.engineering_candidate, stabilized=stabilized, identity_columns=args.final_candidate)
    if args.format == 'request':
        if packet['diagnosis'] is None:
            parser.error('no admitted diagnosis for planning')
        print(json.dumps(request(packet, **options), ensure_ascii=True))
        return
    replies = []
    for path in args.reply:
        with path.open('rb') as src:
            data = src.read(24001)
        if len(data) > 24000:
            parser.error('reply exceeds 24000 bytes')
        replies.append(data.decode())
    if args.progress:
        admission = details.get('status', details['outcome'])
        print(f"[ADMISSION] {admission}", file=sys.stderr, flush=True)
        if live and packet['diagnosis'] is not None:
            provider = 'OpenAI' if args.planner_provider == 'openai' else 'Groq'
            print(f"[PLANNER] Starting {provider} planning | maximum {args.planner_dispatch_limit} POST(s)",
                  file=sys.stderr, flush=True)
    planner_metrics = {}
    if live:
        from .live import run
        result = run(packet, details, args.export, key_path, args.planner_dispatch_limit, metrics=planner_metrics,
                     receipt_root=reference_root, **options)
    else:
        result = replay(packet, replies, **options)
    if args.progress:
        posts = result.get('physicalDispatches')
        print(f"[PLANNER] {result['mode']} | POSTs {posts if posts is not None else 'unknown'}",
              file=sys.stderr)
        if result.get('providerOutcome'):
            print(f"[PLANNER] {result['providerOutcome']} | usage {result.get('usageStatus', 'Unknown')}", file=sys.stderr)
        accepted = result['status'] == 'PolicyAccepted'
        if accepted:
            proposal = result['proposal']
            change = ''
            if proposal['action'] == 'ScaleDeployment':
                change = f" | replicas {proposal['precondition']['current']['replicas']} → {proposal['parameters']['replicas']}"
            print(f"[PLANNER] {proposal['action']}{change}", file=sys.stderr)
        from .operator_report import UNVERIFIED_LABEL, unverified_proposal
        review = ' | Operator review required' if accepted else ''
        if unverified_proposal(packet, result):
            review = f' | {UNVERIFIED_LABEL}'
        print(f"[POLICY] v{result['policyVersion']} | {result['status']}{review}", file=sys.stderr)
    rendered = None
    if with_metrics:
        from .operator_report import markdown
        rendered = markdown(packet, details, result, planner_metrics=planner_metrics)
    if args.report_file:
        from .live import save
        save(args.report_file, (rendered + '\n').encode())
        if args.progress:
            print(f"[REPORT] {args.report_file}", file=sys.stderr)
    if args.format == 'markdown':
        print(rendered)
    elif args.format == 'json':
        details.pop('investigationMetrics', None)
        print(json.dumps(dict(input=packet, admission=details, planning=result), ensure_ascii=True))
    else:
        print(report(packet, details, result))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(f'Recommendation workflow failed: {exc}')
