from django.db import transaction
from django.db.models import Sum

from .models import Entry, Journal, LedgerAccount


class UnbalancedJournal(Exception):
    pass


def get_account(code, name, type_):
    acc, _ = LedgerAccount.objects.get_or_create(code=code, defaults={"name": name, "type": type_})
    return acc


@transaction.atomic
def post_journal(*, source_type, source_id, memo, currency, lines):
    """lines = [(LedgerAccount, debit, credit), ...]. Idempotent par (source_type, source_id)."""
    existing = Journal.objects.filter(source_type=source_type, source_id=source_id).first()
    if existing:
        return existing
    lines = [l for l in lines if l[1] or l[2]]
    debit = sum(l[1] for l in lines)
    credit = sum(l[2] for l in lines)
    if debit != credit or debit <= 0:
        raise UnbalancedJournal(f"Journal déséquilibré : débit={debit} crédit={credit}")
    journal = Journal.objects.create(source_type=source_type, source_id=source_id, memo=memo, currency=currency)
    for account, d, c in lines:
        Entry.objects.create(journal=journal, account=account, debit=d, credit=c, currency=currency)
    return journal


def account_balance(account, currency):
    """Solde créditeur (crédits - débits) d'un compte pour une devise."""
    agg = Entry.objects.filter(account=account, currency=currency).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (agg["c"] or 0) - (agg["d"] or 0)
