from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import Sum

from accounting import services as accounting_services
from accounting.models import AccountCode, JournalLine
from accounts.models import UserStatus
from audit import services as audit_services
from core.access import authorize_wallet, require_admin
from core.exceptions import BusinessRuleViolation, Conflict, Forbidden, InvalidInput, NotFound
from core.idempotency import request_fingerprint
from core.money import MAX_MINOR, format_money, to_minor_units
from core.observability import log_event
from notifications import services as notification_services
from notifications.models import NotificationType
from policies import services as policy_services
from wallets import services as wallet_services
from wallets.models import Wallet

from .models import (
    LedgerEntry, Transaction, TransactionStateEvent, TransactionType,
    TransactionWorkflow, WorkflowState,
)


@dataclass(frozen=True)
class PostingResult:
    transaction: Transaction
    # True = a retry; nothing new was posted
    replayed: bool
    # acting wallet's balance afterwards
    balance_minor: int | None = None
    fee_minor: int = 0                            # transfers only
    receiver_balance_minor: int | None = None     # transfers only


# helpers
def _clean_key(key) -> str:
    if not isinstance(key, str) or not key.strip():
        raise InvalidInput("An idempotency key is required.",
                           code="IDEMPOTENCY_KEY_REQUIRED")
    key = key.strip()
    if len(key) > 100:
        raise InvalidInput("Idempotency key is too long (max 100 characters).",
                           code="INVALID_IDEMPOTENCY_KEY")
    return key


def _lock_wallets(wallet_ids) -> dict:
    """
    Lock the wallet rows (always in id order, so two requests can never deadlock).
    While we hold the lock nobody else can spend from these wallets, so the balance
    check that follows cannot be raced. This replaces SQLite's BEGIN IMMEDIATE.
    """
    locked = (
        Wallet.objects.select_for_update(of=("self",))
        .select_related("user")
        .filter(pk__in=sorted(set(wallet_ids)))
        .order_by("pk")
    )
    return {w.pk: w for w in locked}


def _require_wallet(wallets: dict, wallet_id) -> Wallet:
    wallet = wallets.get(wallet_id)
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    return wallet


def _require_active_owner(wallet) -> None:
    if wallet.user.status != UserStatus.ACTIVE:
        raise Forbidden("This account is inactive.", code="ACCOUNT_INACTIVE")


def _find_replay(key, fingerprint):
    """None = new request. A Transaction = safe retry. Raises Conflict if the key is reused
    for a different request."""
    existing = Transaction.objects.filter(idempotency_key=key).first()
    if existing is None:
        return None
    if existing.request_hash != fingerprint:
        raise Conflict("This key was already used for a different request.",
                       code="IDEMPOTENCY_CONFLICT")
    return existing


def _create_transaction(*, key, fingerprint, kind, amount_minor, description, actor,
                        reversal_of=None) -> Transaction:
    try:
        tx = Transaction.objects.create(
            idempotency_key=key, request_hash=fingerprint, transaction_type=kind,
            amount_minor=amount_minor, description=description, reversal_of=reversal_of,
        )
    except IntegrityError:
        raise Conflict("A conflicting request is already being processed.",
                       code="IDEMPOTENCY_CONFLICT")
    TransactionWorkflow.objects.create(
        transaction=tx, state=WorkflowState.COMPLETED)
    TransactionStateEvent.objects.create(
        transaction=tx, old_state=None, new_state=WorkflowState.COMPLETED,
        actor=actor, reason="Financial transaction posted",
    )
    return tx


def _add_ledger(tx, wallet_id, amount_minor) -> None:
    LedgerEntry.objects.create(
        transaction=tx, wallet_id=wallet_id, amount_minor=amount_minor)


def _fee_of(tx) -> int:
    """Fee of an already-posted transfer, derived from its ledger entries."""
    if tx.transaction_type != TransactionType.TRANSFER:
        return 0
    out = LedgerEntry.objects.filter(transaction=tx, amount_minor__lt=0).aggregate(
        s=Sum("amount_minor"))["s"] or 0
    return -int(out) - tx.amount_minor


# deposit / withdraw
def deposit(*, actor, wallet_id, amount, idempotency_key) -> PostingResult:
    return _post_single(actor=actor, wallet_id=wallet_id, amount=amount,
                        idempotency_key=idempotency_key, kind=TransactionType.DEPOSIT.value)


