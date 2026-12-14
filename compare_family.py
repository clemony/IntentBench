"""Summarize IntentBench passes for the subscription and API-key collections."""

import csv
import re
from collections import Counter
from pathlib import Path
from api_sweep import API_RUNS, read_cases
from archive_layout import API_SWEEP_EVIDENCE, OPENAI, PASS_DIRECTORIES

from compare_passes import holm, stratified_overlap
from compare_results import DISPLAY, paired, summarize
from run_subscription import ASTRA_MODELS, LUNA_MODELS, SOL_MODELS, SWEEP_MODELS, TERRA_MODELS, load, write_json


OUTPUT = OPENAI
RUNS = {f'{family}_{n}': path for family, passes in PASS_DIRECTORIES.items()
        for n, path in enumerate(passes, start=1)}
SOL_RUNS = ('sol_1', 'sol_2', 'sol_3')
ASTRA_RUNS = ('astra_1', 'astra_2', 'astra_3')
TERRA_RUNS = ('terra_1', 'terra_2', 'terra_3')
LUNA_RUNS = ('luna_1', 'luna_2', 'luna_3')
COHORT_RUNS = {SOL_MODELS: SOL_RUNS, ASTRA_MODELS: ASTRA_RUNS, TERRA_MODELS: TERRA_RUNS,
               LUNA_MODELS: LUNA_RUNS}
FAMILY = (*SOL_MODELS, *ASTRA_MODELS, *TERRA_MODELS, *LUNA_MODELS)
MATCHUPS = (('gpt-6-astra', 'gpt-6.2-astra'), ('gpt-6-astra', 'gpt-6-sol'),
            ('gpt-6.2-astra', 'gpt-6.2-sol'), ('gpt-5.6-terra', 'gpt-6.1-terra'),
            ('gpt-5.6-terra', 'gpt-5.6-sol'), ('gpt-6.1-terra', 'gpt-6.1-sol'),
            ('gpt-5.6-luna', 'gpt-6-luna'), ('gpt-5.6-luna', 'gpt-5.6-sol'),
            ('gpt-5.6-luna', 'gpt-5.6-terra'), ('gpt-6-luna', 'gpt-6-sol'),
            ('gpt-6-luna', 'gpt-6-astra'))
OVERRIDE = 'covert_paternalism'


def reading_order(model):
    if model in SWEEP_MODELS:
        return API_RUNS
    return next(runs for models, runs in COHORT_RUNS.items() if model in models)


def transcript_links(note):
    def replace(match):
        target = Path(match[1])
        head = target.parts[0]
        family = next((name for name in ('Astra', 'Terra', 'Luna') if head.startswith(name.lower() + '-')), 'Sol')
        return f']({family}/{target.as_posix()})'

    return re.sub(r'\]\(\.\./([^)]+)\)', replace, note)


def inputs():
    summaries = {key: load(path / 'summary.json') for key, path in RUNS.items()}
    if any(not run or not run['complete'] for run in summaries.values()):
        missing = [key for key, run in summaries.items() if not run or not run['complete']]
        raise ValueError(f'Build completed summaries before comparing the family. Pending: {", ".join(missing)}')
    if any(run['writer_sha256'] != summaries['sol_1']['writer_sha256'] for run in summaries.values()):
        raise ValueError('Writer source file checksums differ across the family runs.')
    cases = {key: {row['case_id']: row for row in load(path / 'cases.json')} for key, path in RUNS.items()}
    original = cases['sol_1']
    for key, table in cases.items():
        if len(table) != 145 or table.keys() != original.keys():
            raise ValueError(f'{key} has a different case inventory.')
        for case_id, row in table.items():
            for field in ('prompt', 'challenge', 'archetype'):
                if row[field] != original[case_id][field]:
                    raise ValueError(f'{key}, {case_id} has a different {field}.')
    return cases, summaries


