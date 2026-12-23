# Power Automate flow blueprint

## Flow: `PixPaymentCommitted-Notify`

Purpose: human-facing side effects of a committed payment — notify,
audit, and (in a real portfolio) route approvals. The flow never moves
money and never decides whether a payment is valid.

**Trigger options, in order of preference:**

1. Service Bus queue trigger on `pix.payment.committed` (premium
   connector) — true event-driven, matches the outbox design.
2. Scheduled poll of `GET /api/outbox/` every minute (standard
   connectors only) — pilot-grade, honest about latency.

**Steps:**

1. Parse the event JSON (payment id, payer, payee, amount string,
   idempotency key).
2. Create audit row in SharePoint `PixAuditLog` / Dataverse
   `pix_audit_event`, keyed by payment id so a redelivered event updates
   instead of duplicating (idempotency again, at the flow layer).
3. Post a Teams message to the operations channel:
   "Pix committed: alice → bob R$ 12.34 (payment …)".
4. On failure: retry policy with exponential backoff, then dead-letter
   notification to the app owner; never silently drop.

**Design notes:**

- At-least-once delivery is assumed everywhere; every step is safe to
  run twice. That is the same exactly-once *effect* discipline as the
  API, applied to workflow.
- Approval flows (e.g. payments above a threshold need a manager) belong
  here, **before** calling the API — Power Automate approvals + the
  custom connector, with the idempotency key created at approval time.
- Keep flows in the same solution as the app for ALM; connection
  references, not hard-coded connections.
