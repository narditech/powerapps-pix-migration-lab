# The two functions on Azure, December 27, 2026

The Python and the C# function were deployed to a real Azure subscription, tested against one Azure SQL database, and deleted the same day. They are not online on purpose: this is a lab, and keeping it running would cost money without proving anything new.

- **Code:** the version in this repository, with `infra/main.bicep` as it is here
- **Region:** Belgium Central, for everything
- **Subscription:** Azure for Students
- **Runtimes:** Python 3.12 and .NET 10 (isolated worker), on Flex Consumption
- **Database:** Azure SQL, Basic tier

## What was validated

| Check | Python | C# |
|---|---|---|
| New payment | `201` | `201` |
| Same key, same body | `200`, same payment | `200`, same payment |
| Same key, other amount | `422` | `422` |
| More than the balance | `422` | `422` |
| Amount as a JSON number, or no key | `400` | `400` |
| Eight copies of one payment at the same time | one `201`, seven `200` | one `201`, seven `200` |
| Balances after two payments (30.00 and 10.00) | 60.00 and 40.00 | 60.00 and 40.00 |
| Outbox events for those two payments | 2 | 2 |
| Call without the function key | `401` | `401` |

Evidence: [01](01-each-function.png).

Then both functions worked on the same database:

| Check | Result |
|---|---|
| A payment made in Python, sent again to C# | `200` |
| A payment made in C#, sent again to Python | `200` |
| Eight copies of one payment, four to each function | one `201`, seven `200` |
| 40 payments, in both directions and through both functions | 40 times `201`, balances add up |
| Both functions restarted, the same three payments sent again to each | `200` every time, same balances |

Evidence: [02](02-two-languages-one-database.png), [03](03-restart-and-again.png).

The whole run was repeated three more times before the restart, and every check passed each time. The output is also in text: [end-to-end.txt](end-to-end.txt) and [restart-and-again.txt](restart-and-again.txt). The script is [infra/end_to_end.py](../../infra/end_to_end.py).

The template deployed on the first attempt, in 2 minutes and 38 seconds. The SQL server accepted only Microsoft Entra sign-in, and both functions used a managed identity, so no password was created: [04](04-resources.png). At the end the resource group was deleted, and the subscription had no resources left: [05](05-deleted.png).

## What did not go as planned

- **The first Python deployment hung.** `az functionapp deployment source config-zip` stayed on "Getting scm site credentials" for about three minutes. It was stopped and started again, and the second attempt worked. The cause was not found.

## What writing it found

These were wrong in the reference code before this run, and no test had shown it:

- **The two fingerprints were different.** For a description with an accent, an emoji, `&`, a quotation mark or a control character, the C# hash did not match the Python one. A key first used in Python would have come back from C# as "reused with a different payload". Both now give the same answer to [tests/shared_vectors.json](../../tests/shared_vectors.json).
- **The commented Python entry point would have refused every payment.** It passed `dict(req.headers)`, whose keys are lowercase, so `Idempotency-Key` was never found.
- **The two languages disagreed on what an amount is.** Python accepted `"1e1"`, `"1_0"`, `" 12.34 "` and the number `12`. C# accepted more than 12 integer digits, which the database column does not. Both now accept plain digits and a dot, in a string.

## What was not tested

The Power Apps screens, the custom connector, the Power Automate flow, OAuth sign-in, publishing the outbox to Service Bus, load, a database outage and private networking.
