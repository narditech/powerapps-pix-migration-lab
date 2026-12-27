-- The store behind both functions. Safe to run again: it creates what is
-- missing and changes nothing else.
--
-- Keys and slugs use a binary collation. The usual default (CI) would treat
-- the keys "ABC..." and "abc..." as one, and the second payment would come
-- back as a replay of the first without moving money.

IF OBJECT_ID('dbo.accounts') IS NULL
CREATE TABLE dbo.accounts (
    slug     nvarchar(64) COLLATE Latin1_General_100_BIN2 NOT NULL
             CONSTRAINT pk_accounts PRIMARY KEY,
    name     nvarchar(100) NOT NULL,
    balance  decimal(14, 2) NOT NULL
             CONSTRAINT ck_accounts_balance CHECK (balance >= 0),
    currency char(3) NOT NULL CONSTRAINT df_accounts_currency DEFAULT 'BRL'
);

IF OBJECT_ID('dbo.payments') IS NULL
CREATE TABLE dbo.payments (
    payment_id          uniqueidentifier NOT NULL
                        CONSTRAINT pk_payments PRIMARY KEY,
    -- The final arbiter: whatever the code above it does, one key can only
    -- ever hold one payment.
    idempotency_key     nvarchar(128) COLLATE Latin1_General_100_BIN2 NOT NULL
                        CONSTRAINT uq_payments_idempotency_key UNIQUE,
    request_fingerprint char(64) NOT NULL,
    payer               nvarchar(64) COLLATE Latin1_General_100_BIN2 NOT NULL
                        CONSTRAINT fk_payments_payer REFERENCES dbo.accounts,
    payee               nvarchar(64) COLLATE Latin1_General_100_BIN2 NOT NULL
                        CONSTRAINT fk_payments_payee REFERENCES dbo.accounts,
    amount              decimal(14, 2) NOT NULL
                        CONSTRAINT ck_payments_amount CHECK (amount > 0),
    description         nvarchar(280) NOT NULL,
    status              varchar(20) NOT NULL
                        CONSTRAINT df_payments_status DEFAULT 'COMMITTED',
    created_at          datetime2 NOT NULL
                        CONSTRAINT df_payments_created_at DEFAULT sysutcdatetime()
);

IF OBJECT_ID('dbo.outbox') IS NULL
CREATE TABLE dbo.outbox (
    event_id     uniqueidentifier NOT NULL CONSTRAINT pk_outbox PRIMARY KEY,
    event_type   varchar(100) NOT NULL,
    aggregate_id uniqueidentifier NOT NULL
                 CONSTRAINT fk_outbox_payment REFERENCES dbo.payments,
    payload      nvarchar(max) NOT NULL,
    published    bit NOT NULL CONSTRAINT df_outbox_published DEFAULT 0,
    attempts     int NOT NULL CONSTRAINT df_outbox_attempts DEFAULT 0,
    created_at   datetime2 NOT NULL
                 CONSTRAINT df_outbox_created_at DEFAULT sysutcdatetime()
);
