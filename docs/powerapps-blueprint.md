# Power Apps canvas app blueprint

Four screens, mirroring the React front-end of `pix-django-lab` so the
migration story is visible screen by screen. This is a build blueprint,
not an exported `.msapp` — see `honest-limits.md`.

## App-level

- **Data sources:** custom connector `PixPayments` (see
  `connector/openapi.yaml`); SharePoint list `PixAuditLog` (read-only in
  the app).
- **OnStart:** load accounts into a collection; initialize
  `varIntentionKey` empty; set theme variables.
- **Identity:** `User().Email` shown in the header; payer authorization is
  enforced by the API from the Entra ID token, never trusted from the app.

## Screen: Bank

- Gallery of accounts from `PixPayments.GetAccounts()` — name, balance
  (text, formatted from the string amount), currency.
- Total-in-system label: sum of balances, with the caption
  "Conserved: debit = credit, always."
- Recent payments gallery from `PixPayments.ListPayments()`.
- Button **Reset demo** (visible only in dev environment) calling
  `PixPayments.ResetDemo()`.

## Screen: Alice (payer)

- Balance label, amount text input (string, never numeric float),
  description input.
- **Idempotency-Key label** showing `varIntentionKey` and intention
  counter — visible on purpose, as in the React lab.
- **Send Pix** button: calls `PixPayments.SendPixPayment` with the
  `Idempotency-Key` header; on success shows payment id and whether the
  response was a replay; on error shows the API error code/message
  (e.g. insufficient funds) without clearing the intention.
- **Send again — same key** button: resubmits the identical request to
  demonstrate replay.
- **New payment intention** button: generates a fresh key
  (`GUID()` in Power Fx) and clears the form.

## Screen: Bob (payee)

- Balance label and incoming payments gallery, refreshed on a timer
  (2 s, matching the React polling) or on screen visible.

## Screen: Log / Outbox

- Gallery over the audit list / `PixPayments.GetOutbox()`: event type,
  payment id, published flag, attempts, last error.
- This screen is the observability story: every committed payment has an
  outbox event; nothing moves without its event.

## Build notes

- Keep all money math out of Power Fx. The app displays strings returned
  by the API; it does not add, subtract or round balances.
- Handle connector errors explicitly with `IfError` and surface the API's
  error code — silent failure in a payment UI is a defect, not polish.
- Responsive layout: phone form factor first (internal users), tablet
  second. No custom PCF components in v1; prove the pattern first.
