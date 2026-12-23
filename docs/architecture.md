# Target architecture

## The line that decides everything

A legacy-to-Power-Apps migration succeeds or fails on one decision, made
per application and per feature: **what belongs in low-code, and what stays
in engineered code?**

| Belongs in Power Apps / Power Automate | Stays in Python/C# on Azure |
|---|---|
| Internal forms and list/detail screens | Money movement, balances, ledger rules |
| Approvals and human workflow | Idempotency, concurrency, exactly-once semantics |
| Notifications (Teams/e-mail) | Heavy integrations and protocol work |
| Simple CRUD over Dataverse/SharePoint | Anything needing unit tests and code review |
| Citizen-developer departmental apps | Performance-sensitive or regulated logic |

## Shape for this lab

```
Power Apps canvas app (Bank / Alice / Bob / Log)
        |  custom connector (OpenAPI, connector/openapi.yaml)
        v
Azure API Management or direct HTTPS endpoint
        |
        v
Engineered service (Django API from pix-django-lab, or Azure Functions
Python/C# in functions/) -- validation, idempotency, ledger, outbox
        |
        +--> Azure SQL (accounts, payments, idempotency keys, outbox)
        +--> Azure Service Bus (pix.payment.committed events)
        |
Power Automate flow -- subscribes/polls for events, notifies in Teams,
                       writes an audit row to SharePoint/Dataverse
```

Key points:

- The canvas app **never** writes balances directly. It calls the API
  through the custom connector; the API is the only writer.
- The idempotency key is generated in the app **once per payment
  intention** (see `powerfx-formulas.md`) and reused on retry — the same
  contract as the React front-end in `pix-django-lab`.
- Dataverse/SharePoint hold *operational* data (audit log, app inventory,
  migration tracking), not the money ledger. See
  `dataverse-sharepoint-schema.md`.
- Identity: Microsoft Entra ID end to end. The connector uses OAuth 2.0;
  the API validates the token and maps the user to an authorized payer.
  No shared secrets in the app, no connection strings in Power Fx.
- Observability: Application Insights on the API/Functions, structured
  logs with the idempotency key and payment id as correlation fields —
  the same discipline shown in the Django lab's Log screen.

## Why not "migrate everything into Power Apps"?

Because the bottlenecks are real: complex logic becomes unmaintainable
Power Fx, delegation limits bite on large lists, ALM/versioning is weaker
than git-based engineering, premium connectors and Dataverse capacity cost
licensing money, and there is no honest unit-test story for money rules.
The phased plan in `migration-phases.md` exists to harvest the genuine
wins (internal UX speed, Microsoft 365 integration, citizen development
under governance) without paying those costs where they hurt.
