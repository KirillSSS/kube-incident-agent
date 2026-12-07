"""Admit a supervised export or use a pinned fixture to produce an operator report."""
import argparse
import json
from pathlib import Path
import sys

from .inputs import PINS, load, load_export
from .planner import replay, report, request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', choices=(*PINS, 'export'))
    parser.add_argument('--export', type=Path, help='Trusted supervisor export of incident, result and journal')
    parser.add_argument('--export-sha256', help='SHA-256 recorded by the trusted supervisor')
    parser.add_argument('--reply', type=Path, action='append', default=[],
                        help='One offline model-reply fixture, optionally followed by one correction')
    parser.add_argument('--format', choices=('text', 'markdown', 'json', 'request'), default='text')
    parser.add_argument('--report-file', type=Path, help='Write a new private Markdown operator report')
    parser.add_argument('--progress', action='store_true', help='Print admission, planning and policy status to stderr')
    parser.add_argument('--planner-key-file', type=Path, help='Use the existing host Groq credential for live planning')
    parser.add_argument('--planner-dispatch-limit', type=int, choices=(1, 2),
                        help='Separately authorized Planner POSTs, including a possible shape correction')
    args = parser.parse_args()
    with_metrics = args.format == 'markdown' or args.report_file is not None
    if args.report_file and (args.format == 'request' or args.report_file.exists() or args.report_file.is_symlink() or
                             not args.report_file.parent.is_dir()):
        parser.error('report file must be a new path in an existing directory and requires a reportable result')
    if len(args.reply) > 2:
        parser.error('at most one proposal and one correction')
    exported = args.source == 'export'
    if exported != (args.export is not None and args.export_sha256 is not None) or (
            not exported and (args.export is not None or args.export_sha256 is not None)):
        parser.error('export requires both --export and --export-sha256')
    live = args.planner_key_file is not None
    if live != (args.planner_dispatch_limit is not None) or live and (
            not exported or args.reply or args.format == 'request'):
        parser.error('live planning requires an export and both Planner options, without replay replies or request mode')
    if exported:
        try:
            packet, details = load_export(args.export, args.export_sha256, with_metrics=with_metrics)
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
    if args.format == 'request':
        if packet['diagnosis'] is None:
            parser.error('no admitted diagnosis for planning')
        print(json.dumps(request(packet), ensure_ascii=True))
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
            print(f"[PLANNER] Starting Groq planning | maximum {args.planner_dispatch_limit} POST(s)",
                  file=sys.stderr, flush=True)
    if live:
        from .live import run
        result = run(packet, details, args.export, args.planner_key_file, args.planner_dispatch_limit)
    else:
        result = replay(packet, replies)
    if args.progress:
        posts = result.get('physicalDispatches')
        print(f"[PLANNER] {result['mode']} | POSTs {posts if posts is not None else 'unknown'}",
              file=sys.stderr)
        print(f"[POLICY] v{result['policyVersion']} | {result['status']}", file=sys.stderr)
    rendered = None
    if with_metrics:
        from .operator_report import markdown
        rendered = markdown(packet, details, result)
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
