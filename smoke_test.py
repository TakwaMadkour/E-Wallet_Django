from django.db import transaction
from accounts import services as accounts
from accounts.models import User
from accounting import services as accounting
from audit import services as audit
from notifications import services as notifications
from policies import services as policies
from transactions import intents, statements
from transactions import services as trx
from wallets import services as wallets


class Rollback(Exception):
    pass


PW = "S3curePassw0rd!"
try:
    with transaction.atomic():  # everything below is undone at the end
        ali = accounts.register_customer(
            name="Ali", email="ali@test.com", phone="01012345678", password=PW)
        sara = accounts.register_customer(
            name="Sara", email="sara@test.com", phone="01112345678", password=PW)
        admin = User.objects.create_superuser(
            "admin@test.com", "Admin", "+201200000000", PW)

        r = trx.deposit(actor=ali, wallet_id=ali.wallet.pk,
                        amount="500", idempotency_key="s-1")
        print("1. deposit 500        -> balance (piastres):", r.balance_minor)
        r = trx.deposit(actor=ali, wallet_id=ali.wallet.pk,
                        amount="500", idempotency_key="s-1")
        print("2. same request again -> replayed:",
              r.replayed, "| balance still:", r.balance_minor)

        t = trx.transfer(actor=ali, sender_wallet_id=ali.wallet.pk, receiver_wallet_id=sara.wallet.pk,
                         amount="120.25", idempotency_key="s-2")
        print("3. transfer 120.25    -> Ali:", t.balance_minor,
              "| Sara:", t.receiver_balance_minor)

        trx.reverse(actor=admin, transaction_id=t.transaction.pk,
                    idempotency_key="s-3", reason="smoke test")
        print("4. admin reversal     -> Ali:", wallets.get_balance_minor(ali.wallet.pk),
              "| Sara:", wallets.get_balance_minor(sara.wallet.pk))

        it, created = intents.create_intent(actor=ali, wallet_id=ali.wallet.pk, operation="transfer",
                                            amount="10", idempotency_key="s-4",
                                            counterparty_wallet_id=sara.wallet.pk)
        it = intents.transition_intent(
            actor=admin, intent_id=it.pk, new_state="processing")
        print("5. intent             -> created:",
              created, "| state:", it.state)

        st = statements.build_statement(actor=ali, wallet_id=ali.wallet.pk)
        print("6. statement          ->",
              len(st["entries"]), "lines | closing:", st["closing_balance_minor"])

        tb = accounting.trial_balance(actor=admin)
        print("7. trial balance balanced:",
              tb["total_debits"] == tb["total_credits"])
        print("8. reconciliation     ->",
              accounting.run_reconciliation(actor=admin).status)
        print("9. policies:", len(policies.list_policies(actor=admin)),
              "| audit rows:", audit.list_logs(actor=admin).count(),
              "| Ali's notifications:", notifications.list_for_user(actor=ali).count())
        raise Rollback()
except Rollback:
    print("\nDone. Everything was rolled back, so your database is unchanged.")
