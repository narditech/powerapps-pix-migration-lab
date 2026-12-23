# Dataverse / SharePoint schema

Rule: **operational data** may live in Microsoft 365; **money truth** may
not. Accounts, payments, idempotency keys and the outbox live in the
engineered service's database (Azure SQL in production).

## SharePoint list: `PixAuditLog` (pilot-grade)

| Column | Type | Notes |
|---|---|---|
| Title | Single line text | Payment id |
| EventType | Choice | `pix.payment.committed` |
| Payer / Payee | Single line text | Slugs, not personal data |
| Amount | Single line text | String amount — never a float column |
| IdempotencyKey | Single line text | Correlation with API logs |
| Published | Yes/No | Outbox publication state |
| Created | Date/time | System column |

Good enough for a pilot audit trail and for the Log screen. Delegation
limits apply: filter server-side, keep the list small, archive monthly.

## Dataverse table: `pix_audit_event` (production-grade)

Same fields as typed columns, plus: `pix_payment_id` (text, alternate
key), `pix_status` (choice), `pix_attempts` (whole number),
`pix_last_error` (multiline text). Security roles: app users read,
flow/service principal writes, nobody deletes. Enable auditing.

Choose Dataverse when the app portfolio grows (security roles, ALM
solutions, capacity planning); choose SharePoint when the pilot must cost
zero premium licensing. Either way, this table is a *projection* of API
events — if it disagrees with the API, the API wins.

## Migration tracking list (portfolio level)

One row per legacy application: name, owner, bucket
(retire/native/hybrid/stay), wave, status, licensing estimate, cutover
date. This is the Phase 0 deliverable made visible to management, and it
belongs in SharePoint/Dataverse precisely because it is operational data.
