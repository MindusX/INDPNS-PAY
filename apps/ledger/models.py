from django.db import models


class ImmutableError(Exception):
    """Les écritures comptabilisées ne se modifient ni ne se suppriment : on contre-passe."""


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, *a, **k):
        raise ImmutableError("Écritures immuables : utilisez une contre-écriture.")

    def delete(self):
        raise ImmutableError("Écritures immuables : utilisez une contre-écriture.")

    def bulk_update(self, *a, **k):
        raise ImmutableError("Écritures immuables : utilisez une contre-écriture.")


class LedgerAccount(models.Model):
    ASSET, LIABILITY, REVENUE, EXPENSE = "asset", "liability", "revenue", "expense"
    TYPES = [(ASSET, "Actif"), (LIABILITY, "Passif"), (REVENUE, "Produit"), (EXPENSE, "Charge")]
    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=200)
    type = models.CharField(max_length=12, choices=TYPES)

    def __str__(self):
        return self.code


class Journal(models.Model):
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=80)
    memo = models.CharField(max_length=255, blank=True)
    currency = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source_type", "source_id"], name="uniq_journal_source")]
        ordering = ["-id"]

    def save(self, *a, **k):
        if not self._state.adding:
            raise ImmutableError("Journal immuable.")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise ImmutableError("Journal immuable.")

    def __str__(self):
        return f"{self.source_type}:{self.source_id}"


class Entry(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.PROTECT, related_name="entries")
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="entries")
    debit = models.BigIntegerField(default=0)
    credit = models.BigIntegerField(default=0)
    currency = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "entries"

    def save(self, *a, **k):
        if not self._state.adding:
            raise ImmutableError("Écriture immuable.")
        if self.debit < 0 or self.credit < 0 or (self.debit and self.credit) or not (self.debit or self.credit):
            raise ValueError("Une écriture a un seul côté, strictement positif.")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise ImmutableError("Écriture immuable.")
