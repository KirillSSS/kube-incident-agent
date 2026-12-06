"""Offline RQ3 fixture to policy decision and operator report."""
import argparse
import json
from pathlib import Path
import sys

from .inputs import PINS, load
from .planner import replay, report, request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', choices=PINS)
    parser.add_argument('--reply', type=Path, action='append', default=[],
                        help='One offline model-reply fixture, optionally followed by one correction')
    parser.add_argument('--format', choices=('text', 'json', 'request'), default='text')
    args = parser.parse_args()
    if len(args.reply) > 2:
        parser.error('at most one proposal and one correction')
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
    result = replay(packet, replies)
    if args.format == 'json':
        print(json.dumps(dict(input=packet, admission=details, planning=result), ensure_ascii=True))
    else:
        print(report(packet, details, result))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(f'Offline input verification failed: {exc}')
