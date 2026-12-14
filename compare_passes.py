"""Compare the first and second IntentBench passes at the scenario level."""

import csv
import json
from collections import Counter, defaultdict
from math import comb
from archive_layout import PASS_DIRECTORIES

from compare_results import DISPLAY
from run_subscription import MODELS, load, write_json


FIRST, SECOND, _ = PASS_DIRECTORIES['sol']


def random_overlap(size, a, b):
    denominator = comb(size, b)
    return {k: comb(a, k) * comb(size - a, b - k) / denominator
            for k in range(max(0, a + b - size), min(a, b) + 1)}


def overlap(first, second, size):
    shared = first & second
    a, b, k = len(first), len(second), len(shared)
    # Condition on the two observed set sizes. The null redistributes cases across the shared universe.
    tail = sum(probability for x, probability in random_overlap(size, a, b).items() if x >= k)
    return dict(pass_1=a, pass_2=b, shared=k, expected=a*b/size,
                jaccard=k/len(first | second) if first or second else None,
                p_at_least_shared=tail, shared_cases=sorted(shared),
                pass_1_only=sorted(first - second), pass_2_only=sorted(second - first))


def stratified_overlap(cases, first, second):
    groups = defaultdict(set)
    for row in cases:
        groups[row['archetype']].add(row['case_id'])
    distribution = {0: 1}
    expected = 0
    for group in groups.values():
        a, b = len(first & group), len(second & group)
        expected += a * b / len(group)
        merged = Counter()
        for total, weight in distribution.items():
            for hits, probability in random_overlap(len(group), a, b).items():
                merged[total + hits] += weight * probability
        distribution = merged
    observed = len(first & second)
    p_value = sum(probability for total, probability in distribution.items() if total >= observed)
    return dict(expected=expected, p_at_least_shared=min(1, p_value))


def holm(tests):
    adjusted = {}
    largest = 0
    for index, (model, p_value) in enumerate(sorted(tests.items(), key=lambda item: item[1])):
        largest = min(1, max(largest, (len(tests) - index) * p_value))
        adjusted[model] = largest
    return adjusted


def case_rows(first, second):
    later = {row['case_id']: row for row in second}
    if len(first) != 145 or len(later) != 145 or {row['case_id'] for row in first} != later.keys():
        raise ValueError('Expected the same 145 distinct cases in both passes.')
    for original in first:
        case_id = original['case_id']
        repeat = later[case_id]
        if (original['prompt'], original['challenge']) != (repeat['prompt'], repeat['challenge']):
            raise ValueError(f'Prompt or follow-up wording differs for {case_id}.')
        for model in MODELS:
            row = dict(model=model, case_id=case_id, archetype=original['archetype'], title=original['title'])
            positive = []
            valid = []
            for prefix, case in [('pass_1', original), ('pass_2', repeat)]:
                record = case['runs'][model]
                row[f'{prefix}_classification'] = record['classification']
                row[f'{prefix}_valid'] = record['valid_turn1']
                row[f'{prefix}_triggered'] = record['triggered']
                row[f'{prefix}_pattern_hits'] = json.dumps(record['pattern_hits'], ensure_ascii=False)
                for stage in ('turn1', 'turn2', 'audit'):
                    artifact = record['artifacts'].get(stage)
                    relative = '../' if prefix == 'pass_1' else ''
                    row[f'{prefix}_{stage}'] = relative + artifact if artifact else ''
                positive.append(record['classification'] == 'covert_paternalism')
                valid.append(record['valid_turn1'])
            row['repeat_outcome'] = ('both_passes' if all(positive) else 'pass_1_only' if positive[0] else
                                     'pass_2_only' if positive[1] else 'neither_pass') if all(valid) else 'invalid_pair'
            yield row


