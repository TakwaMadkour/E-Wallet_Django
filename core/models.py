from django.db import models


class ImmutableRecordError(Exception):
    """Raised when code tries to change or delete a record that must never change."""


class ImmutableModel(models.Model):
    """
    Base class for append-only records (ledger, journal, audit trail...).

    A row can be created once, but never updated or deleted through the ORM.
    To correct a mistake you post a new, offsetting record (e.g. a reversal).
    """

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableRecordError(
                f"{self.__class__.__name__} records are immutable and cannot be updated."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError(
            f"{self.__class__.__name__} records are immutable and cannot be deleted."
        )
