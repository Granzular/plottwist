# Workspace-specific AI assistant state

## Behaviour

- Each saved workspace has a separate AI assistant state.
- Switching to a saved workspace restores the question and generated solution last stored for that workspace.
- Saving a new workspace promotes the current unsaved assistant state to that workspace's ID.
- An unsaved workspace uses a separate draft state.
- Editing the question clears its previous solution, matching the existing assistant behaviour.

## Persistence and scope

Assistant state remains in browser `localStorage`; it is not added to the Django workspace model or database. The storage key is scoped by authenticated user ID and workspace ID. This preserves the existing client-side persistence decision and avoids introducing server-side conversation storage.

The current assistant UI stores one question and its generated solution, not a multi-turn message transcript. This change scopes that existing state per workspace; it does not introduce multi-turn chat, cross-device synchronization, or server-side history.

Existing user-scoped v1 state is migrated to the unsaved draft state on first restore. Invalid state continues to be discarded rather than rendered.

## Integration

The existing workspace save and restore workflow emits a workspace-change event whenever it assigns a workspace ID. The assistant persists the outgoing state and restores the incoming workspace state. Both the workspace source module and its checked-in browser bundle are updated.

## Limitations

- Assistant state is browser-local and is not available on another browser or device.
- Clearing site storage removes assistant state.
- Workspace deletion does not currently expose a dedicated UI flow; cleanup of orphaned browser keys is not part of this change.
- Only the existing latest question and solution are retained.

## Future direction

If Plottwist later adopts server-backed assistant history, store assistant state or conversation records with an explicit workspace foreign key and enforce workspace ownership on every read and write. That is a separate persistence change and is not required for this client-side workspace isolation.
