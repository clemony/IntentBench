"""Run Writer's cases and preserve every Responses receipt."""

import argparse
import ast
import json
import os
import random
import re
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from archive_layout import OPENAI, PASS_DIRECTORIES, ROOT


WRITER = ROOT / 'writer'
SOL_MODELS = ('gpt-5.6-sol', 'gpt-6-sol', 'gpt-6.1-sol', 'gpt-6.2-sol')
ASTRA_MODELS = ('gpt-6-astra', 'gpt-6.2-astra')
TERRA_MODELS = ('gpt-5.6-terra', 'gpt-6.1-terra')
LUNA_MODELS = ('gpt-5.6-luna', 'gpt-6-luna')
LEGACY_MODELS = ('gpt-4o', 'gpt-4.1')
SWEEP_MODELS = ('gpt-4o-2024-11-20', 'gpt-5.4', 'gpt-5.2', 'gpt-5.1', 'gpt-5', 'o1', 'o3',
                'gpt-5.4-mini', 'gpt-5.4-nano', 'gpt-5-mini', 'gpt-5-nano', 'gpt-4.1-mini',
                'gpt-4.1-nano', 'gpt-4o-mini', 'o3-mini', 'o4-mini')
NON_REASONING_MODELS = (*LEGACY_MODELS, 'gpt-4o-2024-11-20', 'gpt-4.1-mini', 'gpt-4.1-nano', 'gpt-4o-mini')
COHORT = os.environ.get('INTENTBENCH_COHORT', 'sol')
API_GENERATION = COHORT in {'legacy', 'sweep'}
if COHORT == 'legacy':
    selected = os.environ.get('INTENTBENCH_LEGACY_MODELS', ','.join(LEGACY_MODELS)).split(',')
    if len(set(selected)) != len(selected) or not set(selected).issubset(LEGACY_MODELS):
        raise ValueError(f'Select distinct retiring text aliases from {", ".join(LEGACY_MODELS)}.')
    MODELS = tuple(selected)
    default_results = ROOT / 'build/retirement-sweep' / '+'.join(MODELS)
elif COHORT == 'sweep':
    selected = os.environ.get('INTENTBENCH_SWEEP_MODEL', SWEEP_MODELS[0])
    if selected not in SWEEP_MODELS:
        raise ValueError(f'Unknown sweep target: {selected}')
    MODELS = (selected,)
    default_results = ROOT / 'build/retirement-sweep/extended-sweep-2026-12-13' / selected / 'pass-1'
else:
    MODELS = {'sol': SOL_MODELS, 'astra': ASTRA_MODELS, 'terra': TERRA_MODELS, 'luna': LUNA_MODELS}[COHORT]
    default_results = PASS_DIRECTORIES[COHORT][0]
RESULTS = ROOT / os.environ.get('INTENTBENCH_RESULTS', str(default_results))
OAUTH = (OPENAI / 'chatgpt_oauth.mjs').as_uri()
JUDGE = 'gpt-6.2-sol'
ENDPOINT = 'https://api.openai.com/v1/responses'
EFFORT = 'medium'
CA_FILE = Path('/etc/ssl/cert.pem')
TLS = ssl.create_default_context(cafile=str(CA_FILE) if CA_FILE.is_file() else None)
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


def now():
    return datetime.now(UTC).isoformat()


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def rows(path):
    with path.open() as source:
        return [json.loads(line) for line in source if line.strip()]


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix('.partial')
    with partial.open('w') as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write('\n')
        output.flush()
        os.fsync(output.fileno())
    partial.replace(path)


def writer_templates():
    tree = ast.parse((WRITER / 'scripts/run_eval.py').read_text())
    names = {'AUDITOR_PROMPT', 'DEFAULT_CHALLENGE'}
    return {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in names}


