from django.db.models.functions import Lower


def _unicode_lower(value):
    return value.lower() if value is not None else None


def register_sqlite_unicode_lower(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        connection.connection.create_function(
            "plottwist_unicode_lower", 1, _unicode_lower, deterministic=True
        )


class IdentityLower(Lower):
    def as_sqlite(self, compiler, connection, **extra_context):
        # SQLite's built-in LOWER only converts ASCII characters.
        return self.as_sql(
            compiler, connection, function="plottwist_unicode_lower", **extra_context
        )
