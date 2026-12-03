import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.payments.models import WebhookEvent
from apps.payments.services import deliver_event


class Command(BaseCommand):
    help = "Livre les webhooks sortants en attente (retries exponentiels). --loop pour un worker permanent."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--interval", type=int, default=15)

    def handle(self, *args, **opts):
        while True:
            due = WebhookEvent.objects.filter(status=WebhookEvent.PENDING, next_attempt_at__lte=timezone.now())[:100]
            n = 0
            for ev in due:
                deliver_event(ev)
                n += 1
            if n:
                self.stdout.write(f"{n} événement(s) traité(s)")
            if not opts["loop"]:
                break
            time.sleep(opts["interval"])
