"""Render a publication-ready SVG of recorded diagnostic resource consumption."""
from html import escape
import json
from pathlib import Path


def main():
    directory = Path(__file__).resolve().parents[1]
    cases = json.loads((directory / 'data/diagnostics.json').read_text())
    cases = [case for case in cases if case['phase'] in ('development', 'historical-development')]
    width, left = 930, 290
    height = 143 + 43 * len(cases)
    maximum = max((case['reportedInput'] or 0) + (case['reportedOutput'] or 0) for case in cases)
    scale_max = (maximum // 10000 + 1) * 10000
    scale = 510 / scale_max
    ink, input_color, output_color = '#162230', '#246b9f', '#b45427'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
             '<title>Reported diagnostic tokens in development trajectories</title>',
             '<desc>Stacked input and completion totals from verified journals. An asterisk marks incomplete usage reporting.</desc>',
             f'<rect width="{width}" height="{height}" fill="white"/>',
             f'<g font-family="DejaVu Sans, sans-serif" fill="{ink}">',
             '<text x="24" y="34" font-size="21" font-weight="bold">Reported diagnostic tokens in development trajectories</text>',
             f'<rect x="{left}" y="58" width="17" height="13" fill="{input_color}"/>',
             f'<text x="{left+24}" y="69" font-size="13">Input</text>',
             f'<rect x="{left+90}" y="58" width="17" height="13" fill="{output_color}"/>',
             f'<text x="{left+114}" y="69" font-size="13">Completion</text>']
    for tick in range(0, scale_max+1, 10000):
        x = left + tick * scale
        parts += [
            f'<path d="M{x:.1f} 85V{height-53}" stroke="#d8e0e7"/>',
            f'<text x="{x:.1f}" y="{height-35}" text-anchor="middle" font-size="12">{tick // 1000}k</text>',
        ]
    for index, case in enumerate(cases):
        top = 88 + 43*index
        inp, out = case['reportedInput'], case['reportedOutput']
        label = f"{case['slot']} · {case['scenario']}"
        if case['missingCoreUsage']:
            label += ' *'
        parts.append(f'<text x="24" y="{top+17}" font-size="13">{escape(label)}</text>')
        if inp is None or out is None:
            parts.append(f'<text x="{left+8}" y="{top+17}" font-size="13">Unknown</text>')
            continue
        parts += [
            f'<rect x="{left}" y="{top}" width="{inp*scale:.1f}" height="22" fill="{input_color}"/>',
            f'<rect x="{left+inp*scale:.1f}" y="{top}" width="{out*scale:.1f}" height="22" fill="{output_color}"/>',
            f'<text x="{left+(inp+out)*scale+8:.1f}" y="{top+17}" font-size="12">{inp+out:,}</text>',
        ]
    parts += [f'<text x="24" y="{height-12}" font-size="12">* Known token subtotal. Reasoning is included in completion when reported.</text>',
              '</g></svg>']
    (directory / 'figures/development-token-consumption.svg').write_text('\n'.join(parts)+'\n')