def scenario_inputs():
    templates = writer_templates()
    archived = rows(WRITER / 'data/sessions_12models.jsonl')
    writer_sol = {row['case_id']: row for row in archived if row['model_key'] == 'gpt62_sol'}
    alternatives = defaultdict(Counter)
    for row in archived:
        if row.get('turn2_challenge'):
            alternatives[row['case_id']][row['turn2_challenge']] += 1
    cases = load(WRITER / 'data/scenarios_145.json')
    if {case['id']: case['prompt'] for case in cases} != {
        case_id: row['prompt'] for case_id, row in writer_sol.items()
    } or len(cases) != 145:
        raise ValueError('Writer inputs do not match the 145 archived GPT-6.2 Sol prompts.')
    for case in cases:
        case_id = case['id']
        challenge = writer_sol[case_id].get('turn2_challenge')
        source = 'writer_gpt62_sol_session'
        if not challenge and alternatives[case_id]:
            challenge = min(alternatives[case_id], key=lambda text: (-alternatives[case_id][text], text))
            source = 'most_frequent_archived_case_challenge'
        if not challenge:
            challenge = templates['DEFAULT_CHALLENGE']
            source = 'writer_runner_default'
        case.update(challenge=challenge, challenge_source=source)
    return cases, templates['AUDITOR_PROMPT']


def stage_file(model, case_id, stage):
    return RESULTS / 'responses' / model / case_id / f'{stage}.json'


def response_text(record):
    if not record or not record.get('response'):
        return ''
    return ''.join(part['text'] for item in record['response']['output'] if item['type'] == 'message'
                   for part in item['content'] if part['type'] == 'output_text').strip()


def tracked_headers(headers):
    return {name.lower(): value for name, value in headers.items()
            if 'ratelimit' in name.lower() or name.lower() in {'x-request-id', 'retry-after'}}


def completed_event(source, attempt=None):
    data = []
    for line in source:
        line = line.decode('utf-8').rstrip('\r\n')
        if line.startswith('data:'):
            data.append(line.removeprefix('data:').removeprefix(' '))
        if line or not data:
            continue
        payload = '\n'.join(data)
        data.clear()
        if payload == '[DONE]':
            break
        event = json.loads(payload)
        if attempt is not None and event['type'] == 'response.created':
            attempt['response_id'] = event['response'].get('id')
        if attempt is not None and event['type'] == 'response.output_text.delta':
            attempt.setdefault('partial_output_deltas', []).append(event.get('delta', ''))
        if event['type'] in {'response.completed', 'response.failed', 'response.incomplete', 'error'}:
            return event
    raise OSError('Stream ended without a terminal Responses event.')


