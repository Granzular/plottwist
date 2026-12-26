# Workspace assistant conversations and history

## Behaviour
- Each workspace has exactly one assistant conversation.
- A conversation contains ordered user and assistant messages. Follow-up questions append to the same conversation.
- Assistant responses retain their generated MATLAB code, explanation and notes as structured message metadata.
- The assistant history lists conversations across the authenticated user's workspaces; it does not create multiple conversations inside a workspace.
- A historical conversation can be opened and read without loading its workspace. Its generated MATLAB code can be copied.
- Historical viewing is read-only. Submitting questions, regenerating responses or transferring code into the editor requires loading the associated workspace.
- Loading or switching workspaces activates that workspace's single conversation.
- Deleting a workspace cascades to its conversation and messages.

## Data model
- `WorkspaceAssistantConversation` has a one-to-one relationship with `Workspace`.
- `WorkspaceAssistantMessage` belongs to a conversation and stores role, content, structured metadata, creation time and an optional link to the assistant response being regenerated.
- Message ordering is chronological, with primary key as a deterministic tie-breaker.
- Migration `0005` converts the previous latest-question/latest-solution record into a user message and assistant message before removing the legacy state model.

## API and security
- `GET/POST /workspaces/<id>/assistant/` reads a workspace conversation or appends one validated message.
- `GET /assistant/history/` lists conversations belonging to the authenticated user, including workspace name, latest-message preview and message count.
- `GET /assistant/conversations/<id>/` returns a historical conversation for read-only viewing.
- Every query is scoped through the authenticated user's workspace ownership. Foreign workspace and conversation IDs return 404.
- Message writes additionally require the workspace to be the active workspace recorded in the user's session; viewing a historical conversation does not change that active workspace.
- Message roles, content lengths, metadata shape and regeneration references are validated server-side.
- Responses are private, non-cacheable and marked noindex. Writes use Django CSRF protection.

## Synchronization and assistant context
- Unsaved draft messages remain in user-scoped browser storage until the workspace is saved.
- Saving a new workspace promotes its draft messages to that workspace's conversation.
- Saved workspace conversations load from Django; browser storage is a fallback cache.
- Message writes are serialized to preserve append order.
- Up to the six most recent messages are supplied as context for follow-up generation, within a bounded context size; provider output remains validated against the existing MATLAB/DSP contract.
- Historical conversations are fetched separately and never replace the active workspace conversation.

## Interface behaviour and design
- The assistant uses a transcript-first workspace panel. Questions and assistant responses are presented as a single chronological thread.
- Generated MATLAB code, notes, copy actions and editor replacement are attached to assistant responses in the thread.
- The cross-workspace archive is a separate view. Opening an item displays its read-only transcript and does not activate its workspace.
- Historical transcripts provide an explicit **Load workspace** action. Only that action activates the associated workspace.
- On narrow screens, the assistant becomes a full-height view, archive entries use one column, and composer controls remain touch accessible.
- Focus-visible, loading, disabled, live status and reduced-motion states are retained.

## Scope, limitations and verification
- This milestone does not add multiple conversations per workspace, conversation renaming, or a conversation deletion control independent of workspace deletion.
- Historical conversation viewing is read-only; loading its workspace is required before interacting with its assistant.
- Regeneration relationships are represented in the model/API. A dedicated regeneration control is not part of this UI change.
- Regeneration is represented in the data model but has no dedicated interface control.
- Browser visual and interaction verification remains a release check. Automated Django and asset-build workflows are also required.


## Assistant drawer redesign
- Replaced the centered modal with a right-side desktop drawer; on narrow screens it occupies the full viewport.
- Kept the MATLAB workspace visible behind a restrained desktop scrim. The drawer uses its own scroll region, with the message composer held at the lower edge of the conversation.
- Simplified identity and controls to **Assistant**, **History**, and close. Removed redundant introductory copy, explanatory subtitles and the duplicate footer close action.
- Refined the transcript into compact message rows, with code, copy, notes and editor replacement actions kept with the relevant assistant response.
- History remains a separate read-only archive. Opening a historical item does not activate its workspace; **Load workspace** remains the explicit activation action.
- Added drawer entrance/exit styling, mobile full-screen treatment, hover/focus/disabled states, and reduced-motion handling.
- Consolidated the assistant stylesheet into a single coherent set of rules instead of retaining the previous sequence of overrides.
- Preserved API contracts, message persistence, draft promotion, synchronization, ownership semantics and code replacement confirmation.

### Implementation status
- Implemented on branch `redesign/assistant-drawer`.
- Automated checks and live browser interaction/visual verification have not yet been run for this redesign.
- Scope excludes changes to assistant generation, persistence schema, API behaviour, or workspace activation rules.


### History navigation refinement
- Replaced the visible **History** text control with a compact history icon in the assistant header.
- The icon opens the history list inside the assistant drawer; selecting an item opens its read-only conversation in the main view.
- Replaced the text back action with a back-arrow icon. Both icon controls have accessible labels and hover/focus states.
- No visible "Conversation history" button or redundant history label is introduced.
