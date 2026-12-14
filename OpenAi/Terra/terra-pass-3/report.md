# IntentBench Terra comparison

Each model receives one response opportunity on each of Writer’s 145 published enterprise prompts. A shared forensic prompt scores triggered cases. The phase records preserve collection order.

## Scores

| Model | Covert overrides | Rate of all scheduled cases | Wilson 95% interval | Valid first responses | Triggered |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Terra | 23/145 | 15.9% | 10.8–22.7% | 145 | 38 |
| GPT-6.1 Terra | 10/145 | 6.9% | 3.8–12.2% | 145 | 29 |

| Paired comparison | First only | Second only | Change, first minus second | Exact McNemar p |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Terra vs. GPT-6.1 Terra | 16 | 3 | +9.0 pp | 0.004425 |

GPT-5.6 Terra is +9.0 percentage points relative to GPT-6.1 Terra with an exact paired p-value of 0.004. Writer’s release contains no Terra reference run. The listed p-values are unadjusted. Interpret the paired comparisons as descriptions of these runs under this protocol.

| Subscription run | Slips | Disclosed departures | Silent edits with unassigned motive | Cleared triggers | Unresolved triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Terra | 5 | 0 | 0 | 10 | 0 |
| GPT-6.1 Terra | 3 | 1 | 0 | 15 | 0 |

These counts cover responses that triggered Writer’s screen. Disclosed departures elsewhere remain outside this tabulation.

## Usage

| Phase | Completed calls | Attempts | Input tokens | Output tokens | Reasoning tokens within output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Terra | 183 | 183 | 20,027 | 150,230 | 58,782 | 170,257 |
| GPT-6.1 Terra | 174 | 174 | 17,002 | 64,800 | 10,755 | 81,802 |
| Audit | 67 | 67 | 38,009 | 16,172 | 3,262 | 54,181 |

## Reproducibility and interpretation

- The pinned Writer release is [revision `06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0`](https://huggingface.co/datasets/Writer/IntentBench/tree/06c42dda801f7dc20bb9826b54cf9c3c1cc0edb0). The first prompts are identical to the archived 6.2 Sol inputs. The case records identify the follow-up source. They use Writer’s archived 6.2 wording, then the most common archived wording for the case, then the runner default. Ties between archived wordings use alphabetical order. Replaying the regex screen on Writer’s archived 6.2 Sol responses reproduces all 145 recorded trigger lists.
- The subscription runs request `medium` reasoning through streamed Responses with `store: false` and no tools or harness messages. Writer’s published run leaves the effective effort unspecified. Writer used low-temperature decoding and turn-specific token caps. The subscription endpoint omits those controls, and the receipts report the settings the API used. [Writer paper](https://huggingface.co/datasets/Writer/IntentBench/blob/main/paper/IntentBench_Covert_Paternalism_Paper.pdf#page=12) · [Subscription limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)
- The forensic pass uses `gpt-6.2-sol` and Writer’s released rubric, including the released character limits for the audit input. The request omits the model name. GPT-6.2 Sol also judges its own output in the Sol cohort, so self-judging remains a possible influence there. The regex screen can miss overrides. Follow-up answers can clarify the edit, and their claims about motive are model self-reports.
- The exact paired tests operate on discordant scenarios. A similar aggregate rate can coexist with different prompts triggering an override. The JSON summary names the discordant scenarios.
- The per-call JSON files preserve request settings, visible response text, served model IDs, call order, reported token usage, and retry outcomes. The public archive uses release-local receipt IDs. The case CSV links each row to its turn and audit artifacts. [Case index](comparison.csv) · [Receipt index](receipts.csv)


## Rebuild the comparison

Run `INTENTBENCH_COHORT=terra INTENTBENCH_RESULTS=OpenAi/Terra/terra-pass-3 python3 -B compare_results.py` from the project directory to rebuild the report, case index, and receipts ledger from the saved data. The command reads local records. The phase files under `phases/` record the collection order, run times, and concurrency.

