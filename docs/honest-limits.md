# Honest limits

What this lab is: architecture, blueprints, a custom-connector definition,
and executable reference rules with passing tests.

What it is **not**:

- **Not deployed to a real tenant.** No canvas app has been built or
  imported in Power Apps, no custom connector registered, no flow run,
  no Dataverse table created. Tenant-side behavior (delegation, connector
  throttling, licensing prompts, ALM import quirks) is unproven until
  built in a trial/developer tenant.
- **Not a Pix integration.** No PSP, no DICT, no real Pix scheme — the
  same simulation boundary as `pix-django-lab`.
- **Not a licensing quote.** Premium connector/Dataverse costs depend on
  tenant agreements; Phase 0 must price them per application.
- **Reference code is a model, not the production service.** The
  in-memory ledger in `src/pix_rules.py` stands in for a database with
  unique constraints, row locks and a transactional outbox; the Django
  lab is the production-shaped implementation of the same rules.
- **Power Fx formulas are specified, not executed.** They follow the
  documented connector contract; minor syntax adjustments may be needed
  when typed into a real canvas app.

Next proof step, when a tenant is available: build the four screens,
register the connector against the running Django API, run the
Alice/Bob/replay/422 script inside Power Apps, and record what breaks.
Until then, every claim in this repo is labeled as design, not delivery.
