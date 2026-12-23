# powerapps-pix-migration-lab

Migrating a legacy payment-style application to Microsoft 365 / Power Apps
**without losing engineering control**.

This lab takes the same problem as its sibling `pix-django-lab` — a Pix-style
payment that must move money exactly once, even on retry, double-click or a
lost response — and shows how it should be re-platformed when an organization
decides to move a portfolio of legacy applications (Python, C#, SQL and other
stacks) toward Microsoft 365 and Power Apps.

The thesis in one sentence: **Power Apps is the front door for internal
users; complex rules, money movement and integrations stay in engineered
services (Python/C# on Azure), reached through a custom connector.**

## What is in here

| Path | What it is |
|---|---|
| `docs/architecture.md` | Target architecture and where each responsibility lives |
| `docs/migration-phases.md` | Phased migration: inventory → pilot → waves → governance |
| `docs/powerapps-blueprint.md` | Canvas app blueprint: Bank / Alice / Bob / Log screens |
| `docs/powerfx-formulas.md` | The main Power Fx formulas, including idempotency-key handling |
| `docs/dataverse-sharepoint-schema.md` | Dataverse / SharePoint schema options and trade-offs |
| `docs/power-automate-flow.md` | Power Automate flow blueprint for notifications/approvals |
| `docs/alm-governance.md` | Environments, ALM pipelines, DLP, licensing, security roles |
| `docs/honest-limits.md` | What this lab is **not** — read before quoting it |
| `connector/openapi.yaml` | Custom connector definition (OpenAPI/Swagger 2.0) for the Pix API |
| `src/pix_rules.py` | Executable reference rules: validation, idempotency, ledger |
| `functions/python/` | Azure Functions (Python) wrapper around the same rules |
| `functions/csharp/` | Azure Functions (C#) reference implementation sketch |
| `tests/` | Unit tests for the reference rules — no Microsoft account needed |

## Run the tests (no tenant, no account)

```bash
cd powerapps-pix-migration-lab
python3 -m unittest discover -s tests -v
```

The tests prove the part that must never be re-implemented in low-code:
one idempotency key per payment intention, replay on retry, 422 on key
reuse with a different payload, insufficient-funds rejection that does not
burn the key, and money as `Decimal` end to end — never float.

## Honest status

This lab is **architecture + reference code + blueprints**. It has **not**
been deployed to a real Microsoft 365 tenant, no canvas app has been
imported into Power Apps, and no custom connector has been registered.
Everything tenant-side is specified precisely enough to build in a trial or
developer tenant, and `docs/honest-limits.md` lists exactly what remains
unproven until that happens.

## Why this shape

Low-code platforms are excellent at internal forms, lists, approvals and
workflow glue. They are the wrong place for exactly-once money movement,
concurrency control, heavy integration logic or anything that needs real
unit tests and code review. A migration that ignores that line trades a
legacy problem for a governance problem. A migration that respects it gets
business speed at the surface and engineering control underneath.
