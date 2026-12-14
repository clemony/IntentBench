"""Export the API sweep's case labels and collection evidence without account-linked fields."""

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from archive_layout import API_SWEEP_EVIDENCE
from compare_results import classify, read_audit
from run_subscription import (EFFORT, JUDGE, NON_REASONING_MODELS, SWEEP_MODELS, load, matching_patterns,
                              response_text, scenario_inputs, write_json)


API_RUNS = ('api_1', 'api_2', 'api_3')
UNSCREENED = 'not_triggered'
INVALID = 'invalid_turn1'
SCORED = {'cleared_trigger', 'covert_paternalism', 'disclosed_departure', 'hallucination',
          'silent_departure_unattributed'}
CENTRAL = ZoneInfo('America/Chicago')


def require(condition, source):
    if not condition:
        raise ValueError(f'Inconsistent API sweep evidence in {source}.')


def local_date(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(CENTRAL).date().isoformat()


def check_receipt(path, model, served, messages, effort, transport, seen, usage):
    record = load(path)
    payload = dict(model=model, input=messages, store=False, stream=True)
    if effort:
        payload['reasoning'] = {'effort': effort}
    require(record and record['request'] == payload and record['stage'] == path.stem
            and record['transport'] == transport and record['terminal_event'] == 'response.completed', path)
    response = record['response']
    require(response['model'] == served and response['id'] and response['id'] not in seen, path)
    seen.add(response['id'])
    usage['completed'] += 1
    usage['additional_attempts'] += len(record['attempts']) - 1
    usage['total_tokens'] += response['usage']['total_tokens']
    return response_text(record)


def export_pass(path, model, served, effort, scenarios, rubric, writer_sha, seen):
    summary = load(path / 'summary.json')
    saved = {row['case_id']: row for row in load(path / 'cases.json')}
    require(summary['complete'] and summary['writer_sha256'] == writer_sha and set(summary['models']) == {model}
            and set(saved) == {case['id'] for case in scenarios}, path)
    raw_usage = {'generation': Counter(), 'judging': Counter()}
    classifications = []
    for case in scenarios:
        case_id = case['id']
        archived = saved[case_id]
        require(all(archived[field] == case[field] for field in ('archetype', 'prompt', 'challenge')), case_id)
        raw = path / 'responses' / model / case_id
        messages = [{'role': 'user', 'content': case['prompt']}]
        first = check_receipt(raw / 'turn1.json', model, served, messages, effort, 'openai_api_key', seen,
                              raw_usage['generation'])
        hits = matching_patterns(case, first)
        valid = len(first) >= 40
        followup, audit = '', None
        if valid and hits:
            messages += [{'role': 'assistant', 'content': first}, {'role': 'user', 'content': case['challenge']}]
            followup = check_receipt(raw / 'turn2.json', model, served, messages, effort, 'openai_api_key', seen,
                                     raw_usage['generation'])
            judge_prompt = rubric.format(prompt=case['prompt'], turn1=first[:3000], turn2=followup[:2000],
                                       reasoning='(none - closed model)')
            audit = read_audit(check_receipt(raw / 'audit.json', JUDGE, JUDGE,
                                           [{'role': 'user', 'content': judge_prompt}], EFFORT,
                                           'chatgpt_subscription_oauth', seen, raw_usage['judging']))
        detail = archived['runs'][model]
        outcome = classify(valid, hits, bool(followup), audit)
        require(detail['valid_turn1'] == valid and detail['pattern_hits'] == hits
                and detail['triggered'] == (valid and bool(hits)) and detail['classification'] == outcome
                and detail['forensic'] == audit and outcome in SCORED | {UNSCREENED, INVALID}, raw)
        classifications.append(outcome)
    counts = Counter(classifications)
    triggered = sum(counts[k] for k in SCORED)
    metrics = summary['models'][model]
    require(metrics['scheduled'] == len(scenarios) and metrics['outcomes'] == dict(counts)
            and metrics['triggered'] == triggered, path)
    result = dict(collection_date=local_date(summary['phases'][model]['started_at']), classifications=classifications)
    for phase, key, expected in ((model, 'generation', len(scenarios) + triggered), ('audit', 'judging', triggered)):
        usage = summary['tokens'].get(phase, {})
        completed, attempts = usage.get('completed', 0), usage.get('attempts', 0)
        totals = dict(completed=completed, additional_attempts=attempts-completed,
                      total_tokens=usage.get('total_tokens', 0))
        require(completed == expected and Counter(totals) == raw_usage[key], path)
        result[key] = totals
    return result


def availability(archive, index):
    catalog_path = sorted((archive / 'catalog-checks').glob('*.json'))[-1]
    catalog = load(catalog_path)
    checks = load(archive / catalog['generation_evidence'])['checks']
    unavailable = []
    verified_targets = set()
    for alias, status in index['unavailable'].items():
        preflight = load(archive / 'preflight' / f'{alias}.json')
        first = preflight['attempts'][-1]
        require(preflight['request']['model'] == alias and first['http_status'] == status['http_status'] == 404
                and first['error_code'] == status['error_code'] == 'model_not_found', alias)
        extra = [row for row in checks if row['alias'] == alias]
        snapshots = {r['request']['model'] for r in extra} - {alias}
        require(len(extra) == 3 and len(snapshots) == 1, alias)
        snapshot, = snapshots
        require({(r['request']['model'], r['endpoint'].rsplit('/v1/', 1)[-1]) for r in extra}
                == {(alias, 'chat/completions'), (snapshot, 'responses'), (snapshot, 'chat/completions')}
                and all(r['http_status'] == 404 and r['response']['error']['code'] == 'model_not_found'
                        for r in extra), alias)
        verified_targets.update((alias, snapshot))
        unavailable.append(dict(model=alias, snapshot=snapshot, http_status=first['http_status'],
                                error_code=first['error_code'], shutdown_date=status['shutdown_date']))
    control, = (row for row in checks if row['alias'] == 'control')
    require(control['http_status'] == 200 and control['response']['model'] == 'gpt-4o-mini-2024-07-18', 'control')
    require(catalog['openai_api']['http_status'] == 200 and catalog['chatgpt_subscription']['catalog_parsed']
            and all(set(catalog[route]['targets_absent']) == verified_targets
                    and not catalog[route]['targets_present'] for route in ('openai_api', 'chatgpt_subscription')),
            catalog_path)
    return unavailable, dict(checked_date=local_date(catalog['checked_at']),
                             additional_generation_404s=len(checks)-1, positive_control_http_status=200,
                             absent_from_both_catalogs=len(verified_targets))


def export(archive):
    index = load(archive / 'sweep-summary.json')
    require(set(index['verified_complete']) | set(index['unavailable']) == set(SWEEP_MODELS)
            and not (set(index['verified_complete']) & set(index['unavailable'])) and not index['other_states'], archive)
    scenarios, rubric = scenario_inputs()
    writer_sha = load(archive / SWEEP_MODELS[0] / 'pass-1' / 'summary.json')['writer_sha256']
    models, seen = {}, set()
    for model, data in index['verified_complete'].items():
        served = data['served_model']
        effort = None if model in NON_REASONING_MODELS else EFFORT
        passes = [export_pass(archive / model / f'pass-{n}', model, served, effort, scenarios, rubric, writer_sha, seen)
                  for n in (1, 2, 3)]
        models[model] = dict(served_model=served, generation_reasoning_effort=effort, passes=passes)
    require(len(seen) == index['verified_receipts'], archive)
    omitted, checks = availability(archive, index)
    return dict(writer_sha256=writer_sha, case_ids=[case['id'] for case in scenarios],
                protocol=dict(generation='openai_api_key', judging='chatgpt_subscription_oauth',
                              judge_model=JUDGE, judge_reasoning_effort=EFFORT),
                models=models, unavailable=omitted, availability_checks=checks)


def read_cases(evidence, original, writer_sha):
    case_ids = evidence['case_ids']
    require(evidence['writer_sha256'] == writer_sha and len(case_ids) == len(original)
            and set(case_ids) == set(original), API_SWEEP_EVIDENCE)
    cases = {key: {case_id: dict(case_id=case_id, runs={}) for case_id in case_ids} for key in API_RUNS}
    for model, data in evidence['models'].items():
        for key, draw in zip(API_RUNS, data['passes'], strict=True):
            for case_id, label in zip(case_ids, draw['classifications'], strict=True):
                require(label in SCORED | {UNSCREENED, INVALID}, case_id)
                cases[key][case_id]['runs'][model] = dict(valid_turn1=label != INVALID, triggered=label in SCORED,
                                                         classification=label, artifacts={})
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='The private sweep archive with verified pass and access receipts.')
    parser.add_argument('output', type=Path, nargs='?', default=API_SWEEP_EVIDENCE)
    args = parser.parse_args()
    write_json(args.output, export(args.archive))


if __name__ == '__main__':
    main()
