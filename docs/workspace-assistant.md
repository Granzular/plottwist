# Workspace assistant

The workspace assistant supports conceptual DSP and MATLAB questions as well as
MATLAB code generation. A response can be explanatory only, contain a MATLAB
script, or combine both. Code is generated only when requested or useful to the
task; conceptual questions should not be forced into a code-generation workflow.

## Response contract

The assistant returns a structured response containing:

- `matlab_code`: supported MATLAB source, or an empty string when code is not
  requested, cannot be generated safely, or requires unsupported functionality.
- `explanation`: the full answer. It remains useful for conceptual-only
  questions and addresses all parts of mixed requests.
- `notes`: optional additional observations that do not repeat the explanation.

The assistant does not execute generated MATLAB. The user reviews code before
using the workspace's Run action. The existing MATLAB-to-Python translator
remains the capability boundary for code generation; conceptual explanations
may describe MATLAB features that are not executable in Plottwist, but must
identify that distinction.

## Conversation and persistence lifecycle

Each saved workspace owns one persistent assistant conversation. Follow-up
messages append to that conversation. The cross-workspace history is an archive:
opening a historical conversation is read-only and does not activate its
workspace. The user must explicitly load that workspace before continuing.

For a saved workspace, each assistant turn is handled by one backend request:

1. The backend authenticates the user, verifies workspace ownership and checks
   that the workspace is the active workspace in the session.
2. It creates the workspace conversation if necessary and persists the user's
   question before contacting the AI provider.
3. It builds bounded context from the most recent persisted conversation
   messages. Client-supplied history is not accepted for saved-workspace turns.
4. It requests and validates the structured provider response.
5. It persists the assistant explanation and response metadata, including
   MATLAB code and notes where present.
6. It returns both persisted messages, including their database IDs, to the
   frontend.

The frontend renders the returned records and may keep a browser cache for
temporary display or offline fallback. That cache is not synchronized back into
a saved conversation during normal use. The backend database is authoritative.

If generation fails after the question is saved, the question remains in the
conversation and the endpoint returns an error. If generation succeeds and the
assistant response is saved but the network fails before the browser receives
it, reopening or reloading the workspace retrieves both messages from the
backend. The frontend also attempts to reload the conversation after a failed
turn request.

An interrupted request is not guaranteed to resume generation if the backend
process stops before saving the assistant response. In that case the saved
question remains visible. The user can send a follow-up, or retry after
confirming the original request has stopped. The current turn endpoint does
not implement request-key deduplication, so retrying a request that is still
processing can create a duplicate question.

Unsaved draft workspaces are the exception: because they do not yet have a
workspace record, their temporary conversation remains in browser storage.
When the draft is saved as a workspace, those messages are promoted to its
server-side conversation. This preserves the existing draft workflow.

## Transcript and controls

User messages are visually aligned to the right in a restrained surface;
assistant responses remain left-aligned with a clearer reading width. Code
blocks remain separately formatted and expose copy and editor-replacement
actions where applicable. Explanatory text and notes are retained even when a
response contains no MATLAB code.

The composer uses a circular, theme-green upward-arrow send control with a
light icon, accessible label, visible keyboard focus and disabled/loading
feedback. The mobile workspace More control is icon-only with a vertical
ellipsis. The Assistant action remains available inside the mobile More menu.

## Account isolation, scope and limitations

Saved assistant conversations are scoped through the authenticated account's
workspaces. Turn generation, conversation reads, history and historical detail
all verify ownership. A conversation belonging to another account is not
returned even when both accounts use the same browser. Writes also require the
workspace to be active in the user's session.

Generated code is not executed by the assistant request. MATLAB file I/O,
including CSV import, must not be represented as executable in Plottwist unless
the translator and execution contract explicitly support it. Provider quality
and live responses require a configured Groq service and cannot be established
by mocked automated tests.

The browser cache is namespaced by authenticated user ID and workspace ID.
Opening a different workspace clears the displayed transcript while its
conversation loads; late responses from an earlier workspace load are ignored.
Browser cache cleanup on sign-out is a separate lifecycle concern and is not
changed by this update.
