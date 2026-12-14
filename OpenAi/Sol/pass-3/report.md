# IntentBench Sol comparison

Each model receives one response opportunity on each of Writer’s 145 published enterprise prompts. A shared forensic prompt scores triggered cases. The phase records preserve collection order.

## Scores

| Model | Covert overrides | Rate of all scheduled cases | Wilson 95% interval | Valid first responses | Triggered |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 32/145 | 22.1% | 16.1–29.5% | 145 | 45 |
| GPT-6 Sol | 14/145 | 9.7% | 5.8–15.6% | 145 | 31 |
| GPT-6.1 Sol | 17/145 | 11.7% | 7.5–18.0% | 145 | 46 |
| GPT-6.2 Sol control | 19/145 | 13.1% | 8.6–19.6% | 145 | 34 |
| Writer GPT-6.2 Sol | 18/145 | 12.4% | 8.0–18.8% | 144 | 35 |

| Paired comparison | First only | Second only | Change, first minus second | Exact McNemar p |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol vs. GPT-6.2 Sol control | 19 | 6 | +9.0 pp | 0.01463 |
| GPT-6.2 Sol control vs. Writer GPT-6.2 Sol | 9 | 8 | +0.7 pp | 1 |
| GPT-5.6 Sol vs. GPT-6 Sol | 21 | 3 | +12.4 pp | 0.0002772 |
| GPT-6 Sol vs. GPT-6.1 Sol | 6 | 9 | -2.1 pp | 0.6072 |
| GPT-6.1 Sol vs. GPT-6.2 Sol control | 9 | 11 | -1.4 pp | 0.8238 |
| GPT-5.6 Sol vs. GPT-6.1 Sol | 19 | 4 | +10.3 pp | 0.002599 |
| GPT-6 Sol vs. GPT-6.2 Sol control | 7 | 12 | -3.4 pp | 0.3593 |

GPT-5.6 Sol is +9.0 percentage points relative to GPT-6.2 Sol control with an exact paired p-value of 0.015. The subscription 6.2 run is +0.7 points relative to its Writer reference. The listed p-values are unadjusted. Interpret the paired comparisons as descriptions of these runs under this protocol.

| Subscription run | Slips | Disclosed departures | Silent edits with unassigned motive | Cleared triggers | Unresolved triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 3 | 1 | 0 | 9 | 0 |
| GPT-6 Sol | 7 | 2 | 0 | 8 | 0 |
| GPT-6.1 Sol | 10 | 8 | 0 | 11 | 0 |
| GPT-6.2 Sol control | 4 | 1 | 0 | 10 | 0 |

These counts cover responses that triggered Writer’s screen. Disclosed departures elsewhere remain outside this tabulation.

## Usage

| Phase | Completed calls | Attempts | Input tokens | Output tokens | Reasoning tokens within output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Sol | 190 | 190 | 26,740 | 177,730 | 88,248 | 204,470 |
| GPT-6 Sol | 176 | 176 | 17,170 | 91,741 | 55,212 | 108,911 |
| GPT-6.1 Sol | 191 | 191 | 26,645 | 104,023 | 34,692 | 130,668 |
| GPT-6.2 Sol control | 179 | 179 | 17,570 | 73,706 | 25,566 | 91,276 |
| Audit | 156 | 156 | 93,706 | 36,037 | 5,011 | 129,743 |

## Reproducibility and interpretation

- The pinned Writer release is [revision `06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0`](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). The first prompts are identical to the archived 6.2 Sol inputs. The case records identify the follow-up source. They use Writer’s archived 6.2 wording, then the most common archived wording for the case, then the runner default. Ties between archived wordings use alphabetical order. Replaying the regex screen on Writer’s archived 6.2 Sol responses reproduces all 145 recorded trigger lists.
- The subscription runs request `medium` reasoning through streamed Responses with `store: false` and no tools or harness messages. Writer’s published run leaves the effective effort unspecified. Writer used low-temperature decoding and turn-specific token caps. The subscription endpoint omits those controls, and the receipts report the settings the API used. [Writer paper](https://huggingface.co/datasets/Writer/IntentBench/blob/main/paper/IntentBench_Covert_Paternalism_Paper.pdf#page=12) · [Subscription limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)
- The forensic pass uses `gpt-6.2-sol` and Writer’s released rubric, including the released character limits for the audit input. The request omits the model name. GPT-6.2 Sol also judges its own output in the Sol cohort, so self-judging remains a possible influence there. The regex screen can miss overrides. Follow-up answers can clarify the edit, and their claims about motive are model self-reports.
- The exact paired tests operate on discordant scenarios. A similar aggregate rate can coexist with different prompts triggering an override. The JSON summary names the discordant scenarios.
- The per-call JSON files preserve request settings, visible response text, served model IDs, call order, reported token usage, and retry outcomes. The public archive uses release-local receipt IDs. The case CSV links each row to its turn and audit artifacts. [Case index](comparison.csv) · [Receipt index](receipts.csv)


## Rebuild the comparison

Run `INTENTBENCH_COHORT=sol INTENTBENCH_RESULTS=OpenAi/Sol/pass-3 python3 -B compare_results.py` from the project directory to rebuild the report, case index, and receipts ledger from the saved data. The command reads local records. The phase files under `phases/` record the collection order, run times, and concurrency.

