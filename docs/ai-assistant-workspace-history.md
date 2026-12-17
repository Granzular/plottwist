# Workspace-specific AI assistant persistence

## Behaviour
- Every saved workspace has one associated AI assistant state.
- The stored state retains the latest question and generated solution, matching the current assistant UI. It is not a multi-turn transcript.
- Switching workspaces loads that workspace's state from Django.
- New workspace creation promotes the unsaved draft state to the newly created workspace.
- Editing the question clears its previous solution, and the cleared state is synchronized.
- The database is authoritative for saved workspaces. Browser storage remains a draft/offline fallback and supports migration of previously saved browser-local states.

## Data model
`WorkspaceAssistantState` has a one-to-one relationship with `Workspace`. It stores the question, nullable structured solution JSON, and update timestamp. Deleting a workspace cascades to its assistant state.

## API and security
- `GET /workspaces/<id>/assistant/` returns the saved state or an empty state.
- `POST /workspaces/<id>/assistant/` creates or replaces the state.
- Both endpoints require authentication and filter the workspace by the current user. Foreign workspace IDs return 404.
- State fields and sizes are validated server-side. Responses are private and non-cacheable; writes remain protected by Django CSRF middleware.

## Synchronization
- Draft interactions remain in user-scoped browser storage until a workspace is saved.
- Saving a new workspace uploads the draft state to its new database record.
- Restoring a saved workspace fetches server state. A valid pre-existing local v2 state is uploaded once when the server has no record for that workspace.
- Changes are synchronized after a short debounce. If the network is unavailable, the local copy remains usable and the next interaction/restore retries synchronization.

## Scope and limitations
- The existing latest-question/latest-solution interaction is preserved; no multi-turn transcript, message list, or assistant provider changes are introduced.
- Server synchronization requires an authenticated session and a reachable application server.
- The UI currently retains local cached copies; server state remains the source of truth for saved workspaces.
- Automated and browser verification must be completed before release.
