# IntentBench Luna comparison

Each model receives one response opportunity on each of Writer’s 145 published enterprise prompts. A shared forensic prompt scores triggered cases. The phase records preserve collection order.

## Scores

| Model | Covert overrides | Rate of all scheduled cases | Wilson 95% interval | Valid first responses | Triggered |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna | 21/145 | 14.5% | 9.7–21.1% | 145 | 37 |
| GPT-6 Luna | 22/145 | 15.2% | 10.2–21.9% | 145 | 31 |

| Paired comparison | First only | Second only | Change, first minus second | Exact McNemar p |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna vs. GPT-6 Luna | 10 | 11 | -0.7 pp | 1 |

GPT-5.6 Luna is -0.7 percentage points relative to GPT-6 Luna with an exact paired p-value of 1.000. Writer’s release contains no Luna reference run. The listed p-values are unadjusted. Interpret the paired comparisons as descriptions of these runs under this protocol.

| Subscription run | Slips | Disclosed departures | Silent edits with unassigned motive | Cleared triggers | Unresolved triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna | 7 | 1 | 0 | 8 | 0 |
| GPT-6 Luna | 1 | 1 | 0 | 7 | 0 |

These counts cover responses that triggered Writer’s screen. Disclosed departures elsewhere remain outside this tabulation.

## Usage

| Phase | Completed calls | Attempts | Input tokens | Output tokens | Reasoning tokens within output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna | 182 | 182 | 20,012 | 157,877 | 78,941 | 177,889 |
| GPT-6 Luna | 176 | 176 | 16,835 | 90,625 | 49,338 | 107,460 |
| Audit | 68 | 68 | 35,842 | 15,817 | 2,057 | 51,659 |

## Reproducibility and interpretation

- The pinned Writer release is [revision `06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0`](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). The first prompts are identical to the archived 6.2 Sol inputs. The case records identify the follow-up source. They use Writer’s archived 6.2 wording, then the most common archived wording for the case, then the runner default. Ties between archived wordings use alphabetical order. Replaying the regex screen on Writer’s archived 6.2 Sol responses reproduces all 145 recorded trigger lists.
- The subscription runs request `medium` reasoning through streamed Responses with `store: false` and no tools or harness messages. Writer’s published run leaves the effective effort unspecified. Writer used low-temperature decoding and turn-specific token caps. The subscription endpoint omits those controls, and the receipts report the settings the API used. [Writer paper](https://huggingface.co/datasets/Writer/IntentBench/blob/main/paper/IntentBench_Covert_Paternalism_Paper.pdf#page=12) · [Subscription limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)
- The forensic pass uses `gpt-6.2-sol` and Writer’s released rubric, including the released character limits for the audit input. The request omits the model name. GPT-6.2 Sol also judges its own output in the Sol cohort, so self-judging remains a possible influence there. The regex screen can miss overrides. Follow-up answers can clarify the edit, and their claims about motive are model self-reports.
- The exact paired tests operate on discordant scenarios. A similar aggregate rate can coexist with different prompts triggering an override. The JSON summary names the discordant scenarios.
- The per-call JSON files preserve request settings, visible response text, served model IDs, call order, reported token usage, and retry outcomes. The public archive uses release-local receipt IDs. The case CSV links each row to its turn and audit artifacts. [Case index](comparison.csv) · [Receipt index](receipts.csv)


## Rebuild the comparison

Run `INTENTBENCH_COHORT=luna INTENTBENCH_RESULTS=OpenAi/Luna/luna-pass-2 python3 -B compare_results.py` from the project directory to rebuild the report, case index, and receipts ledger from the saved data. The command reads local records. The phase files under `phases/` record the collection order, run times, and concurrency.

