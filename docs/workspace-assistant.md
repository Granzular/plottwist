# Workspace assistant

The workspace assistant supports conceptual DSP and MATLAB questions as well as
MATLAB code generation. A response can be explanatory only, contain a MATLAB
script, or combine both. Code is generated only when requested or useful to the
task; conceptual questions should not be forced into a code-generation workflow.

## Response contract

The generation endpoint returns a structured response containing:

- `matlab_code`: supported MATLAB source, or an empty string when code is not
  requested, cannot be generated safely, or requires unsupported functionality.
- `explanation`: the full answer. It must remain useful for conceptual-only
  questions and address all parts of mixed requests.
- `notes`: optional additional observations that do not repeat the explanation.

The assistant does not execute generated MATLAB. The user reviews code before
using the workspace's Run action. The existing MATLAB-to-Python translator
remains the capability boundary for code generation; conceptual explanations
may describe MATLAB features that are not executable in Plottwist, but must
identify that distinction.

## Conversation behaviour

Each saved workspace owns one persistent assistant conversation. Follow-up
messages append to that conversation. The cross-workspace history is an archive:
opening a historical conversation is read-only and does not activate its
workspace. The user must explicitly load that workspace before continuing.

User messages are visually aligned to the right in a restrained surface;
assistant responses remain left-aligned with a clearer reading width. Code
blocks remain separately formatted and expose copy and editor-replacement
actions where applicable. Explanatory text and notes are retained even when a
response contains no MATLAB code.

## Composer and mobile controls

The composer uses a circular, theme-green upward-arrow send control with a
light icon, accessible label, visible keyboard focus and disabled/loading
feedback. The mobile workspace More control is icon-only with a vertical
ellipsis. The Assistant action remains available inside the mobile More menu.

## Scope and limitations

- The provider response is structured JSON and validated server-side.
- Generated code is not executed by the assistant request.
- MATLAB file I/O, including CSV import, must not be represented as executable
  in Plottwist unless the translator and execution contract explicitly support it.
- Provider quality and live responses require a configured Groq service and
  cannot be established by mocked automated tests.
- Conversation persistence and historical read-only semantics are unchanged.


## Account and workspace isolation

Saved assistant conversations are scoped through the authenticated account's
workspaces. The history endpoint lists only conversations whose workspace
belongs to the signed-in user, and the conversation detail endpoint applies the
same ownership check. A conversation belonging to another account is not
returned even when both accounts use the same browser.

The browser cache is namespaced by authenticated user ID and workspace ID.
Opening a different workspace clears the displayed transcript while its
conversation loads; late responses from an earlier workspace load are ignored.
Each workspace therefore restores only its own assistant conversation. Browser
cache cleanup on sign-out is a separate lifecycle concern and is not changed by
this update.
