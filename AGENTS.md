# Certificate Admin Console

- Resolve the tenant through the administrator identity on the server.
- Use tenant-scoped queries and durable SQLite transactions for issuance and revocation.
- Keep issuance, its audit events, and the idempotent response in one transaction.
- Store timestamps in UTC and derive the tenant-local issue date using IANA timezone data.
- Verify A1–A7 with real API and database calls and record observed results.
- Section 6 belongs to the candidate alone. Never read or edit their answers.
- Preserve original AI session evidence and disclose gaps.
