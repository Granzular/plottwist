# Plottwist accounts

The public routes provide password registration, email or username sign-in, Google
sign-in, password reset, and account settings. Email registration creates a user
only after verification. Duplicate registration and reset requests use the same
public responses regardless of whether the account exists. Codes are sent to the
inbox so account-specific feedback is available only after mailbox proof.

Verification codes last ten minutes and allow five attempts per code. Resends
replace the previous code after a 60-second cooldown. Database counters also
limit password sign-ins and code requests and guesses by account or address and
IP. Verification requests are bound to the browser session and their purpose.
The database stores keyed code digests. Pending registrations store the Django
password hash until completion or expiration cleanup.

An email change requires the code sent to the new inbox. A password change keeps
the current session signed in and invalidates other sessions. A password reset
invalidates all existing sessions. Google-only users can use email verification
to set a password. Account deletion requires explicit confirmation and a code
sent to the current email. It removes the user, account records, and authenticated
sessions immediately. Workspace files follow their existing expiration policy.

## Setup

1. Run `uv sync --locked` and `uv run --locked python manage.py migrate` on the
   intended database. This applies the account tables and allauth migrations on
   top of the existing custom user.
2. Configure SMTP with `DJANGO_EMAIL_HOST`, `DJANGO_EMAIL_PORT`,
   `DJANGO_EMAIL_HOST_USER`, `DJANGO_EMAIL_HOST_PASSWORD`, and
   `DJANGO_DEFAULT_FROM_EMAIL`. Use either `DJANGO_EMAIL_USE_TLS` or
   `DJANGO_EMAIL_USE_SSL` if required. A local SMTP catcher can receive codes in
   development. Avoid the console email backend in shared environments.
3. In Google Cloud, configure the OAuth consent screen and create a web OAuth
   client. Register the exact callback URI, for example
   `https://your-domain.example/account/google/login/callback/` or
   `http://localhost:8000/account/google/login/callback/`. Set
   `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` to enable the button.

Google sign-in accepts verified addresses only. A new Google user gets a generated
username that can be changed in settings. An existing account with a matching
email must use its original sign-in method. Returning Google users sign in by
their Google subject ID. Plottwist stores no Google OAuth tokens or profile claims.

Enable `DJANGO_SECURE_COOKIES` on deployments that run over HTTPS. When
terminating TLS at a trusted proxy, enable `DJANGO_TRUST_PROXY_HTTPS` only if
that proxy overwrites the forwarded protocol header. Set
`DJANGO_TRUSTED_PROXY_IPS` to the proxy IP addresses that sanitize or append the
forwarded client address. Configure proxy and web server access logs to omit query
strings on the Google callback. Django's own callback logs redact the query.

Schedule `uv run --locked python manage.py cleanup_account_requests` to clean
up idle sites. It removes older expired requests and rate-limit buckets and clears
stale pending payloads. Django's `clearsessions` command handles expired sessions.