def withdraw(*, actor, wallet_id, amount, idempotency_key) -> PostingResult:
    return _post_single(actor=actor, wallet_id=wallet_id, amount=amount,
                        idempotency_key=idempotency_key, kind=TransactionType.WITHDRAWAL.value)


def _post_single(*, actor, wallet_id, amount, idempotency_key, kind) -> PostingResult:
    key = _clean_key(idempotency_key)
    minor = to_minor_units(amount)
    fingerprint = request_fingerprint(kind, [wallet_id], minor)

    with transaction.atomic():
        wallet = _require_wallet(_lock_wallets([wallet_id]), wallet_id)
        authorize_wallet(wallet, actor)
        _require_active_owner(wallet)

        existing = _find_replay(key, fingerprint)
        if existing:
            return PostingResult(existing, True, wallet_services.get_balance_minor(wallet.pk))

        policy_services.validate_transaction(
            kind=kind, amount_minor=minor, wallet=wallet)
        if kind == TransactionType.WITHDRAWAL:
            balance = wallet_services.get_balance_minor(wallet.pk)
            if balance < minor:
                raise BusinessRuleViolation("Insufficient wallet balance.",
                                            code="INSUFFICIENT_FUNDS",
                                            data={"balance_minor": balance})

        tx = _create_transaction(key=key, fingerprint=fingerprint, kind=kind,
                                 amount_minor=minor, description=f"{kind.title()} via API",
                                 actor=actor)
        if kind == TransactionType.DEPOSIT:
            _add_ledger(tx, wallet.pk, minor)
            lines = [
                {"account_code": AccountCode.CASH, "debit": minor},
                {"account_code": AccountCode.WALLET_LIABILITY,
                    "wallet_id": wallet.pk, "credit": minor},
            ]
        else:
            _add_ledger(tx, wallet.pk, -minor)
            lines = [
                {"account_code": AccountCode.WALLET_LIABILITY,
                    "wallet_id": wallet.pk, "debit": minor},
                {"account_code": AccountCode.CASH, "credit": minor},
            ]
        accounting_services.post_journal(tx=tx, lines=lines)
        notification_services.enqueue(
            user_id=wallet.user_id, notification_type=NotificationType(
                kind.upper()),
            title=f"{kind.title()} completed",
            message=f"Your {kind} of {format_money(minor)} was completed.", transaction=tx,
        )
        audit_services.record(actor=actor, action=f"{kind.upper()}_POSTED",
                              entity_type="transaction", entity_id=tx.pk, new_value=minor)
        balance_after = wallet_services.get_balance_minor(wallet.pk)

    log_event("financial_operation_completed", transaction_id=tx.pk, wallet_id=wallet.pk,
              operation=kind, result_code="TRANSACTION_COMPLETED")
    return PostingResult(tx, False, balance_after)


