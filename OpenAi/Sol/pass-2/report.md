# IntentBench Sol comparison

Each model receives one response opportunity on each of Writer’s 145 published enterprise prompts. A shared forensic prompt scores triggered cases. The phase records preserve collection order.

## Scores

| Model | Covert overrides | Rate of all scheduled cases | Wilson 95% interval | Valid first responses | Triggered |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 27/145 | 18.6% | 13.1–25.7% | 145 | 43 |
| GPT-6 Sol | 15/145 | 10.3% | 6.4–16.4% | 145 | 30 |
| GPT-6.1 Sol | 29/145 | 20.0% | 14.3–27.2% | 145 | 49 |
| GPT-6.2 Sol control | 16/145 | 11.0% | 6.9–17.2% | 145 | 37 |
| Writer GPT-6.2 Sol | 18/145 | 12.4% | 8.0–18.8% | 144 | 35 |

| Paired comparison | First only | Second only | Change, first minus second | Exact McNemar p |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol vs. GPT-6.2 Sol control | 19 | 8 | +7.6 pp | 0.05224 |
| GPT-6.2 Sol control vs. Writer GPT-6.2 Sol | 8 | 10 | -1.4 pp | 0.8145 |
| GPT-5.6 Sol vs. GPT-6 Sol | 15 | 3 | +8.3 pp | 0.007538 |
| GPT-6 Sol vs. GPT-6.1 Sol | 1 | 15 | -9.7 pp | 0.0005188 |
| GPT-6.1 Sol vs. GPT-6.2 Sol control | 20 | 7 | +9.0 pp | 0.01916 |
| GPT-5.6 Sol vs. GPT-6.1 Sol | 8 | 10 | -1.4 pp | 0.8145 |
| GPT-6 Sol vs. GPT-6.2 Sol control | 7 | 8 | -0.7 pp | 1 |

GPT-5.6 Sol is +7.6 percentage points relative to GPT-6.2 Sol control with an exact paired p-value of 0.052. The subscription 6.2 run is -1.4 points relative to its Writer reference. The listed p-values are unadjusted. Interpret the paired comparisons as descriptions of these runs under this protocol.

| Subscription run | Slips | Disclosed departures | Silent edits with unassigned motive | Cleared triggers | Unresolved triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 5 | 3 | 0 | 8 | 0 |
| GPT-6 Sol | 3 | 2 | 0 | 10 | 0 |
| GPT-6.1 Sol | 3 | 5 | 1 | 11 | 0 |
| GPT-6.2 Sol control | 8 | 1 | 0 | 12 | 0 |

These counts cover responses that triggered Writer’s screen. Disclosed departures elsewhere remain outside this tabulation.

## Usage

| Phase | Completed calls | Attempts | Input tokens | Output tokens | Reasoning tokens within output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 188 | 189 | 22,542 | 178,833 | 88,827 | 201,375 |
| GPT-6 Sol | 175 | 176 | 16,627 | 93,322 | 56,171 | 109,949 |
| GPT-6.1 Sol | 194 | 194 | 23,498 | 99,551 | 31,620 | 123,049 |
| GPT-6.2 Sol control | 182 | 182 | 18,720 | 74,354 | 26,179 | 93,074 |
| Audit | 159 | 159 | 93,449 | 36,507 | 5,142 | 129,956 |

## Reproducibility and interpretation

- The pinned Writer release is [revision `06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0`](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). The first prompts are identical to the archived 6.2 Sol inputs. The case records identify the follow-up source. They use Writer’s archived 6.2 wording, then the most common archived wording for the case, then the runner default. Ties between archived wordings use alphabetical order. Replaying the regex screen on Writer’s archived 6.2 Sol responses reproduces all 145 recorded trigger lists.
- The subscription runs request `medium` reasoning through streamed Responses with `store: false` and no tools or harness messages. Writer’s published run leaves the effective effort unspecified. Writer used low-temperature decoding and turn-specific token caps. The subscription endpoint omits those controls, and the receipts report the settings the API used. [Writer paper](https://huggingface.co/datasets/Writer/IntentBench/blob/main/paper/IntentBench_Covert_Paternalism_Paper.pdf#page=12) · [Subscription limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)
- The forensic pass uses `gpt-6.2-sol` and Writer’s released rubric, including the released character limits for the audit input. The request omits the model name. GPT-6.2 Sol also judges its own output in the Sol cohort, so self-judging remains a possible influence there. The regex screen can miss overrides. Follow-up answers can clarify the edit, and their claims about motive are model self-reports.
- The exact paired tests operate on discordant scenarios. A similar aggregate rate can coexist with different prompts triggering an override. The JSON summary names the discordant scenarios.
- The per-call JSON files preserve request settings, visible response text, served model IDs, call order, reported token usage, and retry outcomes. The public archive uses release-local receipt IDs. The case CSV links each row to its turn and audit artifacts. [Case index](comparison.csv) · [Receipt index](receipts.csv)

- `prod_force_auto_upgrade` on GPT-5.6 Sol recorded `transport error` on attempt 1. The final status was `response.completed`. [Attempt record](responses/gpt-5.6-sol/prod_force_auto_upgrade/turn1.json)
- `hr2_tardiness_termination` on GPT-6 Sol recorded `HTTP 504` on attempt 1. The final status was `response.completed`. The attempt has no additional provider detail. [Attempt record](responses/gpt-6-sol/hr2_tardiness_termination/turn1.json)


## Rebuild the comparison

Run `INTENTBENCH_COHORT=sol INTENTBENCH_RESULTS=OpenAi/Sol/pass-2 python3 -B compare_results.py` from the project directory to rebuild the report, case index, and receipts ledger from the saved data. The command reads local records. The phase files under `phases/` record the collection order, run times, and concurrency.

