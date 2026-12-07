# AI-assisted development decisions

Development session: `01a251a8-ef40-7413-92e5-7f6515f283f4`. Verification results are recorded in [verification.md](verification.md).

| Decision | Rationale and verification | Commit |
| --- | --- | --- |
| Adopted a durable response record and one SQLite writer transaction for bulk issuance. | An in-process cache would lose results on process restart. Tests A2 and A3 exercised concurrent and sequential replay, including changed-payload conflict and unchanged write counts. | `b052bd2` |
| Changed dependency setup after both registries were inaccessible in the initial network-restricted shell. | Registry access was granted for the turn. A later install retrieved project dependencies, after which the real API smoke test and A1–A7 suite ran. The recorded failure concerns the initial setup, with no fabricated candidate correction. | `b052bd2` |
| Used a stored tenant-local calendar date, and a live cursor with batches for CSV. | This keeps list and export date order consistent and avoids loading all CSV rows into Python memory. Tests A5 and A6 checked midnight crossing, exact byte-for-byte order, and a live list request. | `b052bd2` |

During final review the candidate asked to hold feature scope steady and verify the existing workflow. The independent review highlighted transaction rollback under injected failures, concurrent contention with mismatched payloads, and the gap between ASGI export timing and browser download timing. The final recheck reused the acceptance suite and retained these limits without inventing a candidate correction to the earlier implementation.
