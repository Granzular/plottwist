# Run lock recovery

Django exclusively creates a per-session `.run-lock` file and holds an OS
lock on it until the run finishes. The OS also releases the lock if the worker
exits abruptly. On collision, Django probes the existing file. A held lock
returns HTTP 409. An abandoned file is removed and the same request proceeds.

A persistent guard file serializes lock creation and removal across workers on
the same host. `cleanup_artifacts` uses the same probe to remove abandoned locks
while the application is idle. Both checks preserve active locks regardless of
their age.

Older `.lock` files still use their existing expiry, 15 minutes by default,
because they contain only a random token. Workers sharing an artifact directory
need to run the same lock implementation.

Django's system check and all 109 tests in `core.tests` passed on Windows. A
two-process check also verified that exactly one contender acquires an abandoned
lock and a different session can run concurrently.
