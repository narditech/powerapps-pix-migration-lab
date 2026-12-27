"""Reference rules for the Power Apps Pix migration lab.

This module is the part of the system that must stay in engineered code
(Python or C# on Azure), never re-implemented in Power Fx. It models:

- one idempotency key per payment *intention*, reused on every retry;
- replay of the original response when the same key + payload returns;
- 422-style rejection when the same key arrives with a different payload;
- insufficient-funds rejection that does NOT burn the key;
- money as Decimal end to end, amounts as strings on the wire.

The in-memory dicts below stand in for a relational database with a UNIQUE
constraint on the idempotency key, row locks on accounts, and a transactional
outbox written in the same transaction as the payment. The database
constraint — not an application check — is the final arbiter. That version is
functions/python/sql_ledger.py, which imports its rules from this file.

functions/csharp/PixValidation.cs repeats these rules in C#. Both have to give
the same answer to every line of tests/shared_vectors.json.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from dataclasses import dataclass, field
from decimal import Decimal


CENT = Decimal("0.01")
# Plain digits and a dot, up to 12 integer digits: DECIMAL(14, 2) in the
# database. Decimal() alone also reads "1e1", " 12.34 " and "1_0" as numbers.
AMOUNT = re.compile(r"[0-9]{1,12}(\.[0-9]+)?")
MIN_KEY_LENGTH = 8
MAX_KEY_LENGTH = 128
MAX_DESCRIPTION_LENGTH = 140


class PixError(Exception):
    status = 400
    code = "pix_error"


class ValidationError(PixError):
    status = 400
    code = "validation_error"


class InsufficientFunds(PixError):
    status = 422
    code = "insufficient_funds"


class KeyReuseConflict(PixError):
    status = 422
    code = "idempotency_key_reuse"


def parse_amount(raw) -> Decimal:
    """Amounts travel as strings; any JSON number is rejected outright."""
    if not isinstance(raw, str):
        raise ValidationError("amount must be a string, never a number")
    if not AMOUNT.fullmatch(raw):
        raise ValidationError(f"invalid amount: {raw!r}")
    amount = Decimal(raw)
    if amount <= 0:
        raise ValidationError("amount must be positive")
    if amount != amount.quantize(CENT):
        raise ValidationError("amount must have at most two decimal places")
    # Normalized, so "12.3" and "12.30" are the same intention.
    return amount.quantize(CENT)


def fingerprint(payer: str, payee: str, amount: Decimal, description: str) -> str:
    canonical = json.dumps(
        {"payer": payer, "payee": payee, "amount": str(amount),
         "description": description},
        sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class PaymentIntention:
    """A request that passed every check that needs no stored state."""

    idempotency_key: str
    payer: str
    payee: str
    amount: Decimal
    description: str
    fingerprint: str


def validate(*, idempotency_key, payer, payee, amount,
             description="") -> PaymentIntention:
    if not idempotency_key or len(idempotency_key) < MIN_KEY_LENGTH:
        raise ValidationError(
            f"Idempotency-Key is required (min {MIN_KEY_LENGTH} chars)")
    if len(idempotency_key) > MAX_KEY_LENGTH:
        raise ValidationError(
            f"Idempotency-Key is too long (max {MAX_KEY_LENGTH} chars)")
    value = parse_amount(amount)
    for name, text in (("payer", payer), ("payee", payee),
                       ("description", description)):
        if not isinstance(text, str):
            raise ValidationError(f"{name} must be a string")
        try:
            text.encode()  # half of a surrogate pair is not text
        except UnicodeEncodeError:
            raise ValidationError(f"{name} is not valid text") from None
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"description is too long (max {MAX_DESCRIPTION_LENGTH} chars)")
    if payer == payee:
        raise ValidationError("payer and payee must differ")
    return PaymentIntention(idempotency_key, payer, payee, value, description,
                            fingerprint(payer, payee, value, description))


@dataclass
class Account:
    slug: str
    balance: Decimal


@dataclass
class Payment:
    payment_id: str
    payer: str
    payee: str
    amount: Decimal
    description: str
    idempotency_key: str
    replayed: bool = False

    def as_dict(self) -> dict:
        return {
            "payment_id": self.payment_id,
            "status": "COMMITTED",
            "payer": self.payer,
            "payee": self.payee,
            "amount": str(self.amount),
            "currency": "BRL",
            "description": self.description,
            "idempotency_key": self.idempotency_key,
            "replayed": self.replayed,
        }


@dataclass
class Ledger:
    """Thread-safe in-memory stand-in for the transactional store."""

    accounts: dict[str, Account] = field(default_factory=dict)
    _by_key: dict[str, tuple[str, Payment]] = field(default_factory=dict)
    outbox: list[dict] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def seed(self, slug: str, balance: str) -> None:
        self.accounts[slug] = Account(slug, Decimal(balance))

    def balance(self, slug: str) -> Decimal:
        return self.accounts[slug].balance

    def total(self) -> Decimal:
        return sum((a.balance for a in self.accounts.values()), Decimal("0"))

    def send_pix(self, *, idempotency_key: str, payer: str, payee: str,
                 amount, description: str = "") -> Payment:
        request = validate(idempotency_key=idempotency_key, payer=payer,
                           payee=payee, amount=amount, description=description)
        value, fp = request.amount, request.fingerprint
        if payer not in self.accounts or payee not in self.accounts:
            raise ValidationError("unknown account")

        with self._lock:  # production: DB transaction + UNIQUE(key) + row locks
            existing = self._by_key.get(idempotency_key)
            if existing is not None:
                stored_fp, payment = existing
                if stored_fp != fp:
                    raise KeyReuseConflict(
                        "same Idempotency-Key with a different payload")
                return Payment(**{**payment.__dict__, "replayed": True})

            if self.accounts[payer].balance < value:
                # Definitive business rejection; the key is NOT stored, so
                # the client may fix the amount and reuse the intention.
                raise InsufficientFunds("insufficient funds")

            self.accounts[payer].balance -= value
            self.accounts[payee].balance += value
            payment = Payment(
                payment_id=str(uuid.uuid4()), payer=payer, payee=payee,
                amount=value, description=description,
                idempotency_key=idempotency_key,
            )
            self._by_key[idempotency_key] = (fp, payment)
            # Transactional outbox: same "transaction" as the money movement.
            self.outbox.append({
                "event_type": "pix.payment.committed",
                "aggregate_id": payment.payment_id,
                "payload": payment.as_dict(),
                "published": False,
            })
            return payment
