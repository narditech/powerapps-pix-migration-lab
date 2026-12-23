# Phased migration: inventory → pilot → waves → governance

For a portfolio of roughly 25 legacy applications (Python, C#, SQL and
other stacks) moving toward Microsoft 365 / Power Apps. The same plan
scales down to five apps or up to a hundred; only the wave sizes change.

## Phase 0 — Inventory and classification (2–4 weeks)

For every application, record: owner, users and volume, current stack,
data stores and sensitivity, integrations, business criticality, and
change frequency. Then classify each app into one of four buckets:

1. **Retire** — unused or duplicated; archive data, switch off.
2. **Power Apps native** — forms/lists/approvals; rebuild as canvas or
   model-driven app over Dataverse/SharePoint.
3. **Hybrid** — Power Apps front door, engineered Python/C# services on
   Azure behind a custom connector. *This lab is the reference pattern.*
4. **Stay engineered** — complex, regulated or performance-critical;
   modernize in place (containers, Azure SQL, CI/CD), integrate with
   Microsoft 365 via Graph API instead of re-platforming.

Deliverable: a scored backlog with effort/risk per app. No code yet.

## Phase 1 — Pilot (4–6 weeks)

Pick **one** low-risk, high-visibility hybrid app. Build the full path:
canvas app, custom connector, engineered API, Dataverse/SharePoint
operational data, one Power Automate flow, dev/test/prod environments,
ALM pipeline. Measure: build time, user feedback, licensing consumed,
defects. The pilot's real product is the *pattern* — connector template,
naming, security roles, pipeline — that every later wave reuses.

## Phase 2 — Migration waves (per department or process)

Migrate in waves of 3–6 apps, ordered by value/risk. Per app: data
migration with validation counts, parallel run where money or compliance
is involved, user training, cutover window, rollback plan. Legacy code
that survives as Azure services gets tests and CI as part of the move —
migration is the cheapest moment to pay that debt.

## Phase 3 — Governance (continuous, starts in Phase 1)

- Separate **dev / test / prod** environments; nobody builds in prod.
- **ALM**: solutions exported/imported via pipelines (Azure DevOps or
  GitHub Actions with Power Platform Build Tools), source in git.
- **DLP policies**: which connectors may combine; block personal-mail and
  social connectors next to business data.
- **Licensing control**: premium connectors and Dataverse capacity are
  budgeted per app before build, not discovered after.
- **Security roles** in Dataverse, Entra ID groups for app sharing,
  audit logging on.
- **Center of Excellence** starter kit: app inventory, maker onboarding,
  orphaned-app cleanup.

## What "done" means per application

Users on the new app, legacy switched off or reduced to an engineered
service with an owner, data validated, runbook written, licensing counted.
Anything less is a demo, not a migration.