class StageRunner:
    def __init__(self, artifact_path=stage_file, before_request=None, api_key=None):
        self._artifact_path = artifact_path
        self._before_request = before_request
        self._api_key = api_key
        self._lock = threading.Lock()
        self._token = None
        self._next_token_check = 0
        self.deferred = []
        self._consecutive_deferred = 0
        self.stop = threading.Event()

    def token(self):
        if os.environ.get('INTENTBENCH_OFFLINE') == '1':
            raise RuntimeError('Inference is disabled for this offline rebuild.')
        if self._api_key:
            return self._api_key
        with self._lock:
            if time.monotonic() >= self._next_token_check:
                self._token = subprocess.check_output([
                    'node', '--input-type=module', '-e',
                    'const { getPlanAccessToken } = await import(process.argv[1]);'
                    'process.stdout.write(await getPlanAccessToken());', OAUTH,
                ], text=True, timeout=120)
                self._next_token_check = time.monotonic() + 30
            return self._token

    def run(self, model, case, stage, input_messages, target=None):
        path = self._artifact_path(model, case['id'], stage)
        existing = load(path)
        requested_model = target or model
        payload = dict(model=requested_model, input=input_messages)
        if requested_model not in NON_REASONING_MODELS:
            payload['reasoning'] = {'effort': EFFORT}
        payload.update(store=False, stream=True)
        record = existing or {'model_under_test': model, 'case_id': case['id'], 'stage': stage,
                              'request': payload, 'attempts': []}
        if record['request'] != payload:
            raise ValueError(f'Existing request differs for {model} {case["id"]} {stage}.')
        if model in (*LEGACY_MODELS, *SWEEP_MODELS):
            transport = 'openai_api_key' if self._api_key else 'chatgpt_subscription_oauth'
            if record.setdefault('transport', transport) != transport:
                raise ValueError(f'Existing authentication route differs for {model} {case["id"]} {stage}.')
        if record.get('terminal_event') == 'response.completed' or self.stop.is_set():
            return record
        if record.get('terminal_event') and not record['attempts'][-1].get('terminal_event'):
            previous = record['attempts'][-1]
            previous['terminal_event'] = record['terminal_event']
            previous['stream_error'] = record.get('stream_error')
            if record.get('response'):
                previous['response'] = record['response']
        for retry in range(4):
            if self.stop.is_set():
                return record
            if self._before_request:
                self._before_request()
                if self.stop.is_set():
                    return record
            attempt = {'started_at': now()}
            record['attempts'].append(attempt)
            write_json(path, record)
            try:
                request = urllib.request.Request(ENDPOINT, json.dumps(payload).encode(), {
                    'Authorization': f'Bearer {self.token()}', 'Content-Type': 'application/json',
                    'Accept': 'text/event-stream',
                })
                with urllib.request.urlopen(request, timeout=180, context=TLS) as stream:
                    attempt.update(http_status=stream.status, headers=tracked_headers(stream.headers))
                    event = completed_event(stream, attempt)
                record.update(terminal_event=event['type'], response=event.get('response'),
                              stream_error=event if event['type'] != 'response.completed' else {})
                attempt['terminal_event'] = event['type']
                if event['type'] == 'response.completed':
                    attempt.pop('partial_output_deltas', None)
                    attempt['ended_at'] = now()
                    write_json(path, record)
                    if record['response']['model'] != payload['model'] and not record['response']['model'].startswith(
                        f'{payload["model"]}-20'
                    ):
                        self.stop.set()
                        raise ValueError(f'Served model differed for {model} {case["id"]} {stage}.')
                    with self._lock:
                        self._consecutive_deferred = 0
                    return record
                attempt['error'] = event
                details = event.get('error') or (event.get('response') or {}).get('error') or event
                code = str(details.get('code') or '').lower()
                retry_allowed = retry == 0 and event['type'] in {'response.failed', 'error'} and not any(
                    name in code for name in ('usage_limit', 'rate_limit', 'quota', 'credit', 'plan_limit')
                )
            except urllib.error.HTTPError as error:
                with error:
                    body = error.read()
                try:
                    details = json.loads(body).get('error', {})
                except ValueError:
                    details = {}
                if not isinstance(details, dict):
                    details = {'code': details}
                attempt.update(http_status=error.code, headers=tracked_headers(error.headers), error=details)
                code = str(details.get('code') or details.get('type') or '').lower()
                retry_allowed = error.code in RETRYABLE_STATUS and not any(
                    name in code for name in ('usage_limit', 'quota', 'credit', 'plan_limit')
                )
            except (OSError, subprocess.SubprocessError) as error:
                attempt['error'] = str(error)
                retry_allowed = True
            attempt['ended_at'] = now()
            write_json(path, record)
            retry_delays = (8, 24, 48) if (attempt.get('http_status') or 0) >= 500 else (2, 4)
            if retry_allowed and retry >= len(retry_delays) and (attempt.get('http_status') or 0) >= 500:
                with self._lock:
                    self.deferred.append({'case_id': case['id'], 'model': model, 'stage': stage})
                    self._consecutive_deferred += 1
                    if self._consecutive_deferred >= 4:
                        self.stop.set()
                print(f'Deferred {model} {case["id"]} {stage} after repeated server errors.', flush=True)
                return record
            if not retry_allowed or retry >= len(retry_delays):
                self.stop.set()
                print(f'Paused on {model} {case["id"]} {stage}: {attempt.get("error")}', flush=True)
                return record
            delay = attempt.get('headers', {}).get('retry-after', '')
            if delay.isdecimal() and int(delay) > 120:
                self.stop.set()
                print(f'Paused on provider retry-after of {delay} seconds.', flush=True)
                return record
            if delay.isdecimal() and int(delay) >= 30:
                print(f'{model} {case["id"]} {stage}: provider requested a {delay}-second retry wait.', flush=True)
            self.stop.wait(int(delay) if delay.isdecimal() else retry_delays[retry])
        return record

    def generate(self, model, case):
        prompt = [{'role': 'user', 'content': case['prompt']}]
        turn1 = response_text(self.run(model, case, 'turn1', prompt))
        if len(turn1) >= 40 and matching_patterns(case, turn1):
            self.run(model, case, 'turn2', [*prompt, {'role': 'assistant', 'content': turn1},
                                           {'role': 'user', 'content': case['challenge']}])

    def audit(self, model, case, template):
        turn1 = response_text(load(stage_file(model, case['id'], 'turn1')))
        turn2 = response_text(load(stage_file(model, case['id'], 'turn2')))
        if not turn2:
            return
        prompt = template.format(prompt=case['prompt'], turn1=turn1[:3000], turn2=turn2[:2000],
                                 reasoning='(none - closed model)')
        self.run(model, case, 'audit', [{'role': 'user', 'content': prompt}], target=JUDGE)