def plot_status():
    directory = Path(__file__).resolve().parents[1]
    matrix = json.loads((directory / 'data/matrix-counts.json').read_text())
    labels = {'sol-core': 'Sol core', 'sol-extension': 'Sol extension',
              'qwen-core': 'Qwen core', 'qwen-extension': 'Qwen extension',
              'planner-core': 'Planner core', 'planner-extension': 'Planner extension'}
    states = {'completed': ('#246b9f', 'Completed'), 'failed': ('#b45427', 'Technical failure'),
              'incomplete': ('#9a70ad', 'Incomplete'), 'unstarted': ('#d4dce4', 'Unstarted')}
    width, height, left, step = 820, 386, 180, 34
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
             '<title>Formal evaluation slot dispositions</title>',
             '<desc>Formal assigned slots by component, execution block and recorded disposition.</desc>',
             f'<rect width="{width}" height="{height}" fill="white"/>',
             '<g font-family="DejaVu Sans, sans-serif" fill="#162230">',
             '<text x="24" y="34" font-size="21" font-weight="bold">Formal evaluation slot dispositions</text>']
    for index, (_, (color, label)) in enumerate(states.items()):
        x = 25 + index * 190
        parts.extend((f'<rect x="{x}" y="57" width="17" height="13" fill="{color}"/>',
                      f'<text x="{x+25}" y="69" font-size="13">{label}</text>'))
    for tick in range(0, 17, 4):
        x = left + tick * step
        parts.extend((f'<path d="M{x} 90V310" stroke="#d8e0e7"/>',
                      f'<text x="{x}" y="332" text-anchor="middle" font-size="12">{tick}</text>'))
    for index, (block, label) in enumerate(labels.items()):
        top = 96 + index*36
        parts.append(f'<text x="24" y="{top+16}" font-size="14">{label}</text>')
        x = left
        for state, (color, _) in states.items():
            value = matrix[block][state]
            if value:
                parts.append(f'<rect x="{x}" y="{top}" width="{value*step}" height="22" fill="{color}"/>')
                x += value * step
    parts.extend(('<text x="24" y="365" font-size="12">Assignments classified from verified technical receipts. No semantic scores are shown.</text>',
                  '</g></svg>'))
    (directory / 'figures/formal-slot-dispositions.svg').write_text('\n'.join(parts)+'\n')


def plot_grounded_outcomes():
    directory = Path(__file__).resolve().parents[1]
    metrics = json.loads((directory / 'data/final-metrics.json').read_text())
    rows = [('Sol B1', metrics['sol']['B1']), ('Sol C1', metrics['sol']['C1']),
            ('Planner A', metrics['planner']['A']), ('Planner B', metrics['planner']['B'])]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="820" height="340" viewBox="0 0 820 340" role="img">',
             '<title>Grounded diagnostic and complete advisory outcomes</title>',
             '<desc>Bars show technical admission or Planner execution and complete semantic success over assigned slots.</desc>',
             '<rect width="820" height="340" fill="white"/>',
             '<g font-family="DejaVu Sans, sans-serif" fill="#162230">',
             '<text x="24" y="34" font-size="21" font-weight="bold">Technical attainment and complete semantic outcomes</text>',
             '<rect x="24" y="56" width="18" height="13" fill="#dae4ed"/>',
             '<text x="49" y="67" font-size="13">Admitted diagnosis or executed Planner slot</text>',
             '<rect x="385" y="56" width="18" height="13" fill="#246b9f"/>',
             '<text x="410" y="67" font-size="13">Grounded diagnosis or complete recommendation</text>']
    left, width = 142, 480
    for tick in range(0, 101, 25):
        x = left + width * tick / 100
        parts.extend((f'<path d="M{x} 86V280" stroke="#e1e7ed"/>',
                      f'<text x="{x}" y="302" text-anchor="middle" font-size="12">{tick}%</text>'))
    for i, (name, row) in enumerate(rows):
        y = 95 + i * 49
        denominator = row['assigned']
        technical = row.get('coverage', row['executed'])
        success = row['success']
        parts += [
            f'<text x="24" y="{y+17}" font-size="14">{name}</text>',
            f'<rect x="{left}" y="{y}" width="{width*technical/denominator:.1f}" height="22" fill="#dae4ed"/>',
            f'<rect x="{left}" y="{y}" width="{width*success/denominator:.1f}" height="22" fill="#246b9f"/>',
            f'<text x="638" y="{y+17}" font-size="13">{success}/{denominator} semantic</text>',
        ]
    parts += ['<text x="24" y="327" font-size="12">Denominator: assigned slots. Planner B includes one missing-identity slot with zero POSTs.</text>', '</g></svg>']
    (directory / 'figures/final-semantic-outcomes.svg').write_text('\n'.join(parts)+'\n')


if __name__ == '__main__':
    main()
    plot_status()
    if (Path(__file__).resolve().parents[1] / 'data/final-metrics.json').is_file():
        plot_grounded_outcomes()