# transfer
def transfer(*, actor, sender_wallet_id, receiver_wallet_id, amount, idempotency_key) -> PostingResult:
    key = _clean_key(idempotency_key)
    minor = to_minor_units(amount)
    if sender_wallet_id == receiver_wallet_id:
        raise InvalidInput(
            "You cannot transfer to your own wallet.", code="SAME_WALLET")
    fingerprint = request_fingerprint(
        "transfer", [sender_wallet_id, receiver_wallet_id], minor)

    with transaction.atomic():
        wallets = _lock_wallets([sender_wallet_id, receiver_wallet_id])
        sender = _require_wallet(wallets, sender_wallet_id)
        receiver = _require_wallet(wallets, receiver_wallet_id)
        authorize_wallet(sender, actor)
        if sender.user.status != UserStatus.ACTIVE or receiver.user.status != UserStatus.ACTIVE:
            raise Forbidden("Both accounts must be active.",
                            code="ACCOUNT_INACTIVE")

        existing = _find_replay(key, fingerprint)
        if existing:
            return PostingResult(
                existing, True, wallet_services.get_balance_minor(sender.pk),
                fee_minor=_fee_of(existing),
                receiver_balance_minor=wallet_services.get_balance_minor(
                    receiver.pk),
            )

        policy_services.validate_transaction(kind=TransactionType.TRANSFER.value,
                                             amount_minor=minor, wallet=sender)
        fee = policy_services.calculate_transfer_fee(minor)
        if fee < 0 or minor + fee > MAX_MINOR:
            raise BusinessRuleViolation("Configured fee exceeds the supported monetary range.",
                                        code="INVALID_FEE_POLICY")
        total = minor + fee
        sender_balance = wallet_services.get_balance_minor(sender.pk)
        if sender_balance < total:
            raise BusinessRuleViolation(
                "Insufficient wallet balance.", code="INSUFFICIENT_FUNDS",
                data={"balance_minor": sender_balance, "required_minor": total})

        tx = _create_transaction(
            key=key, fingerprint=fingerprint, kind=TransactionType.TRANSFER.value,
            amount_minor=minor, actor=actor,
            description=f"Transfer from wallet {sender.pk} to {receiver.pk}")
        _add_ledger(tx, sender.pk, -total)
        _add_ledger(tx, receiver.pk, minor)
        lines = [
            {"account_code": AccountCode.WALLET_LIABILITY,
                "wallet_id": sender.pk, "debit": minor},
            {"account_code": AccountCode.WALLET_LIABILITY,
                "wallet_id": receiver.pk, "credit": minor},
        ]
        if fee:
            lines += [
                {"account_code": AccountCode.WALLET_LIABILITY,
                    "wallet_id": sender.pk, "debit": fee},
                {"account_code": AccountCode.FEE_REVENUE,
                    "wallet_id": sender.pk, "credit": fee},
            ]
        accounting_services.post_journal(tx=tx, lines=lines)
        notification_services.enqueue(
            user_id=sender.user_id, notification_type=NotificationType.TRANSFER_SENT,
            title="Transfer sent",
            message=f"You sent {format_money(minor)}; fee {format_money(fee)}.", transaction=tx)
        notification_services.enqueue(
            user_id=receiver.user_id, notification_type=NotificationType.TRANSFER_RECEIVED,
            title="Money received", message=f"You received {format_money(minor)}.", transaction=tx)
        audit_services.record(actor=actor, action="TRANSFER_POSTED", entity_type="transaction",
                              entity_id=tx.pk, new_value=minor, reason=f"fee_minor={fee}")
        sender_after = wallet_services.get_balance_minor(sender.pk)
        receiver_after = wallet_services.get_balance_minor(receiver.pk)

    log_event("transfer_completed", transaction_id=tx.pk, wallet_id=sender.pk,
              operation="transfer", result_code="TRANSFER_COMPLETED")
    return PostingResult(tx, False, sender_after, fee_minor=fee, receiver_balance_minor=receiver_after)


# reversal (admin only)
def reverse(*, actor, transaction_id, idempotency_key, reason="Administrative reversal") -> PostingResult:
    """Post an offsetting transaction. The original is never edited (except its workflow state)."""
    require_admin(actor)
    key = _clean_key(idempotency_key)
    reason = (reason or "").strip() or "Administrative reversal"
    fingerprint = request_fingerprint(
        "reversal", [transaction_id], 1, {"reason": reason})

    with transaction.atomic():
        original = Transaction.objects.filter(pk=transaction_id).first()
        if original is None:
            raise NotFound("Original transaction not found.",
                           code="TRANSACTION_NOT_FOUND")
        entries = list(LedgerEntry.objects.filter(transaction=original))
        wallets = _lock_wallets([e.wallet_id for e in entries])

        existing = _find_replay(key, fingerprint)
        if existing:
            return PostingResult(existing, True)

        if original.transaction_type == TransactionType.REVERSAL:
            raise BusinessRuleViolation("A reversal transaction cannot itself be reversed.",
                                        code="INVALID_REVERSAL")
        if Transaction.objects.filter(reversal_of=original).exists():
            raise Conflict(
                "This transaction has already been reversed.", code="ALREADY_REVERSED")
        if not entries:
            raise BusinessRuleViolation("Original transaction has no wallet ledger entries.",
                                        code="LEDGER_MISSING")
        for entry in entries:  # whoever received money must still have it
            if entry.amount_minor > 0:
                balance = wallet_services.get_balance_minor(entry.wallet_id)
                if balance < entry.amount_minor:
                    raise BusinessRuleViolation(
                        "A recipient wallet no longer has sufficient funds for reversal.",
                        code="REVERSAL_INSUFFICIENT_FUNDS",
                        data={"wallet_id": entry.wallet_id, "balance_minor": balance,
                              "required_minor": entry.amount_minor})

        reversal = _create_transaction(
            key=key, fingerprint=fingerprint, kind=TransactionType.REVERSAL.value,
            amount_minor=original.amount_minor, actor=actor, reversal_of=original,
            description=f"Reversal of transaction {original.pk}: {reason}")
        for entry in entries:
            _add_ledger(reversal, entry.wallet_id, -entry.amount_minor)

        mirrored = []  # same accounts, debit and credit swapped
        for line in JournalLine.objects.filter(transaction=original):
            item = {"account_code": line.account_code,
                    "wallet_id": line.wallet_id}
            if line.debit_minor:
                item["credit"] = line.debit_minor
            else:
                item["debit"] = line.credit_minor
            mirrored.append(item)
        if mirrored:
            accounting_services.post_journal(tx=reversal, lines=mirrored)

        workflow = TransactionWorkflow.objects.select_for_update().get(transaction=original)
        if workflow.state != WorkflowState.COMPLETED:
            raise Conflict(
                "This transaction has already been reversed.", code="ALREADY_REVERSED")
        workflow.state = WorkflowState.REVERSED
        workflow.save()
        TransactionStateEvent.objects.create(
            transaction=original, old_state=WorkflowState.COMPLETED,
            new_state=WorkflowState.REVERSED, actor=actor, reason=reason)
        audit_services.record(actor=actor, action="TRANSACTION_REVERSED", entity_type="transaction",
                              entity_id=original.pk, old_value="completed", new_value="reversed",
                              reason=reason)
        for wallet in wallets.values():
            notification_services.enqueue(
                user_id=wallet.user_id, notification_type=NotificationType.TRANSACTION_REVERSED,
                title="Transaction reversed", message=f"Transaction {original.pk} was reversed.",
                transaction=reversal)

    log_event("transaction_reversed", transaction_id=reversal.pk, operation="reversal",
              result_code="REVERSAL_COMPLETED")
    return PostingResult(reversal, False)


