# Power Fx formulas (the ones that matter)

## App.OnStart

```powerfx
Set(varIntentionCounter, 0);
Set(varIntentionKey, "");
ClearCollect(colAccounts, PixPayments.GetAccounts());
```

## New payment intention (button OnSelect)

The key is born with the intention — not per attempt. This is the single
most important formula in the app.

```powerfx
Set(varIntentionCounter, varIntentionCounter + 1);
Set(varIntentionKey, Text(GUID()));
Reset(txtAmount);
Reset(txtDescription);
Set(varLastResult, Blank())
```

## Send Pix (button OnSelect)

Amount stays a string end to end. The connector sends the
`Idempotency-Key` header; the API decides commit vs. replay vs. 422.

```powerfx
If(
    varIntentionKey = "",
    Notify("Start a new payment intention first.", NotificationType.Warning),
    IfError(
        Set(
            varLastResult,
            PixPayments.SendPixPayment(
                varIntentionKey,
                {
                    payer: "alice",
                    payee: "bob",
                    amount: txtAmount.Text,
                    description: txtDescription.Text
                }
            )
        );
        ClearCollect(colAccounts, PixPayments.GetAccounts());
        Notify(
            If(varLastResult.replayed,
               "Replayed — same payment, money moved once.",
               "Committed — payment " & varLastResult.payment_id),
            NotificationType.Success
        ),
        Notify(
            "Payment rejected: " & FirstError.Message,
            NotificationType.Error
        )
    )
)
```

## Send again — same key (button OnSelect)

Identical call, deliberately. The API must replay, not re-execute:

```powerfx
Set(
    varLastResult,
    PixPayments.SendPixPayment(
        varIntentionKey,
        {payer: "alice", payee: "bob",
         amount: txtAmount.Text, description: txtDescription.Text}
    )
)
```

Changing the amount while keeping the key must surface the API's 422
key-reuse error — that is correct behavior, not a bug to hide.

## Bank total label

Display-only aggregation of API-returned balances:

```powerfx
"R$ " & Text(Sum(colAccounts, Value(balance)), "0.00")
```

Note the honesty boundary: this total is a *display* convenience. The
ledger truth lives in the API/database; the app never computes a balance
that anyone acts on.
