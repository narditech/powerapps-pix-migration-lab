# Honest limits

What this lab is: architecture, blueprints, a custom-connector definition,
and a payment API in Python and in C# with passing tests. Both functions ran
on Azure for one day, on Azure SQL, and were deleted. What passed is in
[azure-validation-2026-12-27](azure-validation-2026-12-27/README.md).

What it is **not**:

- **Not deployed to a real Microsoft 365 tenant.** No canvas app has been built or
  imported in Power Apps, no custom connector registered, no flow run,
  no Dataverse table created. Tenant-side behavior (delegation, connector
  throttling, licensing prompts, ALM import quirks) is unproven until
  built in a trial/developer tenant.
- **Not a Pix integration.** No PSP, no DICT, no real Pix scheme — the
  same simulation boundary as `pix-django-lab`.
- **Not a licensing quote.** Premium connector/Dataverse costs depend on
  tenant agreements; Phase 0 must price them per application.
- **The functions are not a production service.** They authenticate callers
  with a function key and do not decide who may pay from which account. The
  outbox is written in the payment transaction, but nothing publishes it to
  Service Bus here; `pix-django-lab` does. Load, a database outage and
  private networking were not tested.
- **The connector has not met the functions.** `connector/openapi.yaml` asks
  for OAuth and lists `200`, `201` and `422`. The functions also answer `400`
  to an invalid request and `401` without a key.
- **Power Fx formulas are specified, not executed.** They follow the
  documented connector contract; minor syntax adjustments may be needed
  when typed into a real canvas app.

Next proof step, when a tenant is available: build the four screens,
register the connector against the functions, run the Alice/Bob/replay/422
script inside Power Apps, and record what breaks. Until then, everything on
the Power Apps side is labeled as design, not delivery.
