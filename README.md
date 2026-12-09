# E-Wallet_Django

A REST API for a digital wallet: customers register, hold an EGP balance, deposit, withdraw and
transfer money; admins manage customers, reverse transactions, set limits and fees, and check that
the books balance. Built with
**Django REST Framework** and **PostgreSQL**, documented with **Swagger (OpenAPI)**.

The code follows a layered architecture and a number of well-known design patterns (listed below),
and the rules that matter most for money (no double-spending, safe retries, an unchangeable
ledger) are enforced by the database as well as by the code.

---