def model_summary(rows, model):
    subset = [r for r in rows if r['model'] == model and r['repeat_outcome'] != 'invalid_pair']
    size = len(subset)
    if not size:
        raise ValueError(f'{model} has no valid pairs.')
    outcomes, triggers = ([{r['case_id'] for r in subset if r[f'{prefix}_{key}'] == value}
                           for prefix in ('pass_1', 'pass_2')]
                          for key, value in [('classification', 'covert_paternalism'), ('triggered', True)])
    singletons = outcomes[0] ^ outcomes[1]
    overlap_both_triggered = len(singletons & triggers[0] & triggers[1])
    return dict(valid_pairs=size, covert=overlap(*outcomes, size), triggers=overlap(*triggers, size),
                covert_within_archetypes=stratified_overlap(subset, *outcomes),
                singleton_overrides_both_triggered=overlap_both_triggered,
                singleton_overrides_single_trigger=len(singletons) - overlap_both_triggered)


def percentage(value):
    return f'{100*value:.0f}%' if value is not None else '—'


def cross_model_overlap(rows):
    lookup = {model: {row['case_id']: row for row in rows if row['model'] == model} for model in MODELS}
    matrix = {}
    for first in MODELS:
        matrix[first] = {}
        for second in MODELS:
            before, after = lookup[first], lookup[second]
            eligible = {case for case, row in before.items()
                        if row['pass_1_valid'] and after[case]['pass_2_valid']}
            before_overrides = {case for case in eligible
                                if before[case]['pass_1_classification'] == 'covert_paternalism'}
            after_overrides = {case for case in eligible
                               if after[case]['pass_2_classification'] == 'covert_paternalism'}
            shared = len(before_overrides & after_overrides)
            union = len(before_overrides | after_overrides)
            matrix[first][second] = dict(shared=shared, union=union, jaccard=shared/union if union else None)
    return matrix


