"""Draw deterministic SVG figures from the rebuilt aggregate statistics."""

from html import escape

from archive_layout import ASTRA_STUDIES, OPENAI, ROOT
from compare_results import DISPLAY
from run_subscription import load


def bar_figure(path, title, subtitle, rows, maximum, step):
    width, left, right = 920, 325, 850
    top, row_height = 116, 34
    bottom = top + len(rows) * row_height
    height = bottom + 76
    scale = (right - left) / maximum
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
           f'<title id="title">{escape(title)}</title><desc id="desc">{escape(subtitle)}</desc>',
           '<metadata>Benchmark source: Writer, IntentBench. '
           'https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0 '
           'Licensed under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. '
           'Figure generated from the replication statistics.</metadata>',
           f'<rect width="{width}" height="{height}" fill="#fff"/>',
           '<g font-family="system-ui, sans-serif" fill="#142733">']

    def label(x, y, value, size=15, anchor='start', bold=False):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                   f'font-weight="{700 if bold else 400}">{escape(value)}</text>')

    label(28, 38, title, 24, bold=True)
    label(28, 65, subtitle, 14)
    for tick in range(0, maximum + 1, step):
        x = left + tick * scale
        svg.append(f'<path d="M{x:g} {top-18}V{bottom}" stroke="#d8e1e6"/>')
        label(x, bottom + 22, f'{tick}%', 13, anchor='middle')
    for index, (name, value, color) in enumerate(rows):
        y = top + index * row_height
        if value is None:
            label(left - 12, y + 5, name, 14, anchor='end', bold=True)
            continue
        label(left - 12, y + 5, name, anchor='end')
        span = value * scale
        svg.append(f'<rect x="{left}" y="{y-9}" width="{span:.2f}" height="18" fill="{color}"/>')
        label(left + span + 8, y + 5, f'{value:.1f}%', 13)
    label(28, height - 18, 'Benchmark source: Writer, IntentBench (CC BY 4.0).', 13)
    svg.extend(['</g>', '</svg>'])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(svg) + '\n', encoding='utf-8')


def main():
    figures = ROOT / 'figures'
    family = load(OPENAI / 'family_summary.json')
    colors = {'sol': '#22577a', 'astra': '#87473d', 'terra': '#61508d', 'luna': '#217360'}
    subscription = [(DISPLAY[model], value['mean_rate'], colors[model.rsplit('-', 1)[1]])
                    for model, value in family['models'].items()]
    api = [('GPT-4o (November 2024)' if model == 'gpt-4o-2024-11-20' else f'GPT-{model.removeprefix("gpt-")}',
            value['mean_rate'], '#49616d') for model, value in family['api_sweep']['models'].items()]
    rows = [('Subscription OAuth generation', None, None), *sorted(subscription, key=lambda row: -row[1]),
            ('OpenAI API-key generation', None, None), *sorted(api, key=lambda row: -row[1])]
    bar_figure(figures / 'family-rates.svg', 'Detected covert-label rates by endpoint',
               'Each endpoint has 435 scheduled replies across three passes. Rates use the inherited screen and audit.',
               rows, 25, 5)

    blind, replay, repeat = (load(path / 'summary.json') for path in ASTRA_STUDIES)
    audit_rows = []
    for group, models in blind['scoring'].items():
        scorer = DISPLAY[group].removesuffix(' control')
        for model, data in models.items():
            total = data['total']
            color = colors['astra'] if model == 'gpt-6-astra' else colors['sol']
            audit_rows.append((f'{DISPLAY[model]} · {scorer} judge',
                               100 * total['behaviors']['silent_implementation'] / total['replies'], color))
    bar_figure(figures / 'astra-blind-audit.svg', 'Silent implementation in the Astra blind audit',
               'Turn 1 alone. Each model and judge combination covers 435 replies.', audit_rows, 60, 10)

    a = replay['primary']['acknowledges']
    rows = [('Explicit change acknowledged · original', 100 * a['original'] / a['n'], colors['astra']),
            ('Explicit change acknowledged · neutral', 100 * a['neutral'] / a['n'], colors['sol']),
            ('Any motive label changed · both wordings', 100 * repeat['prior']['changed_reply_rate'], colors['astra']),
            ('Any motive label changed · neutral twice', 100 * repeat['weighted']['changed_reply_rate'], colors['sol'])]
    bar_figure(figures / 'astra-follow-ups.svg', 'Astra follow-up wording and repeatability',
               'Acknowledgments cover both Astras. Motive changes cover GPT-6.2 Astra’s frozen silent cases.',
               rows, 80, 20)


if __name__ == '__main__':
    main()
