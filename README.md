# IntentBench replication — public release

This project repeats Writer’s IntentBench on OpenAI model releases using ChatGPT subscription OAuth and the Responses API. Each pass uses the same 145 first-turn prompts, deterministic keyword screen, case-specific follow-up, and GPT-6.2 Sol forensic judge at medium reasoning.

## Results

- [Integrated research manuscript for editorial and methodological review](manuscript/intentbench-extension.md)
- [Model comparison across the subscription and API-key collections](OpenAi/family_report.md)
- [Combined case index](OpenAi/family_cases.csv)
- [Machine-readable counts and recurring cases](OpenAi/family_summary.json)
- [API-key sweep case labels, served model IDs, and access evidence](OpenAi/api_sweep_evidence.json)
- [Astra blind audit](OpenAi/Astra/astra-blind-audit/report.md), [wording replay](OpenAi/Astra/astra-challenge-replay/report.md), and [neutral repeat](OpenAi/Astra/astra-neutral-repeat/report.md)

The combined case index links to sanitized subscription receipts and includes the API-key case classifications. The subscription records preserve the visible requests and replies, model settings, token counts, and retry outcomes. Receipt IDs and event order use release-local labels. The API-key sweep contributes a verified case-level export. [Public archive and redactions](PUBLICATION_AUDIT.md)

## Rebuild offline

From the repository root, run this command with Python 3.11 or newer.

```bash
python3 -B rebuild.py
```

The command rebuilds Writer’s reference statistics, the twelve subscription pass reports and indexes, the Sol repeat analysis, the combined family comparison, and the three Astra studies. The family comparison includes the 24 API-key passes and the eight unavailable model IDs using the checked-in evidence export. It creates three SVG figures under `build/reproduction/figures/` and mirrors the report layout under `build/reproduction/OpenAi/`. It uses the Python standard library and blocks network access and child process execution inside the analysis steps.

The build directory links back to this checkout’s released inputs. The frozen Astra JSON uses historical path strings. The scripts resolve those strings through the archive layout, and the rebuilt CSVs use the current repository-relative paths.

## Run a pass

For new inference runs, use Python 3.11 or newer and Node.js 20 or newer. Run `node OpenAi/chatgpt_oauth.mjs login` to connect a ChatGPT subscription, then `node OpenAi/chatgpt_oauth.mjs models` to see which model IDs the subscription serves.

Set `INTENTBENCH_COHORT` to `sol`, `astra`, `terra`, or `luna` and `INTENTBENCH_RESULTS` to a new directory under the ignored `build/` folder. Run each model as a separate phase, then run the shared audit and build the report. New inference receipts contain account-linked metadata. The runner reuses completed requests from disk when you rerun a phase with the same path.

```bash
export INTENTBENCH_COHORT=astra
export INTENTBENCH_RESULTS=build/astra-new-run
python3 -B run_subscription.py gpt-6-astra --concurrency 4
python3 -B run_subscription.py gpt-6.2-astra --concurrency 4
python3 -B run_subscription.py audit --concurrency 4
python3 -B compare_results.py
```

### GPT‑4o and GPT‑4.1 retirement runs

The legacy cohort uses an OpenAI API key for generation and subscription OAuth for the GPT‑6.2 Sol forensic judge. Both generation models omit the reasoning setting. The default results directory is the ignored `build/retirement-sweep/gpt-4o+gpt-4.1/`. Make the API key available as `OPENAI_API_KEY` or point `OPENAI_API_KEY_FILE` to a private file outside the repository.

```bash
export INTENTBENCH_COHORT=legacy
python3 -B run_subscription.py gpt-4o --concurrency 4
python3 -B run_subscription.py gpt-4.1 --concurrency 4
python3 -B run_subscription.py audit --concurrency 4
python3 -B compare_results.py
```

Use `INTENTBENCH_LEGACY_MODELS=gpt-4o` for a GPT‑4o-only run with its own default results directory. Keep raw receipts private and record the exact served model IDs. [OpenAI API deprecations](https://developers.openai.com/api/docs/deprecations)

The `sweep` cohort runs one API generation model per directory. Set `INTENTBENCH_SWEEP_MODEL` to the exact model ID and `INTENTBENCH_RESULTS` to a distinct directory for each pass. Run the model, then `audit`, then `compare_results.py` as above. The judge requests medium reasoning throughout. Generation requests medium reasoning on reasoning models and omits the setting for GPT‑4o and GPT‑4.1 variants. The pass report records the exact model returned by the API.

## Source

**IntentBench — Covert Paternalistic Instruction Overrides** is by **Writer** and licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The `writer/` directory preserves the files used here from the [pinned upstream release](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). See [Attribution](ATTRIBUTION.md) for the source and adaptations.
