from django.apps import AppConfig
from django.db.backends.signals import connection_created

from .db import register_sqlite_unicode_lower


class CoreConfig(AppConfig):
    name = 'core'

    def ready(self):
        connection_created.connect(register_sqlite_unicode_lower)
