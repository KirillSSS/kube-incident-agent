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
    parser.add_argument('--format', choices=('text', 'json', 'request'), default='text')
    parser.add_argument('--planner-key-file', type=Path, help='Use the existing host Groq credential for live planning')
    parser.add_argument('--planner-dispatch-limit', type=int, choices=(1, 2),
                        help='Separately authorized Planner POSTs, including a possible shape correction')
    args = parser.parse_args()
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
            packet, details = load_export(args.export, args.export_sha256)
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            message = 'Trusted export failed custody or independent diagnosis verification.'
            if args.format == 'json':
                print(json.dumps(dict(admission=dict(status='InvalidDiagnosis', reason=message))))
            else:
                print(f'InvalidDiagnosis — {message}')
            print(str(exc), file=sys.stderr)
            return 1
    else:
        packet, details = load(args.source)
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
    if live:
        from .live import run
        result = run(packet, details, args.export, args.planner_key_file, args.planner_dispatch_limit)
    else:
        result = replay(packet, replies)
    if args.format == 'json':
        print(json.dumps(dict(input=packet, admission=details, planning=result), ensure_ascii=True))
    else:
        print(report(packet, details, result))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(f'Recommendation workflow failed: {exc}')
