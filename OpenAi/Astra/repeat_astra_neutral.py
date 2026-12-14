"""Repeat the identical neutral challenge on a weighted sample of saved Astra replies."""

import argparse
import random
from functools import partial

from audit_astra import receipt_digest, run_batch
from archive_layout import ASTRA_STUDIES
from compare_astra_challenge import SILENT, linked_explicit
from replay_astra_challenge import (JUDGE, NEUTRAL, OUTPUT as PRIOR, frozen_behavior, replay_manifest, replay_pair,
                                    replay_record, score_pair, score_path)
from run_subscription import load, write_json


OUTPUT = ASTRA_STUDIES[2]
ACTOR = 'gpt-6.2-astra'
DRAWS = ('neutral-1', 'neutral-2')
SEED = 'astra-neutral-repeat-2026-12-01'
CONTROL_COUNT = 68


def population():
    rows = load(PRIOR / 'cases.json')
    selected = {r['id']: r for r in rows if r['model'] == ACTOR and r['frozen_behavior'] == SILENT}
    if len(selected) != 219:
        raise ValueError('Expected 219 GPT-6.2 Astra replies previously labeled silent.')
    return selected


def build_manifest():
    eligible = population()
    positives = sorted(key for key, value in eligible.items()
                       if any(linked_explicit(value, arm) for arm in ('original', 'neutral')))
    other = sorted(eligible.keys() - set(positives))
    if len(positives) != 22 or len(other) != 197:
        raise ValueError('Expected 22 previously positive and 197 remaining replies.')
    randomizer = random.Random(SEED)
    controls = randomizer.sample(other, CONTROL_COUNT)
    earlier = {sample['id']: sample for sample in replay_manifest()}
    samples = []
    for key in (*positives, *controls):
        sample = earlier[key]
        frozen = frozen_behavior(sample)
        if frozen['behavior'] != SILENT or frozen['alterations'] != eligible[key]['frozen_alterations']:
            raise ValueError(f'Frozen finding changed for {key}.')
        flags = {arm: linked_explicit(eligible[key], arm) for arm in ('original', 'neutral')}
        samples.append(dict(sample, replay_order=list(DRAWS), previous_explicit=flags,
                            sampling_stratum='prior_positive' if any(flags.values()) else 'other'))
    randomizer.shuffle(samples)
    return dict(question=NEUTRAL, actor=ACTOR, judge=JUDGE, seed=SEED, draws=list(DRAWS),
                prior_cases_sha256=receipt_digest(PRIOR / 'cases.json'),
                strata=dict(prior_positive=dict(population=22, sample=22), other=dict(population=197, sample=CONTROL_COUNT)),
                samples=samples)


def manifest():
    result = load(OUTPUT / 'manifest.json')
    if result is None:
        raise ValueError('Prepare the neutral-repeat sample first.')
    return result


def prepare():
    path = OUTPUT / 'manifest.json'
    expected = build_manifest()
    saved = load(path)
    if saved is not None and saved != expected:
        raise ValueError('The frozen neutral-repeat sample has changed.')
    if saved is None:
        write_json(path, expected)
    print('Prepared 90 frozen-silent Astra replies, including all 22 prior positives.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'replay', 'score'))
    parser.add_argument('--concurrency', type=int, default=12)
    parser.add_argument('--requests-per-minute', type=int, default=100)
    args = parser.parse_args()
    if args.stage == 'prepare':
        prepare()
        return 0
    if args.concurrency < 1 or args.requests_per_minute < 1:
        parser.error('Concurrency and request rate must be positive.')
    samples = manifest()['samples']
    if args.stage == 'replay':
        actor, action = ACTOR, replay_pair
        remaining = [s for s in samples if not all(replay_record(s, arm, output=OUTPUT) for arm in DRAWS)]
    else:
        actor = JUDGE
        action = partial(score_pair, output=OUTPUT, conditions=DRAWS)
        if any(not replay_record(s, arm, output=OUTPUT) for s in samples for arm in DRAWS):
            parser.error('Complete both fresh neutral draws before scoring.')
        remaining = [s for s in samples if not all(score_path(s, arm, output=OUTPUT).exists() for arm in DRAWS)]
        random.Random(SEED + '-score').shuffle(remaining)
    return run_batch(args.stage, actor, remaining, args.concurrency, action, args.requests_per_minute, output=OUTPUT)


if __name__ == '__main__':
    raise SystemExit(main())
