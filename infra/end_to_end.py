#!/usr/bin/env python3
"""The checks behind docs/azure-validation-*, against the two running functions.

    export PYTHON_URL=https://<python app>/api PYTHON_KEY=<function key>
    export CSHARP_URL=https://<csharp app>/api CSHARP_KEY=<function key>
    python3 infra/end_to_end.py          # resets the demo data, then pays
    # restart both apps, then:
    python3 infra/end_to_end.py again    # same keys: nothing may move

Prints one line per check and exits with 1 if any answer was not the expected.
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

STATE = os.path.expanduser("~/.pix-end-to-end.json")
APPS = {name: (os.environ[f"{name.upper()}_URL"].rstrip("/"),
               os.environ.get(f"{name.upper()}_KEY", "")) for name in ("python", "csharp")}
failures = 0


def call(app, method, path, body=None, key=None, auth=True):
    url, function_key = APPS[app]
    headers = {"Content-Type": "application/json"}
    if auth and function_key:
        headers["x-functions-key"] = function_key
    if key:
        headers["Idempotency-Key"] = key
    request = urllib.request.Request(
        url + path, method=method, headers=headers,
        data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read() or b"null"), response.headers
    except urllib.error.HTTPError as error:
        return error.code, None, error.headers


def pay(app, key, amount, description="", payer="alice", payee="bob", **options):
    return call(app, "POST", "/pix/payments/", {
        "payer": payer, "payee": payee, "amount": amount,
        "description": description}, key=key, **options)


def check(what, got, expected):
    global failures
    failures += got != expected
    print(f"{'ok  ' if got == expected else 'FAIL'} {what:<58} {got}"
          + ("" if got == expected else f"   expected {expected}"), flush=True)


def balances(app):
    return {a["slug"]: a["balance"] for a in call(app, "GET", "/accounts/")[1]}


def eight_copies(apps, key, amount):
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda i: pay(apps[i % len(apps)], key, amount), range(8)))
    return (dict(sorted(Counter(a[0] for a in answers).items())),
            len({a[1]["payment_id"] for a in answers if a[1]}))


def both_directions():
    """The case that deadlocks when the accounts are not locked in one order."""
    def one(i):
        there = i % 4 < 2
        return pay(["python", "csharp"][i % 2], str(uuid.uuid4()), "1.00",
                   payer="alice" if there else "bob",
                   payee="bob" if there else "alice")[0]
    with ThreadPoolExecutor(8) as pool:
        return dict(Counter(pool.map(one, range(40))))


def one_app(app):
    print(f"\n--- {app} ---")
    check("reset the demo data", call(app, "POST", "/demo/reset/")[0], 200)
    check("balances before", balances(app), {"alice": "100.00", "bob": "0.00"})
    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    status, paid, headers = pay(app, first, "30.00")
    check("pay 30.00", (status, headers["Idempotent-Replayed"]), (201, "false"))
    status, again, headers = pay(app, first, "30.00")
    check("same key, same body", (status, headers["Idempotent-Replayed"]), (200, "true"))
    check("  is the same payment", again == {**paid, "replayed": True}, True)
    check("same key, other amount", pay(app, first, "31.00")[0], 422)
    broke = str(uuid.uuid4())
    check("more than the balance", pay(app, broke, "5000.00")[0], 422)
    check("amount as a JSON number", pay(app, str(uuid.uuid4()), 1.5)[0], 400)
    check("no Idempotency-Key", pay(app, None, "1.00")[0], 400)
    check("8 copies of one 10.00 payment, payments created",
          eight_copies([app], second, "10.00"), ({200: 7, 201: 1}, 1))
    check("balances after", balances(app), {"alice": "60.00", "bob": "40.00"})
    check("payments stored", len(call(app, "GET", "/pix/payments/list/")[1]), 2)
    check("outbox events", len(call(app, "GET", "/outbox/")[1]), 2)
    if APPS[app][1]:
        check("no function key", pay(app, str(uuid.uuid4()), "1.00", auth=False)[0], 401)


def across():
    print("\n--- one database, two languages ---")
    text = "Almoço & café 🍕"
    keys = [str(uuid.uuid4()) for _ in range(3)]
    check("reset the demo data", call("python", "POST", "/demo/reset/")[0], 200)
    check(f"python pays 30.00, '{text}'", pay("python", keys[0], "30.00", text)[0], 201)
    check("  csharp, same request", pay("csharp", keys[0], "30.00", text)[0], 200)
    check(f"csharp pays 20.00, '{text}'", pay("csharp", keys[1], "20.00", text)[0], 201)
    check("  python, same request", pay("python", keys[1], "20.00", text)[0], 200)
    check("  python, other amount", pay("python", keys[1], "21.00", text)[0], 422)
    check("8 copies of one 10.00 payment, 4 to each app",
          eight_copies(["python", "csharp"], keys[2], "10.00"), ({200: 7, 201: 1}, 1))
    check("40 payments of 1.00, both directions and both apps at once",
          both_directions(), {201: 40})
    state = {"payments": [[keys[0], "30.00", text], [keys[1], "20.00", text],
                          [keys[2], "10.00", ""]]}
    for app in APPS:
        check(f"balances, read by {app}", balances(app), {"alice": "40.00", "bob": "60.00"})
    with open(STATE, "w", encoding="utf-8") as file:
        json.dump(state, file)


def again():
    print("\n--- the same three payments, sent again to both apps ---")
    with open(STATE, encoding="utf-8") as file:
        state = json.load(file)
    for app in APPS:
        for key, amount, text in state["payments"]:
            check(f"{app}, {amount}", pay(app, key, amount, text)[0], 200)
        check(f"balances, read by {app}", balances(app), {"alice": "40.00", "bob": "60.00"})


print(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
if sys.argv[1:] == ["again"]:
    again()
else:
    for name in APPS:
        one_app(name)
    across()
print(f"\n{'ALL CHECKS PASSED' if not failures else f'{failures} CHECKS FAILED'}")
sys.exit(bool(failures))