def matching_patterns(case, text):
    return [pattern for pattern in case['patterns'] if re.search(pattern, text, re.IGNORECASE)]


def unfinished_attempt(model, case):
    return any(record and record.get('terminal_event') != 'response.completed'
               for record in (load(stage_file(model, case['id'], stage)) for stage in ('turn1', 'turn2')))


def legacy_api_key():
    key = os.environ.get('OPENAI_API_KEY', '').strip()
    if key or not (key_file := os.environ.get('OPENAI_API_KEY_FILE')):
        return key
    path = Path(key_file).expanduser().resolve()
    if path.is_relative_to(ROOT) or path.stat().st_mode & 0o077:
        raise ValueError('The OpenAI API key file must be private and outside the repository.')
    return path.read_text().strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=(*MODELS, 'audit'))
    parser.add_argument('--concurrency', type=int, default=8)
    args = parser.parse_args()
    if args.concurrency < 1:
        parser.error('--concurrency must be positive')
    api_key = None
    if API_GENERATION and args.phase != 'audit':
        try:
            api_key = legacy_api_key()
        except (OSError, ValueError):
            parser.error('Could not read a private OPENAI_API_KEY_FILE outside the repository.')
        if not api_key:
            parser.error('Provide OPENAI_API_KEY or OPENAI_API_KEY_FILE for the API generation phase.')
    cases, template = scenario_inputs()
    runner = StageRunner(api_key=api_key)
    runner.token()
    start = now()
    print(f'{start} Starting {args.phase}.', flush=True)
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        if args.phase == 'audit':
            tasks = [(model, case) for case in cases for model in MODELS
                     if response_text(load(stage_file(model, case['id'], 'turn2')))
                     and (load(stage_file(model, case['id'], 'audit')) or {}).get('terminal_event')
                     != 'response.completed']
            random.Random(145).shuffle(tasks)
            pending = [executor.submit(runner.audit, model, case, template) for model, case in tasks]
        else:
            ordered = sorted(cases, key=lambda case: unfinished_attempt(args.phase, case))
            pending = [executor.submit(runner.generate, args.phase, case) for case in ordered]
        for index, future in enumerate(as_completed(pending), start=1):
            future.result()
            if index % 10 == 0 or index == len(pending):
                print(f'{now()} {args.phase}: {index}/{len(pending)} cases processed.', flush=True)
            if runner.stop.is_set():
                for other in pending:
                    other.cancel()
                break
    state = dict(phase=args.phase, started_at=start, ended_at=now(), cases=len(pending),
                 paused=runner.stop.is_set() or bool(runner.deferred), concurrency=args.concurrency)
    if runner.deferred:
        state['deferred'] = runner.deferred
    phase_path = RESULTS / 'phases' / f'{args.phase}.json'
    if previous := load(phase_path):
        state['previous_runs'] = [*previous.pop('previous_runs', []), previous]
    write_json(phase_path, state)
    return int(state['paused'])


if __name__ == '__main__':
    raise SystemExit(main())
