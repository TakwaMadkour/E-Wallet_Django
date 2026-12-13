# E-Wallet API

A REST API for a digital wallet: customers register, hold an EGP balance, deposit, withdraw and
transfer money; admins manage customers, reverse transactions, set limits and fees, and check that
the books balance. Built with:
**Django REST Framework** and **PostgreSQL**, documented with **Swagger (OpenAPI)**.

The code follows a layered architecture and a number of well-known design patterns (listed below),
and the rules that matter most for money (no double-spending, safe retries, an unchangeable
ledger) are enforced by the database as well as by the code.

---

## Contents

1. [Features](#features)
2. [Architecture](#architecture)
3. [Design patterns used](#design-patterns-used)
4. [Project structure](#project-structure)
5. [Data model](#data-model)
6. [Business rules](#business-rules)
7. [The API](#the-api)
8. [Getting started](#getting-started)
9. [Configuration](#configuration)
10. [Running the tests](#running-the-tests)
11. [Security](#security)
12. [Operations and maintenance](#operations-and-maintenance)
13. [From the desktop app to the API](#from-the-desktop-app-to-the-api)
14. [Limitations and future work](#limitations-and-future-work)

---

## Features

**Customers**

- Register (a wallet is created automatically) and log in with **email or phone number**
- See the balance, deposit, withdraw, transfer to another wallet
- Transaction history and wallet statements (JSON or CSV download) with opening/closing balance,
  running balance and totals
- Notifications, profile update, password change
- "Intents": requests to be processed later, which never move money by themselves

**Admins**

- List, search, activate and deactivate customers
- See all transactions and ledger entries, export a CSV report
- **Reverse** a transaction (an offsetting entry; the original is never edited)
- Change limits and fees (maximum amount, daily limits, transfer fee)
- Run a **reconciliation** and read the **trial balance**
- Read the **audit trail**; move intents through their state machine

**Engineering**

- Money is stored as integer piastres (never floats); the balance is never stored, it is always
  computed from the ledger
- **Idempotency**: a retried request can never post twice
- **Concurrency-safe**: parallel requests cannot overdraw a wallet (row locking)
- Double-entry accounting with a reconciliation check
- Append-only ledger, journal and audit tables, protected by **database triggers**
- JWT authentication with token rotation and revocation, login rate limiting
- One consistent JSON error format; a correlation id in every response, log line and audit row
- Automated tests (unit, API and real concurrency tests)

---

## Architecture

The code is split into layers. Each layer only talks to the layer below it.

```
 HTTP request
      |
      v
+--------------------------------------------------------------+
|  views.py        THIN. Checks permissions, validates the     |
|  serializers.py  request body (serializer), calls ONE        |
|  urls.py         service function, serializes the result.    |
+--------------------------------------------------------------+
      |  calls
      v
+--------------------------------------------------------------+
|  services.py     ALL business logic: rules, limits, fees,   |
|                  idempotency, locking, ledger and journal    |
|                  posting. Knows nothing about HTTP. Raises   |
|                  ServiceError subclasses on expected errors. |
+--------------------------------------------------------------+
      |  uses
      v
+--------------------------------------------------------------+
|  models.py       Data model (Django ORM). The ORM plays the  |
|                  role of the repository.                     |
+--------------------------------------------------------------+
      |
      v
  PostgreSQL  (constraints, row locks, append-only triggers)
```

**A request, step by step** (`POST /api/v1/wallets/7/transfer/`):

1. `CorrelationIdMiddleware` gives the request a correlation id.
2. `JWTAuthentication` identifies the user; `IsCustomerRole` checks the role.
3. `TransferView` validates the body with `TransferSerializer` and reads the `Idempotency-Key` header.
4. `transactions.services.transfer()` opens one database transaction, **locks both wallet rows**,
   checks ownership, activity, retry conflict, limits, fee and balance, then writes the transaction,
   ledger entries, journal lines, notifications and audit row. Everything commits together or not at all.
5. The view serializes the result (`201`, or `200` for a retry).
6. If the service raised a `ServiceError`, `core.api.exception_handler` turns it into the standard
   JSON error with the right HTTP status.

**Dependency rule.** Views call services; services call other apps' _services_ (never their views);
models never call services. Business errors travel upward as exceptions.

---

## Design patterns used

| Pattern                                                                      | Where                                                                    | Why                                                                                                           |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| **Layered architecture** (Django MVT, with serializers instead of templates) | whole project                                                            | each file has one job; business logic is testable without HTTP                                                |
| **Service layer**                                                            | `*/services.py`, `transactions/intents.py`, `transactions/statements.py` | one place for every business rule; views stay thin                                                            |
| **DTO** (Data Transfer Object)                                               | `*/serializers.py`                                                       | the API's input/output shape is separate from the database tables, so internals are never exposed by accident |
| **Repository** (via the ORM)                                                 | Django models/QuerySets                                                  | Django's ORM already is a repository, so a second layer on top was deliberately **not** added                 |
| **Unit of Work**                                                             | `transaction.atomic()` in every service that writes                      | a money movement is all-or-nothing                                                                            |
| **Idempotent Receiver**                                                      | `core/idempotency.py`, `Idempotency-Key` header                          | network retries can never post twice                                                                          |
| **Pessimistic locking**                                                      | `select_for_update()` in `transactions/services.py`                      | two requests cannot spend the same money (wallets are locked in id order, so they cannot deadlock either)     |
| **State** (state machine)                                                    | `TRANSITIONS` in `transactions/intents.py`, `TransactionWorkflow`        | only legal state changes are possible; final states stay final                                                |
| **Append-only ledger / double-entry bookkeeping**                            | `ImmutableModel`, `JournalLine`, triggers                                | history is never rewritten; mistakes are fixed by posting an offsetting entry                                 |
| **Factory method**                                                           | `UserManager.create_user / create_superuser`                             | one correct way to build users                                                                                |
| **Exception translation**                                                    | `core/exceptions.py` + `core/api.py`                                     | the service layer raises domain errors; the API layer decides the HTTP form                                   |
| **Middleware / cross-cutting concern**                                       | `core/middleware.py`, `core/observability.py`                            | correlation ids and structured logs without touching business code                                            |

---

## Project structure

```
ewallet_api/
├── manage.py
├── README.md
├── .env
│
├── config/                     settings.py (reads the environment), urls.py, wsgi.py, asgi.py
│
├── core/                       code shared by every app
│   ├── models.py               ImmutableModel: base class for append-only tables
│   ├── exceptions.py           ServiceError and subclasses (InvalidInput, NotFound, Conflict...)
│   ├── access.py               role and wallet-ownership checks used inside services
│   ├── money.py                EGP <-> piastres conversion and formatting
│   ├── validators.py           email, Egyptian phone, password rules
│   ├── idempotency.py          request fingerprint
│   ├── observability.py        JSON logging, correlation id
│   ├── middleware.py           CorrelationIdMiddleware
│   ├── api.py                  error handler, permissions, pagination, MoneyField, Swagger helpers
│   ├── factories.py            helpers for the tests
│   └── migrations/             0001: the append-only database triggers
│
├── accounts/                   users, login, profile, customer management
├── wallets/                    wallets and balances
├── transactions/               deposit, withdraw, transfer, reversal, intents, statements
├── accounting/                 journal (double entry), trial balance, reconciliation
├── policies/                   limits and fees
├── notifications/              in-app notifications
└── audit/                      the immutable audit trail
        every app contains:  models.py  services.py  serializers.py  views.py  urls.py  tests.py
```

---

## Data model

```mermaid
erDiagram
    User |o--o{ AuditLog : "actor"
    Transaction ||--o{ JournalLine : "transaction"
    Wallet |o--o{ JournalLine : "wallet"
    Transaction ||--o{ LedgerEntry : "transaction"
    Wallet ||--o{ LedgerEntry : "wallet"
    User ||--o{ Notification : "user"
    Transaction |o--o{ Notification : "transaction"
    Transaction |o--o| Transaction : "reversal_of"
    User ||--o{ TransactionIntent : "user"
    Wallet ||--o{ TransactionIntent : "wallet"
    Wallet |o--o{ TransactionIntent : "counterparty_wallet"
    TransactionIntent ||--o{ TransactionIntentEvent : "intent"
    User |o--o{ TransactionIntentEvent : "actor"
    Transaction ||--o{ TransactionStateEvent : "transaction"
    User |o--o{ TransactionStateEvent : "actor"
    Transaction ||--o| TransactionWorkflow : "transaction"
    User ||--o| Wallet : "user"
    AuditLog {
        bigint id PK
        bigint actor_id FK
        varchar action
        varchar entity_type
        varchar entity_id
        text old_value
        text new_value
        text reason
        varchar correlation_id
        timestamp created_at
    }
    JournalLine {
        bigint id PK
        bigint transaction_id FK
        varchar account_code
        bigint wallet_id FK
        bigint debit_minor
        bigint credit_minor
        timestamp created_at
    }
    LedgerEntry {
        bigint id PK
        bigint transaction_id FK
        bigint wallet_id FK
        bigint amount_minor
        timestamp created_at
    }
    Notification {
        bigint id PK
        bigint user_id FK
        varchar notification_type
        varchar title
        text message
        bigint transaction_id FK
        boolean is_read
        timestamp created_at
    }
    ReconciliationRun {
        bigint id PK
        varchar status
        json discrepancies
        timestamp created_at
    }
    Transaction {
        bigint id PK
        varchar idempotency_key UK
        varchar request_hash
        varchar transaction_type
        bigint amount_minor
        varchar status
        text description
        bigint reversal_of_id FK
        timestamp created_at
    }
    TransactionIntent {
        bigint id PK
        varchar idempotency_key UK
        bigint user_id FK
        bigint wallet_id FK
        bigint counterparty_wallet_id FK
        varchar operation
        bigint amount_minor
        varchar state
        timestamp created_at
        timestamp updated_at
    }
    TransactionIntentEvent {
        bigint id PK
        bigint intent_id FK
        varchar old_state
        varchar new_state
        bigint actor_id FK
        text reason
        timestamp created_at
    }
    TransactionPolicy {
        varchar key PK
        bigint value
        timestamp updated_at
    }
    TransactionStateEvent {
        bigint id PK
        bigint transaction_id FK
        varchar old_state
        varchar new_state
        bigint actor_id FK
        text reason
        timestamp created_at
    }
    TransactionWorkflow {
        bigint transaction_id PK, FK
        varchar state
        timestamp updated_at
    }
    User {
        bigint id PK
        varchar name
        varchar email UK
        varchar phone UK
        varchar role
        varchar status
        timestamp created_at
    }
    Wallet {
        bigint id PK
        bigint user_id FK
        varchar currency
        timestamp created_at
    }
```

Notes:

- **No balance column.** A wallet's balance is `SUM(LedgerEntry.amount_minor)` for that wallet.
- **Amounts** are integers in piastres (`100` = 1 EGP). The API accepts EGP (`"150.50"`) and returns both.
- `LedgerEntry` is the wallet sub-ledger (signed: positive = money in). `JournalLine` is the general
  ledger (double entry: every transaction's debits equal its credits).
- `Transaction`, `LedgerEntry`, `JournalLine`, `TransactionStateEvent`, `TransactionIntentEvent` and
  `AuditLog` are **append-only**. `TransactionWorkflow` holds the one thing that does change: the
  current state of a transaction (`completed` becomes `reversed`).
- `Transaction.reversal_of` is a one-to-one link, so a transaction can be reversed **at most once**.

---

## Business rules

- Amounts: positive, at most two decimals, within the configured maximum.
- A customer may only operate their own wallet; admins can read but never spend.
- Inactive customers cannot log in or move money (and a transfer needs both sides active).
- **Policies** (admin-configurable): maximum single transaction, daily transfer limit, daily
  withdrawal limit (reversed transactions do not count, "today" is Cairo time), and a transfer fee
  made of a percentage (basis points, rounded **up**) plus a fixed part. The sender pays amount + fee.
- Every deposit, withdrawal, transfer, reversal and intent needs an **`Idempotency-Key`**:
  same key + same request returns the original result (HTTP 200), same key + different request is a
  conflict (HTTP 409).
- **Reversal**: admin only, once per transaction, never a reversal of a reversal, and only if whoever
  received the money still has it.
- **Intents** move through `pending -> processing -> completed/failed` or `pending -> cancelled/failed`.
  `completed`, `failed` and `cancelled` are final. Intents never change balances.
- Passwords: at least 12 characters (plus Django's common/numeric checks); emails are case-insensitive;
  phone numbers are stored in international format (`+201012345678`).

---

## The API

Interactive documentation is generated from the code:

| URL            | What                                        |
| -------------- | ------------------------------------------- |
| `/api/docs/`   | **Swagger UI**: read and try every endpoint |
| `/api/redoc/`  | ReDoc: a reading-friendly view              |
| `/api/schema/` | the raw OpenAPI document                    |

Export the OpenAPI file: `python manage.py spectacular --validate --fail-on-warn --file schema.yml`

### Conventions

- **Base path** `/api/v1/`. JSON in, JSON out.
- **Auth**: `POST /auth/login/` returns `access` (15 minutes) and `refresh` (1 day). Send
  `Authorization: Bearer <access>`. Refreshing returns a _new_ refresh token and invalidates the old one.
- **Money**: request `{"amount": "150.50"}` (EGP); responses contain `amount` (`"150.50"`) and `amount_minor` (`15050`).
- **Idempotency**: money endpoints require an `Idempotency-Key` header (e.g. a UUID, created once per operation).
- **Pagination**: list endpoints return `{"count", "next", "previous", "results"}`; use `?page=` and `?page_size=` (max 100).
- **Errors**: always the same shape, with a stable `code`:

```json
{
  "error": {
    "code": "INSUFFICIENT_FUNDS",
    "message": "Insufficient wallet balance.",
    "data": { "balance_minor": 25075 },
    "correlation_id": "5f0c6c1e-..."
  }
}
```

| HTTP | Meaning                                                                  |
| ---- | ------------------------------------------------------------------------ |
| 400  | invalid input (`VALIDATION_ERROR`, `INVALID_AMOUNT`, ...)                |
| 401  | not logged in, wrong credentials, token expired or revoked               |
| 403  | wrong role, not your wallet, inactive account                            |
| 404  | wallet, transaction or customer not found                                |
| 409  | duplicate user, idempotency conflict, already reversed                   |
| 422  | business rule (insufficient funds, limit exceeded, illegal state change) |
| 429  | too many login attempts (10 per minute)                                  |

### Example

```bash
# log in
curl -s -X POST http://localhost:8000/api/v1/auth/login/ \
     -H "Content-Type: application/json" \
     -d '{"identifier": "ali@example.com", "password": "S3curePassw0rd!"}'

# deposit 250.75 EGP (run it twice: the second call returns 200 with "replayed": true)
curl -s -X POST http://localhost:8000/api/v1/wallets/7/deposit/ \
     -H "Authorization: Bearer <access>" -H "Content-Type: application/json" \
     -H "Idempotency-Key: 6b3d2f0a-6a58-4a39-9f7e-2c6d3f9a1e11" \
     -d '{"amount": "250.75"}'
```

```json
{
  "transaction": {
    "id": 12,
    "transaction_type": "deposit",
    "amount": "250.75",
    "amount_minor": 25075,
    "status": "completed",
    "workflow_state": "completed",
    "description": "Deposit via API",
    "reversal_of_id": null,
    "created_at": "2026-12-08T22:31:04.123456+02:00"
  },
  "replayed": false,
  "balance": "250.75",
  "balance_minor": 25075,
  "fee": "0.00",
  "fee_minor": 0
}
```

### All endpoints

| Method | Path                                      | Who       | What it does                                              |
| ------ | ----------------------------------------- | --------- | --------------------------------------------------------- |
| POST   | `/auth/login/`                            | Public    | Log in with email or phone                                |
| POST   | `/auth/logout/`                           | Public    | Log out                                                   |
| POST   | `/auth/refresh/`                          | Public    | Get a new access token                                    |
| POST   | `/auth/register/`                         | Public    | Register a new customer                                   |
| GET    | `/users/me/`                              | Logged in | Get my profile                                            |
| PUT    | `/users/me/`                              | Logged in | Update my profile (customers)                             |
| POST   | `/users/me/change-password/`              | Logged in | Change my password                                        |
| GET    | `/wallets/me/`                            | Logged in | My wallet and balance                                     |
| GET    | `/wallets/{wallet_id}/`                   | Logged in | Get a wallet and its balance (owner or admin)             |
| GET    | `/wallets/{wallet_id}/history/`           | Logged in | Wallet transaction history, newest first (owner or admin) |
| POST   | `/wallets/{wallet_id}/deposit/`           | Customer  | Deposit into my wallet                                    |
| POST   | `/wallets/{wallet_id}/transfer/`          | Customer  | Transfer from my wallet to another wallet                 |
| POST   | `/wallets/{wallet_id}/withdraw/`          | Customer  | Withdraw from my wallet                                   |
| GET    | `/wallets/{wallet_id}/statement/`         | Logged in | Wallet statement (JSON)                                   |
| GET    | `/wallets/{wallet_id}/statement/csv/`     | Logged in | Wallet statement (CSV download)                           |
| GET    | `/notifications/`                         | Logged in | My notifications, newest first                            |
| POST   | `/notifications/{notification_id}/read/`  | Logged in | Mark a notification as read                               |
| GET    | `/intents/`                               | Admin     | List all intents (admin)                                  |
| POST   | `/intents/`                               | Customer  | Create an intent (customer)                               |
| POST   | `/intents/{intent_id}/transition/`        | Admin     | Move an intent to a new state (admin)                     |
| GET    | `/customers/`                             | Admin     | List or search customers                                  |
| PATCH  | `/customers/{user_id}/status/`            | Admin     | Activate or deactivate a customer                         |
| POST   | `/wallets/`                               | Admin     | Create a wallet for a customer that has none              |
| GET    | `/ledger-entries/`                        | Admin     | List all wallet ledger entries                            |
| GET    | `/transactions/`                          | Admin     | List all transactions                                     |
| GET    | `/transactions/export/`                   | Admin     | Export all transactions (CSV download)                    |
| POST   | `/transactions/{transaction_id}/reverse/` | Admin     | Reverse a transaction                                     |
| GET    | `/policies/`                              | Admin     | List transaction limits and fees                          |
| PUT    | `/policies/{key}/`                        | Admin     | Change a limit or fee                                     |
| GET    | `/accounting/reconciliations/`            | Admin     | List past reconciliation runs                             |
| POST   | `/accounting/reconciliations/`            | Admin     | Run a reconciliation now                                  |
| GET    | `/accounting/trial-balance/`              | Admin     | Trial balance (total debits must equal total credits)     |
| GET    | `/audit-logs/`                            | Admin     | Audit trail, newest first                                 |

---

## Getting started

### On your computer

Needs Python 3.12+ and PostgreSQL 16.

```bash
# 1. dependencies
python -m venv .venv
.venv\Scripts\activate                  # Windows      (macOS/Linux: source .venv/bin/activate)

# 2. database: create an empty one (pgAdmin, or:  psql -U postgres -c "CREATE DATABASE ewallet;")
python manage.py migrate

# 3. first admin (type the phone in international format, e.g. +201012345678; password 12+ characters)
python manage.py createsuperuser

# 4. run
python manage.py runserver
```

Open http://127.0.0.1:8000/api/docs/. In Swagger: register, log in, click **Authorize**, paste the
`access` token, and try the endpoints.

---

## Configuration

Values come from environment variables, or from a `.env` file next to `manage.py` (real environment
variables win).

| Variable               | Required | Default               | Meaning                                                                                        |
| ---------------------- | -------- | --------------------- | ---------------------------------------------------------------------------------------------- |
| `SECRET_KEY`           | **yes**  |                       | Django's signing key. Generate: `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG`                | no       | `False`               | `True` only on your own computer                                                               |
| `ALLOWED_HOSTS`        | no       | `localhost,127.0.0.1` | comma-separated host names the server answers to                                               |
| `CSRF_TRUSTED_ORIGINS` | no       | empty                 | comma-separated origins (only needed for the admin site behind a proxy)                        |
| `DB_NAME`              | no       | `ewallet`             | database name                                                                                  |
| `DB_USER`              | no       | `postgres`            | database user                                                                                  |
| `DB_PASSWORD`          | **yes**  |                       | database password                                                                              |
| `DB_HOST`              | no       | `localhost`           | database host (`db` inside Docker Compose)                                                     |
| `DB_PORT`              | no       | `5432`                | database port                                                                                  |
| `HTTPS_ENABLED`        | no       | `False`               | set `True` only when served over HTTPS: enables redirect, secure cookies, HSTS                 |

Avoid `$`, `#` and quotes in values, because `.env` parsers

Check a production-like configuration with:
`DEBUG=False HTTPS_ENABLED=True python manage.py check --deploy`

---

## Running the tests

```bash
python manage.py test                    # everything (about 140 tests, a few seconds)
python manage.py test transactions       # one app
python manage.py test --parallel 4       # faster on big machines
```

Tests run in their **own temporary database** (`test_<DB_NAME>`), so they never touch real data
(the database user needs permission to create databases; the default `postgres` user has it).

What is covered:

- **Unit tests** for money, validators, idempotency fingerprints
- **Service tests** for every business rule: registration, login, limits, fees, transfers,
  reversals, intents, statements, reconciliation (including a deliberately tampered ledger)
- **API tests** for status codes, permissions, error format, pagination, CSV downloads, token
  rotation and revocation, deactivation, login throttling
- **Database tests**: the append-only triggers block updates and deletes, even raw SQL
- **Concurrency tests** with real parallel threads: no overdraft, one posting per idempotency key, no deadlock

Coverage report (optional): `pip install coverage`, then
`coverage run manage.py test` and `coverage report`.

---

## Security

- Passwords are hashed (Django's PBKDF2-SHA256); the minimum length is 12; login by an unknown user
  takes the same time as a wrong password (no account probing).
- JWT: access token 15 min; refresh tokens rotate and old ones are blacklisted; **changing a password
  revokes every older token**; deactivating a customer blocks their token on the very next request.
- Login is limited to 10 attempts per minute per address.
- Secrets live in the environment, not in the code or in git.
- Permissions are checked twice: by DRF permission classes in the views and again inside the services.
- A transfer response never reveals the receiver's balance.
- Every error carries a correlation id, but never a stack trace (`DEBUG=False`).
- `HTTPS_ENABLED=True` turns on the HTTPS redirect, secure cookies and HSTS.
- The append-only tables are protected by database triggers (below).

Not included: CORS (add `django-cors-headers` when a browser frontend exists), email/SMS, and
database role separation (see Limitations).

---

## Operations and maintenance

**Logs** are one JSON object per line, for example:

```json
{
  "timestamp": "2026-12-08 22:31:04,120",
  "level": "INFO",
  "logger": "ewallet",
  "event": "financial_operation_completed",
  "correlation_id": "5f0c6c1e-...",
  "transaction_id": 12,
  "wallet_id": 7,
  "result_code": "TRANSACTION_COMPLETED",
  "operation": "deposit"
}
```

A client can send its own `X-Correlation-ID` header; the same id appears in the response header,
every log line and the `correlation_id` column of the audit rows, so one request can be followed everywhere.

**Append-only tables.** `core/migrations/0001_append_only_triggers.py` installs a trigger on
`transactions_transaction`, `transactions_ledgerentry`, `transactions_transactionstateevent`,
`transactions_transactionintentevent`, `accounting_journalline` and `audit_auditlog`. Any `UPDATE` or
`DELETE` fails with `Table "..." is append-only`, whoever runs it. Inserts are unaffected.
If a database administrator ever has to repair data, the trigger must be disabled for the duration
(and the repair recorded):

```sql
ALTER TABLE transactions_ledgerentry DISABLE TRIGGER transactions_ledgerentry_append_only;
-- ... carefully repair ...
ALTER TABLE transactions_ledgerentry ENABLE TRIGGER transactions_ledgerentry_append_only;
```

**Reconciliation.** `POST /api/v1/accounting/reconciliations/` (admin) checks that the wallet
sub-ledger and the general ledger agree, and stores the result. Run it regularly.

**Expired refresh tokens** accumulate in the database; clean them with
`python manage.py flushexpiredtokens` (for example from a daily scheduled job).

**Backups.** The database is the system of record: back it up (`pg_dump`) and test restoring it.

---

## From the desktop app to the API

| Desktop console action                 | API                                                                   |
| -------------------------------------- | --------------------------------------------------------------------- |
| Register / Login / Logout              | `POST /auth/register/`, `/auth/login/`, `/auth/logout/`               |
| View balance                           | `GET /wallets/me/`                                                    |
| Deposit / Withdraw / Transfer          | `POST /wallets/{id}/deposit/`, `/withdraw/`, `/transfer/`             |
| Transaction history                    | `GET /wallets/{id}/history/`                                          |
| Export statement (CSV)                 | `GET /wallets/{id}/statement/csv/` (JSON: `/statement/`)              |
| View / update profile, change password | `GET`/`PUT /users/me/`, `POST /users/me/change-password/`             |
| Notifications                          | `GET /notifications/`, `POST /notifications/{id}/read/`               |
| Create transaction intent              | `POST /intents/`                                                      |
| List / search customers                | `GET /customers/?search=`                                             |
| Activate / deactivate customer         | `PATCH /customers/{id}/status/`                                       |
| View transactions / ledger             | `GET /transactions/`, `GET /ledger-entries/`                          |
| Export transaction report              | `GET /transactions/export/`                                           |
| Reverse a transaction                  | `POST /transactions/{id}/reverse/`                                    |
| Update policy                          | `PUT /policies/{key}/`                                                |
| Reconciliation / trial balance         | `POST /accounting/reconciliations/`, `GET /accounting/trial-balance/` |
| View audit logs                        | `GET /audit-logs/`                                                    |
| View / transition intents              | `GET /intents/`, `POST /intents/{id}/transition/`                     |

Differences worth knowing: the console's session and `Result` objects became JWT tokens and
`ServiceError` exceptions; "create the first admin" became `createsuperuser`; file exports are now
HTTP downloads; SQLite's `BEGIN IMMEDIATE` became PostgreSQL row locks; SQLite triggers became
PostgreSQL triggers; "today" for daily limits follows Cairo time instead of UTC.

---
