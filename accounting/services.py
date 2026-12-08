from collections import defaultdict

from django.db import connection, transaction
from django.db.models import Sum

from core.access import require_admin
from transactions.models import LedgerEntry, Transaction, TransactionType
from wallets.models import Wallet

from .models import AccountCode, JournalLine, ReconciliationRun, ReconciliationStatus


def post_journal(*, tx, lines) -> None:
    """
    Post balanced double-entry lines for a transaction.
    Each line: {"account_code": ..., "wallet_id": optional, "debit": n}  OR  {... "credit": n}.
    Raises ValueError (a programming error, not a user error) if the entry is unbalanced.
    """
    if not lines or sum(int(x.get("debit", 0)) for x in lines) != sum(int(x.get("credit", 0)) for x in lines):
        raise ValueError("Journal entry is not balanced.")
    objects = []
    for line in lines:
        debit, credit = int(line.get("debit", 0)), int(line.get("credit", 0))
        if debit < 0 or credit < 0 or (debit == 0) == (credit == 0):
            raise ValueError(
                "Each journal line must contain either a positive debit or credit.")
        objects.append(JournalLine(
            transaction=tx, account_code=line["account_code"],
            wallet_id=line.get("wallet_id"), debit_minor=debit, credit_minor=credit,
        ))
    JournalLine.objects.bulk_create(objects)


def trial_balance(*, actor) -> dict:
    require_admin(actor)
    rows = (
        JournalLine.objects.values("account_code")
        .annotate(total_debit=Sum("debit_minor"), total_credit=Sum("credit_minor"))
        .order_by("account_code")
    )
    accounts = [
        {"account_code": r["account_code"], "debit_minor": int(r["total_debit"]),
         "credit_minor": int(r["total_credit"])}
        for r in rows
    ]
    return {
        "accounts": accounts,
        "total_debits": sum(a["debit_minor"] for a in accounts),
        "total_credits": sum(a["credit_minor"] for a in accounts),
    }


def run_reconciliation(*, actor) -> ReconciliationRun:
    """
    Checks that (1) every journal entry is balanced, (2) every transaction has ledger +
    journal rows, (3) per transaction and per wallet the wallet sub-ledger equals the
    'wallet_liability' control account. Stores and returns the run.
    """
    require_admin(actor)
    # Read everything from ONE consistent snapshot, even while payments are being posted.
    outermost = not connection.in_atomic_block
    with transaction.atomic():
        if outermost and connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

        issues = []
        ledger = defaultdict(list)   # tx_id -> [(wallet_id, amount)]
        for tx_id, wallet_id, amount in LedgerEntry.objects.values_list(
            "transaction_id", "wallet_id", "amount_minor"
        ):
            ledger[tx_id].append((wallet_id, amount))
        # tx_id -> [(code, wallet_id, debit, credit)]
        journal = defaultdict(list)
        for tx_id, code, wallet_id, debit, credit in JournalLine.objects.values_list(
            "transaction_id", "account_code", "wallet_id", "debit_minor", "credit_minor"
        ):
            journal[tx_id].append((code, wallet_id, debit, credit))

        for tx_id, lines in journal.items():
            debits, credits = sum(x[2]
                                  for x in lines), sum(x[3] for x in lines)
            if debits != credits or len(lines) < 2:
                issues.append({"type": "UNBALANCED_JOURNAL", "transaction_id": tx_id,
                               "debits": debits, "credits": credits})

        for tx_id, tx_type in Transaction.objects.values_list("id", "transaction_type"):
            entries, lines = ledger.get(tx_id, []), journal.get(tx_id, [])
            if not entries:
                issues.append({"type": "MISSING_WALLET_LEDGER",
                              "transaction_id": tx_id})
            if not lines:
                issues.append({"type": "MISSING_JOURNAL",
                              "transaction_id": tx_id})
            if tx_type in (TransactionType.DEPOSIT, TransactionType.WITHDRAWAL) and len(entries) != 1:
                issues.append({"type": "INVALID_LEDGER_ENTRY_COUNT", "transaction_id": tx_id,
                               "count": len(entries)})
            wallet_ids = {e[0] for e in entries}
            wallet_ids |= {l[1] for l in lines if l[0] ==
                           AccountCode.WALLET_LIABILITY and l[1] is not None}
            for wid in wallet_ids:
                sub = sum(a for w, a in entries if w == wid)
                net = sum(c - d for code, w, d, c in lines
                          if code == AccountCode.WALLET_LIABILITY and w == wid)
                if sub != net:
                    issues.append({"type": "TRANSACTION_WALLET_JOURNAL_MISMATCH",
                                   "transaction_id": tx_id, "wallet_id": wid,
                                   "subledger": sub, "journal_net": net})

        sub_by_wallet = defaultdict(int)
        for entries in ledger.values():
            for wid, amount in entries:
                sub_by_wallet[wid] += amount
        control_by_wallet = defaultdict(int)
        for lines in journal.values():
            for code, wid, debit, credit in lines:
                if code == AccountCode.WALLET_LIABILITY and wid is not None:
                    control_by_wallet[wid] += credit - debit
        for wid in Wallet.objects.values_list("id", flat=True):
            if sub_by_wallet[wid] != control_by_wallet[wid]:
                issues.append({"type": "WALLET_RECONCILIATION_MISMATCH", "wallet_id": wid,
                               "subledger": sub_by_wallet[wid],
                               "control_account": control_by_wallet[wid]})

        return ReconciliationRun.objects.create(
            status=ReconciliationStatus.PASSED if not issues else ReconciliationStatus.FAILED,
            discrepancies=issues,
        )


def list_reconciliation_runs(*, actor):
    require_admin(actor)
    return ReconciliationRun.objects.all()