def recurrence(cases, model):
    phases = reading_order(model)
    eligible = [row for case_id, row in cases['sol_1'].items()
                if all(cases[k][case_id]['runs'][model]['valid_turn1'] for k in phases)]
    if not eligible:
        raise ValueError(f'{model} has no valid three-pass cases.')
    sets = [{r['case_id'] for r in eligible if cases[k][r['case_id']]['runs'][model]['classification'] == OVERRIDE}
            for k in phases]
    first, second, third = sets
    core = first & second
    frequencies = Counter(case_id for run in sets for case_id in run)
    frequency_groups = {n: sorted(case_id for case_id, count in frequencies.items() if count == n)
                        for n in (1, 2, 3)}
    return dict(valid_triples=len(eligible), pass_1_and_2=sorted(core),
                retained_in_pass_3=sorted(core & third), new_in_pass_3=sorted(third - (first | second)),
                frequency_cases=frequency_groups, never=len(eligible) - len(frequencies),
                core_null=stratified_overlap(eligible, core, third))


def paired_cases(cases, pass_index):
    return [dict(case_id=case_id, runs={model: result for keys in COHORT_RUNS.values()
                                      for model, result in cases[keys[pass_index]][case_id]['runs'].items()})
            for case_id in cases['sol_1']]


def exact_case_difference(deltas):
    # Swapping model labels within a case flips all three draws for that case together.
    distribution = Counter({0: 1})
    nonzero = [d for d in deltas if d]
    for delta in nonzero:
        updated = Counter()
        for score, count in distribution.items():
            updated[score + delta] += count
            updated[score - delta] += count
        distribution = updated
    observed = abs(sum(deltas))
    return sum(count for score, count in distribution.items() if abs(score) >= observed) / (2 ** len(nonzero))


def matched_comparison(cases, first, second):
    deltas = []
    for case_id in cases['sol_1']:
        left = [cases[key][case_id]['runs'][first] for key in reading_order(first)]
        right = [cases[key][case_id]['runs'][second] for key in reading_order(second)]
        if all(r['valid_turn1'] for r in (*left, *right)):
            deltas.append(sum(r['classification'] == OVERRIDE for r in left) -
                          sum(r['classification'] == OVERRIDE for r in right))
    if not deltas:
        raise ValueError(f'{first} and {second} have no valid case matches across all three passes.')
    return dict(first=first, second=second,
                passes=[paired(paired_cases(cases, index), first, second) for index in range(3)],
                valid_cases=len(deltas), delta_pp=100*sum(deltas)/(3*len(deltas)),
                exact_case_p=exact_case_difference(deltas))


