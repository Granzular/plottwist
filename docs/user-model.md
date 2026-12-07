# Custom user model

`core.User` extends `AbstractUser` with required username and email fields.
It retains Django's password hashing, session authentication, group and user
permissions, staff and active flags, and login and join dates. Where Django
needs a display name, it uses the username.

Each identifier has a database unique index on its lowercase value. Django
registers a Unicode-aware lowercase function on SQLite connections because
SQLite's built-in `LOWER` converts ASCII only. PostgreSQL uses `LOWER` with
the database collation. On SQLite, use Django for writes so the connection
has the function used by the indexes.

Django's standard `ModelBackend` uses the user manager to look up the login
identifier. Pass either value to `authenticate(username=identifier, password=...)`.
Usernames exclude `@` so one sign-in field can distinguish them from email
addresses. The database enforces this distinction. The existing Django admin
handles account creation and editing and accepts either identifier at sign-in.

## Database setup

`core/migrations/0001_initial.py` creates `core.User` before Django's admin migration
creates its user foreign key. On a fresh database, run
`uv run --locked python manage.py migrate`. Set `DB_ENGINE=sqlite` for local
SQLite development.

A database initialized before this change uses `auth.User`. For a disposable
local database, stop Django, move `db.sqlite3` out of the project root, then run
`migrate` to create a fresh database. This starts new local browser sessions.
An existing database with data to retain, including a deployed PostgreSQL or
Supabase database, requires a separately planned migration before deployment.

## Follow-up account work

Use `settings.AUTH_USER_MODEL` for future relations and `get_user_model()`
for runtime lookups. Account forms can use Django's password validators and
should handle database uniqueness failures on concurrent signups. When enabling
allauth, configure both required identity fields and verify that it looks up and
links verified Google email addresses consistently with the model's constraints.
