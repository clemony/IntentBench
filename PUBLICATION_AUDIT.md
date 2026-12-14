# Public archive and redactions

This is the publication snapshot of the IntentBench replication. It starts with a new Git history. Writer’s pinned upstream files are preserved under CC BY 4.0. [Attribution](ATTRIBUTION.md)

| Released evidence | Treatment |
| --- | --- |
| Subscription requests, replies, and judge records | Keep request inputs and settings, visible reply text, returned model IDs, reasoning effort, token counts, and retry outcomes. Replace provider response IDs and derived Astra blind IDs with release-local labels. |
| Account-linked and transport metadata | Exclude account safety identifiers, cache keys, account usage snapshots, request and rate-limit headers, raw transport diagnostics, encrypted response content, and provider message IDs in token attribution. Replace exact request and phase timestamps with event-order ranks. |
| Astra manifests | Preserve the original case assignments, ordering, and neutral-repeat sample. Recompute integrity hashes for the released source files so the offline verifier checks the released records. |
| Later API-key sweep | Publish the verified case labels, serving settings, usage totals, and model-availability outcomes. The private review archive holds the full API-key receipts. |

Run `python3 -B rebuild.py` to reproduce the figures and tables from the released evidence. The analysis stages block network access. The public reports use release-local receipt IDs when linking replies and judgments. The private review archive retains the original receipts. The manuscript credits contributions made in private correspondence. [Rebuild instructions](README.md#rebuild-offline)