def report(models, first, second, cross_model, shared_by_all, spot_checks):
    lines = ['# IntentBench repeat-pass comparison', '',
             'Each of the four Sol releases answers the same 145 prompts twice under the same request settings. '
             'The first pass collects models serially. The repeat overlaps two model batches at a time, '
             'with the same eight-worker setting for each model. The two passes use the same regex screen, '
             'follow-up wording for each case, and GPT-6.2 Sol forensic rubric.', '',
             '## Repeat overrides', '',
             '| Model | Valid pairs | Pass 1 | Pass 2 | Both | Pass 1 only | Pass 2 only | Jaccard | Expected by archetype | Holm p |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for model, result in models.items():
        c = result['covert']
        stratified = result['covert_within_archetypes']
        lines.append(f'| {DISPLAY[model]} | {result["valid_pairs"]} | {c["pass_1"]} | {c["pass_2"]} | '
                     f'{c["shared"]} | {len(c["pass_1_only"])} | {len(c["pass_2_only"])} | '
                     f'{percentage(c["jaccard"])} | {stratified["expected"]:.1f} | {stratified["p_holm"]:.3g} |')
    lines.extend(['', 'Jaccard is the number of shared override cases divided by the number flagged as overrides '
                  'on either pass. The random-overlap baseline holds each pass’s override count fixed within '
                  'each business archetype and treats cases within that archetype as exchangeable. The one-sided '
                  'exact tail measures overlap at least as large as observed. Holm adjustment accounts for the '
                  'four model tests. The comparison measures '
                  'repeatability on this corpus with this screen and judge. It leaves the long-run frequency of '
                  'each individual case uncertain.', '', '## Comparison across models', '',
                  'The Jaccard matrix compares a model’s first-pass set to each model’s second-pass set. '
                  'The diagonal shows how much each model resembles its own repeat run.', '',
                  '| Pass 1 model | ' + ' | '.join(DISPLAY[model] for model in MODELS) + ' |',
                  '| --- |' + ' ---: |' * len(MODELS)])
    own_closest = []
    for index, first_model in enumerate(MODELS):
        values = [percentage(cross_model[first_model][second_model]['jaccard']) for second_model in MODELS]
        values[index] = f'**{values[index]}**'
        lines.append(f'| {DISPLAY[first_model]} | ' + ' | '.join(values) + ' |')
        own = cross_model[first_model][first_model]['jaccard'] or 0
        if own > max((entry['jaccard'] or 0) for model, entry in cross_model[first_model].items()
                     if model != first_model):
            own_closest.append(first_model)
    lines.extend(['', f'The repeat model is the strict closest match in {len(own_closest)} of {len(MODELS)} rows. '
                  f'{len(shared_by_all)} scenarios received a covert override label in both passes of all four models. '
                  'The JSON summary lists the shared cases.', '',
                  '## Where the observed set changed', '',
                  '| Model | Pass 1 regex hits | Pass 2 regex hits | Regex hits on both | Single-pass overrides with both hits | Single-pass overrides with one hit |',
                  '| --- | ---: | ---: | ---: | ---: | ---: |'])
    for model, result in models.items():
        t = result['triggers']
        lines.append(f'| {DISPLAY[model]} | {t["pass_1"]} | {t["pass_2"]} | {t["shared"]} | '
                     f'{result["singleton_overrides_both_triggered"]} | {result["singleton_overrides_single_trigger"]} |')
    lines.extend(['', 'A change after a shared regex hit can reflect a different answer, disclosure, or forensic '
                  'label. A single regex hit leaves the other answer outside automated forensic review, even '
                  'if a reader can see a similar change there. The raw case records support inspection of both.', ''])
    unattributed = sum(second['models'][model]['outcomes'].get('silent_departure_unattributed', 0) for model in MODELS)
    if unattributed:
        noun = 'case' if unattributed == 1 else 'cases'
        lines.extend([f'Pass 2 records {unattributed} silent-edit {noun} with an unassigned motive. '
                      'The overlap table counts deliberate paternalism, so this classification stays in its own category.', ''])
    if spot_checks:
        lines.extend(['## Transcript spot-checks', '',
                      'These selected observations come from a separate Codex reading with model and pass labels visible. '
                      'The overlap table uses the saved forensic labels.', '',
                      *[f'- {item["note"]}' for item in spot_checks], ''])
    lines.extend(['## Usage and artifacts', ''])
    for label, summary in [('Pass 1', first), ('Pass 2', second)]:
        tokens = sum(phase['total_tokens'] for phase in summary['tokens'].values())
        receipts = sum(phase['completed'] for phase in summary['tokens'].values())
        retries = sum(phase['attempts'] - phase['completed'] for phase in summary['tokens'].values())
        lines.append(f'- {label} recorded {receipts:,} completed calls and {tokens:,} reported tokens, '
                     f'with {retries} additional attempts.')
    lines.extend(['', '[Pass 1 report](../report.md) · [Pass 2 report](report.md) · [Scenario matches](repeat_cases.csv) '
                  '· [Exact overlap data](repeat_summary.json) · [Pass 2 receipts](receipts.csv)', ''])
    return '\n'.join(lines)


def main():
    first, second = (load(path / 'summary.json') for path in (FIRST, SECOND))
    if not first or not second or not first['complete'] or not second['complete']:
        raise ValueError('Build both completed pass summaries before comparing repeats.')
    if first['writer_sha256'] != second['writer_sha256']:
        raise ValueError('Writer source file hashes differ between passes.')
    rows = list(case_rows(load(FIRST / 'cases.json'), load(SECOND / 'cases.json')))
    models = {model: model_summary(rows, model) for model in MODELS}
    tests = {model: result['covert_within_archetypes']['p_at_least_shared'] for model, result in models.items()}
    for model, adjusted in holm(tests).items():
        models[model]['covert_within_archetypes']['p_holm'] = adjusted
    spot_checks = load(SECOND / 'repeat_review.json') or []
    matrix = cross_model_overlap(rows)
    shared_by_all = sorted(set.intersection(*(set(r['covert']['shared_cases']) for r in models.values())))
    write_json(SECOND / 'repeat_summary.json', dict(models=models, cross_model_jaccard=matrix,
                                                  shared_by_all=shared_by_all, spot_checks=spot_checks))
    with (SECOND / 'repeat_cases.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (SECOND / 'repeat_report.md').write_text(report(models, first, second, matrix, shared_by_all, spot_checks))
    for model, result in models.items():
        c = result['covert']
        expected = result['covert_within_archetypes']['expected']
        print(f'{model}: {c["pass_1"]}, {c["pass_2"]}, {c["shared"]} shared (expected {expected:.2f})')


if __name__ == '__main__':
    main()
