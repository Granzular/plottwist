from django.core.management.base import BaseCommand

from core.account_codes import cleanup


class Command(BaseCommand):
    help = "Remove expired Plottwist account requests and rate limit records."

    def handle(self, *args, **options):
        cleanup()
