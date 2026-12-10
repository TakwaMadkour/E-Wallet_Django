from django.db import migrations

# Tables whose rows must never change after they are written (the immutable ledger/journal/audit).
# The Python class `core.models.ImmutableModel` blocks edits made through Django; these database
# triggers block EVERYTHING else too (QuerySet.update(), QuerySet.delete(), raw SQL, pgAdmin...).
APPEND_ONLY_TABLES = [
    "transactions_transaction",
    "transactions_ledgerentry",
    "transactions_transactionstateevent",
    "transactions_transactionintentevent",
    "accounting_journalline",
    "audit_auditlog",
]

CREATE_FUNCTION = """
CREATE OR REPLACE FUNCTION ewallet_forbid_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Table "%" is append-only: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;
"""
DROP_FUNCTION = "DROP FUNCTION IF EXISTS ewallet_forbid_change();"


def trigger_operations():
    operations = [migrations.RunSQL(
        CREATE_FUNCTION, reverse_sql=DROP_FUNCTION)]
    for table in APPEND_ONLY_TABLES:
        operations.append(migrations.RunSQL(
            sql=(f'CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON "{table}" '
                 f'FOR EACH ROW EXECUTE FUNCTION ewallet_forbid_change();'),
            reverse_sql=f'DROP TRIGGER IF EXISTS {table}_append_only ON "{table}";',
        ))
    return operations


class Migration(migrations.Migration):
    # The tables must exist before we attach triggers to them.
    dependencies = [
        ("transactions", "0001_initial"),
        ("accounting", "0001_initial"),
        ("audit", "0001_initial"),
    ]

    operations = trigger_operations()