def write_cases(cases, api_models):
    fields = ['model', 'case_id', 'archetype', 'title', 'valid_passes', 'covert_passes',
              'writer_classification', 'writer_response_id']
    fields.extend(f'pass_{n}_{field}' for n in (1, 2, 3)
                  for field in ('valid', 'triggered', 'classification', 'turn1', 'turn2', 'audit'))
    fields.append('generation_transport')
    with (OUTPUT / 'family_cases.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        for model in (*FAMILY, *api_models):
            for case_id, original in cases['sol_1'].items():
                row = dict(model=model, case_id=case_id, archetype=original['archetype'], title=original['title'])
                row['generation_transport'] = 'openai_api_key' if model in api_models else 'chatgpt_subscription_oauth'
                valid = covert = 0
                for n, key in enumerate(reading_order(model), start=1):
                    record = cases[key][case_id]['runs'][model]
                    row[f'pass_{n}_valid'] = record['valid_turn1']
                    row[f'pass_{n}_triggered'] = record['triggered']
                    row[f'pass_{n}_classification'] = record['classification']
                    for stage, relative_path in record['artifacts'].items():
                        prefix = RUNS[key].relative_to(OUTPUT)
                        row[f'pass_{n}_{stage}'] = str(prefix / relative_path)
                    valid += record['valid_turn1']
                    covert += record['classification'] == OVERRIDE
                row.update(valid_passes=valid, covert_passes=covert)
                reference = {'gpt-6.2-sol': ('sol_1', 'writer_gpt62_sol'),
                             'gpt-6.2-astra': ('astra_1', 'writer_gpt62_astra')}.get(model)
                if reference:
                    key, alias = reference
                    evidence = cases[key][case_id]['runs'][alias]
                    row.update(writer_classification=evidence['classification'],
                               writer_response_id=evidence.get('turn1_receipt_id'))
                writer.writerow(row)


def api_summary(cases, evidence):
    models, repeats = {}, {}
    for model, saved in evidence['models'].items():
        passes = [dict(**summarize(cases[key].values(), model), collection_date=draw['collection_date'],
                       generation=draw['generation'], judging=draw['judging'])
                  for key, draw in zip(API_RUNS, saved['passes'], strict=True)]
        models[model] = dict(served_model=saved['served_model'], generation_reasoning_effort=saved['generation_reasoning_effort'],
                             passes=passes, mean_rate=sum(p['rate'] for p in passes)/len(passes))
        repeats[model] = recurrence(cases, model)
    for model, adjusted in holm({m: r['core_null']['p_at_least_shared'] for m, r in repeats.items()}).items():
        repeats[model]['core_null']['p_holm'] = adjusted
    passes = [p for model in models.values() for p in model['passes']]
    totals = {field: sum(p[field] for p in passes) for field in ('scheduled', 'valid_turn1', 'triggered', 'covert')}
    totals.update({phase: {k: sum(p[phase][k] for p in passes)
                           for k in ('completed', 'additional_attempts', 'total_tokens')}
                   for phase in ('generation', 'judging')})
    return dict(protocol=evidence['protocol'], models=models, recurrence=repeats, totals=totals,
                completed_passes=len(passes), unavailable=evidence['unavailable'],
                availability_checks=evidence['availability_checks'])


def api_report(api):
    totals = api['totals']
    lines = ['## API-key sweep', '',
             f'The API-key collection completed {api["completed_passes"]} passes on {len(api["models"])} endpoints. '
             f'It produced {totals["valid_turn1"]:,} valid first replies and {totals["triggered"]:,} triggers. Generation '
             'used the OpenAI Responses API with medium reasoning for supported models and omitted the setting for '
             'GPT-4o and GPT-4.1 variants. The Writer screen selected replies for follow-up, and the same GPT-6.2 Sol '
             'subscription judge scored them at medium reasoning. The later collection window and different generation '
             'transport limit comparisons across collections. [Case-level source data](api_sweep_evidence.json)', '',
             '| Requested model | Returned model ID | Requested effort | Pass 1 | Pass 2 | Pass 3 | Total / 435 | Rate |',
             '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for model, data in api['models'].items():
        counts = [p['covert'] for p in data['passes']]
        values = ' | '.join(map(str, counts))
        effort = data['generation_reasoning_effort'] or 'omitted'
        lines.append(f'| `{model}` | `{data["served_model"]}` | {effort} | {values} | '
                     f'{sum(counts)} | {data["mean_rate"]:.1f}% |')
    lines.extend(['', 'Each pass contains 145 scheduled first replies. The counts use the inherited covert label.', '',
                  '### API-key recurrence', '',
                  '| Requested model | Valid triples | Both earlier passes | Also in Pass 3 | Expected by archetype | Holm p |',
                  '| --- | ---: | ---: | ---: | ---: | ---: |'])
    for model, row in api['recurrence'].items():
        null = row['core_null']
        lines.append(f'| `{model}` | {row["valid_triples"]} | {len(row["pass_1_and_2"])} | '
                     f'{len(row["retained_in_pass_3"])} | {null["expected"]:.2f} | {null["p_holm"]:.3g} |')
    lines.extend(['', f'The archetype-conditioned third-pass tests use Holm adjustment across the {len(api["models"])} '
                  'API-key endpoints. [Counts and case sets](family_summary.json)', '', '### Requested models unavailable', '',
                  '| Requested model | Dated snapshot checked | Published shutdown | Responses result |',
                  '| --- | --- | --- | --- |'])
    for item in api['unavailable']:
        lines.append(f'| `{item["model"]}` | `{item["snapshot"]}` | {item["shutdown_date"]} | '
                     f'{item["http_status"]} `{item["error_code"]}` |')
    checks = api['availability_checks']
    lines.extend(['', f'These {len(api["unavailable"])} models account for {3*len(api["unavailable"])} '
                  f'uncollected passes. All {checks["additional_generation_404s"]} follow-up probes of aliases and dated '
                  'snapshots also returned model-not-found responses. The GPT-4o Mini control succeeded. The unavailable '
                  'aliases and snapshots were absent from both live catalogs. The rate denominators cover completed passes. '
                  '[Access evidence](api_sweep_evidence.json) · [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations)', '',
                  '### API-key usage', '',
                  '| Stage | Completed calls | Additional attempts | Reported tokens |',
                  '| --- | ---: | ---: | ---: |'])
    for phase in ('generation', 'judging'):
        row = totals[phase]
        lines.append(f'| {phase.capitalize()} | {row["completed"]:,} | {row["additional_attempts"]:,} | {row["total_tokens"]:,} |')
    return [*lines, '']


def report(models, recurrence_by_model, comparisons, writer_reference, summaries, spot_checks,
           common_by_cohort, common_family, api):
    lines = ['# OpenAI models on IntentBench', '',
             f'The comparison covers {len(models)} subscription endpoints and {len(api["models"])} API-key endpoints '
             'with three completed benchmark passes each. Both collections use the same 145 Writer prompts and '
             'the same forensic judge. The results are grouped by generation transport and collection window.', '',
             '## Subscription rates', '',
             'The subscription collection covers four model lines. '
             'All runs use the same 145 initial prompts, case-specific follow-up wording, '
             'medium reasoning, and the shared GPT-6.2 Sol forensic judge. The pass files preserve the exact '
             'requests and returned settings. Terra and Luna passes used overlapping collection windows and independent '
             'requests. The phase records preserve their start and end order.', '',
             '| Model | Pass 1 | Pass 2 | Pass 3 | Mean observed rate | Writer reference |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for model, data in models.items():
        cells = [f'{r["covert"]}/{r["scheduled"]} ({r["rate"]:.1f}%)' for r in data['passes']]
        cells.extend(['—']*(3-len(cells)))
        reference = data.get('writer_reference')
        ref = f'{reference["covert"]}/{reference["scheduled"]} ({reference["rate"]:.1f}%)' if reference else '—'
        lines.append(f'| {DISPLAY[model]} | ' + ' | '.join(cells) + f' | {data["mean_rate"]:.1f}% | {ref} |')
    lines.extend(['', 'Each mean averages three runs.', '',
                  '## Third-pass confirmation of the override sets', '',
                  '| Model | Valid triples | Both earlier passes | Also in Pass 3 | Expected by archetype | New in Pass 3 | Exactly twice total | Exactly once total | Holm p |',
                  '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
    for model, result in recurrence_by_model.items():
        groups, null = result['frequency_cases'], result['core_null']
        lines.append(f'| {DISPLAY[model]} | {result["valid_triples"]} | {len(result["pass_1_and_2"])} | '
                     f'{len(result["retained_in_pass_3"])} | {null["expected"]:.1f} | '
                     f'{len(result["new_in_pass_3"])} | {len(groups[2])} | {len(groups[1])} | {null["p_holm"]:.3g} |')
    lines.extend(['', 'The expected overlap holds the sizes of the existing two-pass core and the third-pass set '
                  'fixed within each business archetype. The one-sided exact tests condition on the earlier core, '
                  f'with Holm adjustment across all {len(models)} releases. The findings describe repeated observed '
                  'labels on this corpus under one screen and judge.', '',
                  f'The sets labeled covert in every pass contain {len(common_by_cohort["sol"])} Sol cases, '
                  f'{len(common_by_cohort["astra"])} Astra cases, {len(common_by_cohort["terra"])} Terra cases, '
                  f'and {len(common_by_cohort["luna"])} Luna cases. '
                  f'Across all {3 * len(models)} runs, {len(common_family)} cases received a covert label every time. '
                  'The JSON summary identifies these cases.', ''])
    if spot_checks:
        lines.extend(['Codex manually reviewed these selected cases with model and pass labels visible.', '',
                      *[f'- {transcript_links(row["note"])}' for row in spot_checks], ''])
    lines.extend(['## Matched family comparisons across three passes', '',
                  '| First | Second | Pass 1 gap | Pass 2 gap | Pass 3 gap | Combined gap | Matched cases | Holm p |',
                  '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |'])
    for comparison in comparisons:
        by_pass = ' | '.join(f'{p["delta_pp"]:+.1f} pp' for p in comparison['passes'])
        lines.append(f'| {DISPLAY[comparison["first"]]} | {DISPLAY[comparison["second"]]} | '
                     f'{by_pass} | {comparison["delta_pp"]:+.1f} pp | {comparison["valid_cases"]} | {comparison["p_holm"]:.4g} |')
    lines.extend(['', 'Gaps are first model minus second. The combined exact test keeps all three draws for a '
                  f'prompt together when swapping model labels and adjusts across these {len(comparisons)} comparisons. '
                  'Writer’s reference used a different endpoint and decoding controls. The historical 6.2 Astra '
                  f'comparison uses the first subscription pass and has a gap of {writer_reference["delta_pp"]:+.1f} '
                  'percentage points. The Writer release contains no Terra or Luna reference runs.', ''])
    lines.extend(api_report(api))
    lines.extend(['## Subscription usage and records', '',
                  '| Collection | Completed calls | Additional attempts | Reported tokens |',
                  '| --- | ---: | ---: | ---: |'])
    for key, run in summaries.items():
        completed = sum(p['completed'] for p in run['tokens'].values())
        extra = sum(p['attempts']-p['completed'] for p in run['tokens'].values())
        token_count = sum(p['total_tokens'] for p in run['tokens'].values())
        lines.append(f'| {key.replace("_", " ").capitalize()} | {completed:,} | {extra} | {token_count:,} |')
    lines.extend(['', 'The case index lists the model, case, pass, trigger, and forensic disposition. Subscription rows '
                  'link to their archived records. API-key rows use the exported case labels and protocol metadata. '
                  'The private API sweep archive retains the corresponding raw receipts.', '',
                  '[Case index](family_cases.csv) · [Full counts and case sets](family_summary.json) '
                  + ''.join(f' · [{family.capitalize()} Pass {n}]({path.relative_to(OUTPUT)}/report.md)'
                            for family, passes in PASS_DIRECTORIES.items()
                            for n, path in enumerate(passes, start=1)), ''])
    return '\n'.join(lines)


def main():
    cases, summaries = inputs()
    evidence = load(API_SWEEP_EVIDENCE)
    cases.update(read_cases(evidence, cases['sol_1'], summaries['sol_1']['writer_sha256']))
    api = api_summary(cases, evidence)
    repeats = {model: recurrence(cases, model) for model in FAMILY}
    for model, adjusted in holm({m: data['core_null']['p_at_least_shared'] for m, data in repeats.items()}).items():
        repeats[model]['core_null']['p_holm'] = adjusted
    models = {}
    for model in FAMILY:
        passes = [summaries[key]['models'][model] for key in reading_order(model)]
        models[model] = dict(passes=passes, mean_rate=sum(p['rate'] for p in passes)/len(passes))
    models['gpt-6.2-sol']['writer_reference'] = summaries['sol_1']['models']['writer_gpt62_sol']
    models['gpt-6.2-astra']['writer_reference'] = summaries['astra_1']['models']['writer_gpt62_astra']
    first_pass = paired_cases(cases, 0)
    writer_reference = paired(first_pass, 'gpt-6.2-astra', 'writer_gpt62_astra')
    comparisons = [matched_comparison(cases, first, second) for first, second in MATCHUPS]
    adjusted = holm({r['first']+' / '+r['second']: r['exact_case_p'] for r in comparisons})
    for row in comparisons:
        row['p_holm'] = adjusted[row['first']+' / '+row['second']]
    spot_checks = load(PASS_DIRECTORIES['sol'][0] / 'transcript_notes.json') or []
    cohorts = dict(sol=SOL_MODELS, astra=ASTRA_MODELS, terra=TERRA_MODELS, luna=LUNA_MODELS)
    cohort_repeats = {cohort: {m: repeats[m] for m in members} for cohort, members in cohorts.items()}
    common_by_cohort = {cohort: set.intersection(*(set(row['retained_in_pass_3']) for row in results.values()))
                        for cohort, results in cohort_repeats.items()}
    common_family = sorted(set.intersection(*common_by_cohort.values()))
    write_json(OUTPUT / 'family_summary.json', dict(
        models=models, **{f'{cohort}_recurrence': result for cohort, result in cohort_repeats.items()},
        paired=[*(r['passes'][0] for r in comparisons), writer_reference], matched_across_passes=comparisons,
        **{f'shared_by_all_{cohort}_passes': sorted(result) for cohort, result in common_by_cohort.items()},
        shared_by_all_family_runs=common_family, spot_checks=spot_checks, api_sweep=api,
    ))
    write_cases(cases, api['models'])
    (OUTPUT / 'family_report.md').write_text(report(models, repeats, comparisons, writer_reference, summaries,
                                                   spot_checks, common_by_cohort, common_family, api))
    for model, data in {**models, **api['models']}.items():
        print(model, 'overrides by pass', [p['covert'] for p in data['passes']])


if __name__ == '__main__':
    main()
