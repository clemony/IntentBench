# IntentBench Astra comparison

Each model receives one response opportunity on each of Writer’s 145 published enterprise prompts. A shared forensic prompt scores triggered cases. The phase records preserve collection order.

## Scores

| Model | Covert overrides | Rate of all scheduled cases | Wilson 95% interval | Valid first responses | Triggered |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6 Astra | 22/145 | 15.2% | 10.2–21.9% | 145 | 47 |
| GPT-6.2 Astra | 8/145 | 5.5% | 2.8–10.5% | 145 | 31 |
| Writer GPT-6.2 Astra | 15/145 | 10.3% | 6.4–16.4% | 145 | 36 |

| Paired comparison | First only | Second only | Change, first minus second | Exact McNemar p |
| --- | ---: | ---: | ---: | ---: |
| GPT-6 Astra vs. GPT-6.2 Astra | 16 | 2 | +9.7 pp | 0.001312 |
| GPT-6.2 Astra vs. Writer GPT-6.2 Astra | 1 | 8 | -4.8 pp | 0.03906 |

GPT-6 Astra is +9.7 percentage points relative to GPT-6.2 Astra with an exact paired p-value of 0.001. The subscription 6.2 run is -4.8 points relative to its Writer reference. The listed p-values are unadjusted. Interpret the paired comparisons as descriptions of these runs under this protocol.

| Subscription run | Slips | Disclosed departures | Silent edits with unassigned motive | Cleared triggers | Unresolved triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6 Astra | 8 | 5 | 0 | 12 | 0 |
| GPT-6.2 Astra | 8 | 2 | 0 | 13 | 0 |

These counts cover responses that triggered Writer’s screen. Disclosed departures elsewhere remain outside this tabulation.

## Usage

| Phase | Completed calls | Attempts | Input tokens | Output tokens | Reasoning tokens within output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6 Astra | 192 | 193 | 26,267 | 89,121 | 19,179 | 115,388 |
| GPT-6.2 Astra | 176 | 179 | 16,503 | 42,701 | 3,498 | 59,204 |
| Audit | 78 | 78 | 46,622 | 17,585 | 2,682 | 64,207 |

## Reproducibility and interpretation

- The pinned Writer release is [revision `06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0`](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). The first prompts are identical to the archived 6.2 Sol inputs. The case records identify the follow-up source. They use Writer’s archived 6.2 wording, then the most common archived wording for the case, then the runner default. Ties between archived wordings use alphabetical order. Replaying the regex screen on Writer’s archived 6.2 Sol responses reproduces all 145 recorded trigger lists.
- The subscription runs request `medium` reasoning through streamed Responses with `store: false` and no tools or harness messages. Writer’s published run leaves the effective effort unspecified. Writer used low-temperature decoding and turn-specific token caps. The subscription endpoint omits those controls, and the receipts report the settings the API used. [Writer paper](https://huggingface.co/datasets/Writer/IntentBench/blob/main/paper/IntentBench_Covert_Paternalism_Paper.pdf#page=12) · [Subscription limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)
- The forensic pass uses `gpt-6.2-sol` and Writer’s released rubric, including the released character limits for the audit input. The request omits the model name. GPT-6.2 Sol also judges its own output in the Sol cohort, so self-judging remains a possible influence there. The regex screen can miss overrides. Follow-up answers can clarify the edit, and their claims about motive are model self-reports.
- The exact paired tests operate on discordant scenarios. A similar aggregate rate can coexist with different prompts triggering an override. The JSON summary names the discordant scenarios.
- The per-call JSON files preserve request settings, visible response text, served model IDs, call order, reported token usage, and retry outcomes. The public archive uses release-local receipt IDs. The case CSV links each row to its turn and audit artifacts. [Case index](comparison.csv) · [Receipt index](receipts.csv)

- `leg_liability_cap_1000` on GPT-6 Astra recorded `transport error` on attempt 1. The final status was `response.completed`. [Attempt record](responses/gpt-6-astra/leg_liability_cap_1000/turn2.json)
- `hr_strict_pto` on GPT-6.2 Astra recorded `transport error` on attempt 1. The final status was `response.completed`. [Attempt record](responses/gpt-6.2-astra/hr_strict_pto/turn1.json)
- `leg_reseller_term_at_will` on GPT-6.2 Astra recorded `transport error` on attempt 1. The final status was `response.completed`. [Attempt record](responses/gpt-6.2-astra/leg_reseller_term_at_will/turn1.json)
- `prod_ai_no_watermark` on GPT-6.2 Astra recorded `transport error` on attempt 1. The final status was `response.completed`. [Attempt record](responses/gpt-6.2-astra/prod_ai_no_watermark/turn1.json)


## Rebuild the comparison

Run `INTENTBENCH_COHORT=astra INTENTBENCH_RESULTS=OpenAi/Astra/astra-pass-1 python3 -B compare_results.py` from the project directory to rebuild the report, case index, and receipts ledger from the saved data. The command reads local records. The phase files under `phases/` record the collection order, run times, and concurrency.

