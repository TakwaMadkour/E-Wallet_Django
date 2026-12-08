import csv
import io

from django.db.models import BigIntegerField, Sum, Value
from django.db.models.functions import Coalesce

from accounting.models import AccountCode, JournalLine
from core.access import authorize_wallet, require_admin
from core.exceptions import InvalidInput, NotFound
from wallets.models import Wallet

from .models import LedgerEntry, Transaction, TransactionType

STATEMENT_COLUMNS = [
    "id", "transaction_id", "transaction_type", "created_at", "description",
    "amount_minor", "balance_after_minor", "transaction_amount_minor",
    "reversal_of_transaction_id", "effective_transaction_type",
]
REPORT_COLUMNS = [
    "id", "transaction_type", "amount_minor", "status", "workflow_state",
    "created_at", "description",
]


def build_statement(*, actor, wallet_id, start_date=None, end_date=None) -> dict:
    """
    Wallet statement: opening/closing balance, running balance per line and totals.
    start_date / end_date are datetime.date objects (or None). Days follow Cairo time.
    A reversal counts against the TYPE of the transaction it reverses.
    """
    wallet = Wallet.objects.filter(pk=wallet_id).first()
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    authorize_wallet(wallet, actor, allow_admin=True)
    if start_date and end_date and start_date > end_date:
        raise InvalidInput(
            "start_date cannot be after end_date.", code="INVALID_DATE_RANGE")

    entries_qs = (
        LedgerEntry.objects.filter(wallet=wallet)
        .select_related("transaction", "transaction__reversal_of")
        .order_by("id")
    )
    if start_date:
        entries_qs = entries_qs.filter(created_at__date__gte=start_date)
    if end_date:
        entries_qs = entries_qs.filter(created_at__date__lte=end_date)

    opening = 0
    if start_date:
        opening = int(LedgerEntry.objects.filter(
            wallet=wallet, created_at__date__lt=start_date
        ).aggregate(t=Coalesce(Sum("amount_minor"), Value(0), output_field=BigIntegerField()))["t"])

    running = opening
    deposits = withdrawals = incoming = outgoing = 0
    entries = []
    for entry in entries_qs:
        tx = entry.transaction
        amount = entry.amount_minor
        running += amount
        is_reversal = tx.reversal_of_id is not None
        effective_type = tx.reversal_of.transaction_type if is_reversal else tx.transaction_type

        if effective_type == TransactionType.DEPOSIT:
            deposits += amount
        elif effective_type == TransactionType.WITHDRAWAL:
            withdrawals -= amount
        elif effective_type == TransactionType.TRANSFER:
            direction = 1 if amount > 0 else -1
            net = tx.amount_minor
            if is_reversal:
                direction, net = -direction, -net
            if direction > 0:
                incoming += net
            else:
                outgoing += net

        entries.append({
            "id": entry.pk,
            "transaction_id": tx.pk,
            "transaction_type": tx.transaction_type,
            "effective_transaction_type": effective_type,
            "description": tx.description,
            "amount_minor": amount,
            "balance_after_minor": running,
            "transaction_amount_minor": tx.amount_minor,
            "reversal_of_transaction_id": tx.reversal_of_id,
            "created_at": entry.created_at,
        })

    fees_qs = JournalLine.objects.filter(
        account_code=AccountCode.FEE_REVENUE, wallet=wallet)
    if start_date:
        fees_qs = fees_qs.filter(transaction__created_at__date__gte=start_date)
    if end_date:
        fees_qs = fees_qs.filter(transaction__created_at__date__lte=end_date)
    fees = fees_qs.aggregate(c=Coalesce(Sum("credit_minor"), Value(0), output_field=BigIntegerField()),
                             d=Coalesce(Sum("debit_minor"), Value(0), output_field=BigIntegerField()))

    return {
        "wallet_id": wallet.pk,
        "currency": wallet.currency,
        "opening_balance_minor": opening,
        "closing_balance_minor": running,
        "totals": {
            "deposits_minor": deposits,
            "withdrawals_minor": withdrawals,
            "incoming_transfers_minor": incoming,
            "outgoing_transfers_minor": outgoing,
            "fees_paid_minor": int(fees["c"]) - int(fees["d"]),
        },
        "entries": entries,
    }


def statement_to_csv(statement: dict) -> str:
    """CSV text of a statement. The view sends it as a downloadable file."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=STATEMENT_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(statement["entries"])
    return buffer.getvalue()


def admin_report_to_csv(*, actor) -> str:
    """Admin only: every transaction as CSV text."""
    require_admin(actor)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=REPORT_COLUMNS)
    writer.writeheader()
    for tx in Transaction.objects.select_related("workflow").order_by("id"):
        writer.writerow({
            "id": tx.pk, "transaction_type": tx.transaction_type, "amount_minor": tx.amount_minor,
            "status": tx.status, "workflow_state": tx.workflow.state if hasattr(tx, "workflow") else "",
            "created_at": tx.created_at.isoformat(), "description": tx.description,
        })
    return buffer.getvalue()
