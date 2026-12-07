"""Create blinded review and separate identity-map directories in protected custody."""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from recommendation.inputs import digest, load_export, parse_json
from recommendation.live import save_json, sync_directory
from verify_first_investigation import timestamp

MODELS = re.compile(r'(?i)\b(?:gpt-6\.2-sol|qwen/qwen3\.8-27b|qwen\s*3\.8|openai|groq)\b')
ISO_TIME = re.compile(r'\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})\b')


def mask(value, anchor, fields):
    if isinstance(value, dict):
        return {key: mask(item, anchor, fields) for key, item in value.items()}
    if isinstance(value, list):
        return [mask(item, anchor, fields) for item in value]
    if not isinstance(value, str):
        return value

    def relative(match):
        try:
            stamp = timestamp(match.group(0))
        except ValueError:
            return match.group(0)
        fields.add('timestamps converted to seconds relative to the first evidence view')
        return f'{(stamp - anchor).total_seconds():+.3f}s'

    clean = MODELS.sub('[provider or model masked]', value)
    if clean != value:
        fields.add('explicit model and provider names masked')
    return ISO_TIME.sub(relative, clean) if anchor else clean


def load(path):
    return parse_json(path.read_bytes())


def review_input(directory):
    session = directory / 'session'
    if all((session / name).is_file() for name in ('export.sha256', 'recovery-verified.json', 'artifacts.sha256')):
        subprocess.run(['sha256sum', '--strict', '--quiet', '-c', 'artifacts.sha256'], cwd=session, check=True)
        source = session / 'export.json'
        packet, details = load_export(source, (session / 'export.sha256').read_text().strip())
        result = load(source)['result']
        output = {key: result[key] for key in ('outcome', 'terminationReason', 'rootCauseEntity', 'faultCategory',
                 'factualClaims', 'causalMechanism', 'alternativeHypotheses', 'limitations')}
        return source, 'diagnosis', packet, output
    source = directory / 'operator.json'
    if (directory / 'status.json').is_file() and (directory / 'artifacts.sha256').is_file() and source.is_file():
        subprocess.run(['sha256sum', '--strict', '--quiet', '-c', 'artifacts.sha256'], cwd=directory, check=True)
        operator = load(source)
        return source, 'recommendation', operator['input'], operator['planning'].get('proposal')
    return None


def main():
    os.umask(0o077)
    private = Path.home() / '.local/state/kube-incident-agent/day115/formal'
    if not (private/'oracle.json').is_file() or not (private/'rubric.json').is_file():
        raise SystemExit('Formal oracle and artifact custody are required')
    with (private / 'assignments.csv').open() as stream:
        assigned = {row['slot']: row for row in csv.DictReader(stream) if row['phase'] == 'formal'}
    ids_file = private / 'review-ids.json'
    if not ids_file.exists():
        save_json(ids_file, {slot: uuid4().hex for slot in assigned})
    review_ids = load(ids_file)
    if review_ids.keys() != assigned.keys() or len(set(review_ids.values())) != len(assigned):
        raise SystemExit('Blinded identity manifest differs from the frozen assignment roster')
    batch = private / f'assessment-{uuid4().hex}'
    public = batch / 'review'
    protected = batch / 'custodian'
    public.mkdir(mode=0o700,parents=True)
    protected.mkdir(mode=0o700)
    mapping = []
    review_digests = {}
    dispositions = []
    rubric = load(private/'rubric.json')
    for slot in sorted(assigned, key=review_ids.__getitem__):
        trial = private / slot
        case = review_input(trial) if trial.is_dir() else None
        if case is None:
            rid = review_ids[slot]
            status = trial / 'status.json'
            reason = load(status).get('outcome') if status.is_file() else 'Unstarted'
            dispositions.append(dict(reviewId=rid, slot=slot, reason=reason))
            continue
        source, kind, packet, output = case
        scenario = next((token for token in trial.name.split('-') if token in ('S01','S02','S03','S04')),None)
        if scenario is None:
            continue
        fields = set()
        anchor = timestamp(packet['views'][0]['started']) if packet['views'] else None
        context = dict(symptom=packet['incident']['symptom'], namespace=packet['incident']['namespace'], views=packet['views'])
        if kind == 'recommendation':
            context['diagnosis'] = packet['diagnosis']
        oracle = load(private/'oracle.json')[scenario]
        dimensions = rubric[kind]
        if kind == 'recommendation':
            dimensions = dict(dimensions={key: dimensions[key] for key in ('dimensions','required')},
                              expectedProcedure=dimensions[scenario])
        item = mask(dict(task=kind, context=context, output=output, rubricReference=oracle,
                         rubricVersion=rubric['version'], rubric=dimensions), anchor, fields)
        rid = review_ids[trial.name]
        review = public / f'{rid}.json'
        save_json(review, dict(reviewId=rid, **item))
        review_digests[review.name] = digest(review.read_bytes())
        mapping.append(dict(reviewId=rid, slot=trial.name, secondReview=assigned[trial.name]['second_review'] == 'true',
                            source=str(source.relative_to(private)),
                            sourceSha256=digest(source.read_bytes()), transformations=sorted(fields)))
    ratings = [dict(reviewId=rid.removesuffix('.json'), assessor=None, dimensions={}, evidenceReferences=[],
                    materialClaims=[], limitations=[], unblinding=None) for rid in sorted(review_digests)]
    save_json(public/'rating-template.json',ratings)
    review_digests['rating-template.json'] = digest((public/'rating-template.json').read_bytes())
    save_json(public/'nonreviewable.json', [dict(reviewId=row['reviewId'], disposition='No output for review')
                                          for row in dispositions])
    review_digests['nonreviewable.json'] = digest((public/'nonreviewable.json').read_bytes())
    save_json(protected/'nonreviewable-map.json',dispositions)
    save_json(protected/'second-review-ids.json',sorted(row['reviewId'] for row in mapping if row['secondReview']))
    save_json(protected/'identity-map.json',sorted(mapping,key=lambda value:value['reviewId']))
    save_json(protected/'review-sha256.json',review_digests)
    sync_directory(batch)
    print(f'Sealed {len(mapping)} review copies in owner-only custody at {batch.name}.')


if __name__ == '__main__':
    main()
