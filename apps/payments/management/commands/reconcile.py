import csv

from django.core.management.base import BaseCommand
from django.db.models import Sum

from apps.ledger.models import Entry
from apps.payments.models import Payment


class Command(BaseCommand):
    help = ("Rapprochement : (1) cohérence paiements/ledger ; (2) optionnel, comparaison avec un relevé PSP CSV "
            "(colonnes : provider_ref,amount,currency).")

    def add_arguments(self, parser):
        parser.add_argument("--psp-report", help="Chemin du CSV du PSP")

    def handle(self, *args, **opts):
        issues = 0
        # 1) Ledger équilibré globalement par devise
        for cur in Entry.objects.values_list("currency", flat=True).distinct():
            agg = Entry.objects.filter(currency=cur).aggregate(d=Sum("debit"), c=Sum("credit"))
            if (agg["d"] or 0) != (agg["c"] or 0):
                issues += 1
                self.stderr.write(f"[{cur}] ledger DÉSÉQUILIBRÉ : débit={agg['d']} crédit={agg['c']}")
        # 2) Créance PSP = paiements réussis - remboursements
        for row in Payment.objects.filter(status="succeeded").values("currency").annotate(a=Sum("amount"), r=Sum("refunded_amount")):
            expected = (row["a"] or 0) - (row["r"] or 0)
            agg = Entry.objects.filter(account__code="psp:receivable", currency=row["currency"]).aggregate(d=Sum("debit"), c=Sum("credit"))
            actual = (agg["d"] or 0) - (agg["c"] or 0)
            if expected != actual:
                issues += 1
                self.stderr.write(f"[{row['currency']}] écart créance PSP : attendu={expected} ledger={actual}")
        # 3) Relevé PSP
        if opts["psp_report"]:
            with open(opts["psp_report"], newline="") as f:
                for line in csv.DictReader(f):
                    p = Payment.objects.filter(provider_ref=line["provider_ref"]).first()
                    if not p:
                        issues += 1
                        self.stderr.write(f"Inconnu côté INDPNS : {line['provider_ref']}")
                    elif p.amount != int(line["amount"]) or p.currency != line["currency"].upper():
                        issues += 1
                        self.stderr.write(f"Écart montant/devise : {p.id} ({p.amount} {p.currency} vs {line['amount']} {line['currency']})")
        self.stdout.write(self.style.SUCCESS("Rapprochement OK, aucun écart.") if not issues else f"{issues} écart(s) à examiner.")