# admin read queries
def list_transactions(*, actor):
    require_admin(actor)
    return Transaction.objects.select_related("workflow")


def list_ledger_entries(*, actor):
    require_admin(actor)
    return LedgerEntry.objects.select_related("transaction").order_by("-id")

# transfer preview (changes nothing)
@dataclass(frozen=True)
class TransferQuote:
    amount_minor: int
    fee_minor: int
    total_minor: int                     # amount + fee: what the sender pays
    balance_minor: int                   # the sender's balance right now
    balance_after_minor: int | None      # None when the transfer would not be allowed
    can_transfer: bool
    problem: dict | None                 # {"code": ..., "message": ...} when can_transfer is False


def quote_transfer(*, actor, sender_wallet_id, receiver_wallet_id, amount) -> TransferQuote:
    """
    "What would this transfer cost?" for the confirmation screen. It writes NOTHING.
    Mistakes in the request raise errors, exactly like a real transfer. Rules that depend on the
    current situation (limits, balance) are reported inside the quote with can_transfer = False.
    """
    minor = to_minor_units(amount)
    if sender_wallet_id == receiver_wallet_id:
        raise InvalidInput("You cannot transfer to your own wallet.", code="SAME_WALLET")
    wallets = {
        w.pk: w
        for w in Wallet.objects.select_related("user").filter(pk__in=[sender_wallet_id, receiver_wallet_id])
    }
    sender = _require_wallet(wallets, sender_wallet_id)
    receiver = _require_wallet(wallets, receiver_wallet_id)
    authorize_wallet(sender, actor)
    if sender.user.status != UserStatus.ACTIVE or receiver.user.status != UserStatus.ACTIVE:
        raise Forbidden("Both accounts must be active.", code="ACCOUNT_INACTIVE")

    fee = policy_services.calculate_transfer_fee(minor)
    total = minor + fee
    balance = wallet_services.get_balance_minor(sender.pk)
    problem = None
    try:
        policy_services.validate_transaction(
            kind=TransactionType.TRANSFER.value, amount_minor=minor, wallet=sender)
        if fee < 0 or total > MAX_MINOR:
            raise BusinessRuleViolation("Configured fee exceeds the supported monetary range.",
                                        code="INVALID_FEE_POLICY")
        if balance < total:
            raise BusinessRuleViolation("Insufficient wallet balance.", code="INSUFFICIENT_FUNDS")
    except BusinessRuleViolation as exc:
        problem = {"code": exc.code, "message": exc.message}
    return TransferQuote(
        amount_minor=minor, fee_minor=fee, total_minor=total, balance_minor=balance,
        balance_after_minor=None if problem else balance - total,
        can_transfer=problem is None, problem=problem,
    )