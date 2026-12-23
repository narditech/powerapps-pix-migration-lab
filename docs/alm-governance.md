# ALM and governance

Low-code without governance becomes shadow IT with better branding. The
minimum viable discipline for a 25-app migration program:

## Environments

- **Dev** — makers build; sample data; reset/demo endpoints allowed.
- **Test** — ALM import target; business validation; production-like
  security roles.
- **Prod** — nobody edits; changes arrive only via pipeline.
- Default environment is for personal productivity only; business apps
  are blocked there by policy and by DLP.

## ALM pipeline

- App + flows + connector packaged as a **solution**; exported from dev,
  imported to test/prod by Azure DevOps or GitHub Actions using Power
  Platform Build Tools / `pac` CLI.
- Solution source unpacked into git; pull requests review Power Fx and
  flow JSON diffs like any other code.
- Environment variables and connection references per environment; no
  secrets in the solution.

## DLP and connectors

- Business connectors (Dataverse, SharePoint, Teams, custom PixPayments)
  in one group; personal/social connectors blocked from combining.
- Custom connectors are reviewed like APIs: OpenAPI in git, OAuth 2.0,
  owner named.

## Licensing

- Premium connectors (custom connector, Service Bus) and Dataverse
  capacity require per-user/per-app licenses — estimated per application
  in Phase 0, tracked in the migration list, reviewed quarterly.
- SharePoint-backed pilots can run on standard licensing; the move to
  Dataverse is a budgeted decision, not an accident.

## Security

- Entra ID groups for app sharing; Dataverse security roles least-
  privilege; auditing on; maker onboarding through a Center of
  Excellence with orphaned-app and inactive-flow cleanup.
