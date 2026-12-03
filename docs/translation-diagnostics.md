# Translation diagnostics

Django writes one JSON object per translation or workflow event to the server's
standard error stream. Routine milestones and translation summaries use INFO.
Expected failures use WARNING and unexpected service exceptions use ERROR. Each
event carries an `event` name, a `stage`, and a random `correlation_id`.
`/run/` uses one ID from translation through execution. Direct calls to
`translate_matlab` generate an ID by default. Groq's `provider_request_id` is
recorded when available and is a separate identifier.
The workflow outcome covers the two services. The view publishes any artifacts
after that outcome.

## Events and fields

| Event | Additional fields |
| --- | --- |
| `translation.started` | MATLAB input character count and type, temperature |
| `translation.invalid_source` | Input failure category for a direct call with empty or invalid source |
| `translation.request_prepared` | Model identifier, response format, strict-schema flag, temperature, timeout in seconds, retry count, and `max_completion_tokens` |
| `translation.invalid_configuration` | Setting name, missing or invalid value classification, and value type |
| `translation.request_preparation_error`, `translation.internal_error` | Exception class and stack locations for the current stage |
| `translation.provider_request_started` | Start of the provider call |
| `translation.provider_request_completed` | Provider call duration in milliseconds, request ID, finish reason, and available prompt, completion, total, reasoning, and cached prompt token counts |
| `translation.provider_error` | Exception class, HTTP status, provider duration and request ID, allowlisted message, code, type and parameter, error category, structured-output flag, error-body shape and type, and `failed_generation` metadata |
| `translation.invalid_provider_json`, `translation.invalid_json`, `translation.json_parse_limit` | Response character count and, where available, parser message, zero-based character position, one-based line and column, or exception class |
| `translation.invalid_choices`, `translation.invalid_finish_reason`, `translation.invalid_content` | Completion and choice types and count, finish reason type, or content field and expected and actual types |
| `translation.provider_refusal`, `translation.output_token_limit`, `translation.unexpected_tool_call`, `translation.incomplete_response` | Failure category and known finish reason or `unknown` |
| `translation.non_object_json`, `translation.missing_fields`, `translation.unexpected_fields`, `translation.invalid_field_type`, `translation.invalid_warnings` | Character count and `schema_issues` with expected field names, unexpected field count, type mismatches, or first invalid warning index as applicable |
| `translation.empty_python`, `translation.unusable_python`, `translation.python_syntax_error`, `translation.python_validation_error` | Python character count and, where applicable, lack of statements, parse or compile phase, exception class, and syntax start and end line and column |
| `translation.python_post_processed` | Original and processed Python character counts after successful syntax revalidation |
| `translation.python_post_processing_error` | Original Python character count, exception class, and stack locations |
| `translation.python_api_incompatibility` | Python character count and `compatibility_issues` with the recognized API, unsupported argument name, and generated-Python line |
| `translation.completed` | Total elapsed milliseconds, success, Python character count on success, retained warning count, and failure stage and category |
| `workflow.execution_started` | Start of execution after successful translation |
| `workflow.service_error` | Translation or execution stage, exception class, and stack locations |
| `workflow.completed` | Outcome stage (`translation`, `execution`, or `complete`), success, public error code, elapsed milliseconds, reported execution seconds, and figure count |

Translation failure events also include the provider ID, provider duration, and
finish reason when those values are available.

## Benchmark 4 structured-output rejection

Find the `translation.provider_error` event with
`error_code` set to `json_validate_failed`. The stage is
`provider_structured_output` and the category is
`provider_structured_output_validation`. Both the translation summary and the
workflow outcome are searchable by the same correlation ID.

An incomplete [Benchmark 4](benchmark4.m) generation ended inside a Python
f-string. Translation requests set `max_completion_tokens` to `8192` by default.
Set `GROQ_MAX_COMPLETION_TOKENS` to a positive integer to override it. The
`translation.request_prepared` event records the value sent to Groq.

In Groq 1.7.0 the SDK exposes decoded error JSON in `APIError.body`. The handler
looks for `error.failed_generation` and supports a top-level
`failed_generation` field. The event records field presence, its location and
type, and its length in characters when it is a string. The local inspection
limit is 262,144 characters. The classifier reports one of the following
categories.

| Category | Evidence |
| --- | --- |
| `malformed_json` | JSON-like text with a decoder error, or a count of non-JSON constants |
| `markdown_wrapped_json` | A JSON-labelled or JSON-like Markdown fence with the decoder error for the full text |
| `non_json_text` | Text that appears to be prose or raw code, with the decoder error for the full text |
| `schema_violation` | Parsed JSON with a wrong root type, missing required fields, additional fields, or invalid field or warning item types |
| `duplicate_json_fields` | Count of repeated properties across parsed objects |
| `schema_valid_locally` | Local decoder and schema checks passed |
| `empty`, `unexpected_type`, `inspection_limit`, `json_parse_limit` | Blank generation, wrong value type, character limit, or decoder resource limit |

Application logs use fixed allowlists for provider and parser text, recognized
provider identifiers, and known schema names. Unrecognized provider messages
are marked `[redacted]`. Model names and request IDs have bounded formats and
are checked against the configured API key. Stack locations include up to 12
module, function, and line entries. Source, generated code, warning text, full
payloads, exception text, and failed-generation excerpts stay out of the
diagnostic events. The correlation ID and internal metadata stay on the server.

A missing field, non-JSON error body, or inspection limit can leave only
provider-level evidence. Markdown and prose categories are heuristic.
`schema_valid_locally` leaves Groq's reason unresolved. The typed SDK supplies
the success ID through `x_groq.id` and the error ID through the associated
HTTP response header. A successful response with only a header ID, or a decoder
exception with no attached response, can leave the provider ID unavailable.

## Dependency API compatibility

Benchmark 4 identified one dependency API incompatibility. Matplotlib 3.11.2
raises `TypeError` when `use_line_collection` is passed to `pyplot.stem()` or
`Axes.stem()`. Both entry points produced a `StemContainer` when tested without
the keyword in the pinned environment. The benchmark files and project history
yielded no other confirmed incompatibilities for the ruleset.

After initial syntax validation, `PythonPostProcessor.process()` runs its tasks
in order. The token-removal task reads `TOKEN_REMOVAL_RULES`, which pairs each
keyword with the API names eligible for removal. The default list contains one
rule for `use_line_collection` on `pyplot.stem()` and `Axes.stem()`. Callers can
pass a different `token_removal_rules` list when constructing the class. The task
shares the compatibility checker's AST resolution for Matplotlib imports,
aliases, and recognizable figure, subplot, and indexing expressions.

The task removes explicit keywords with literal values. It uses AST spans and
token offsets to remove the argument and its separator while retaining the
surrounding source, comments, and line endings. Computed values, `**kwargs`,
and calls the resolver cannot identify are outside automatic correction.

Translation parses and compiles the processed source again before checking for
remaining incompatibilities. The compatibility check still reports explicit
unsupported keywords and keys in literal `**{...}` arguments in source order.
The `python_post_validation` stage identifies syntax failures in processed code.
Unexpected processing errors return a safe translation failure and retain valid
warnings. Successful translations return the processed Python for display,
execution, and download.

## Verification

Django's system check and all 80 post-processor, translation, and workflow tests
passed. A `/run/` test used mocked Groq output and the real Matplotlib 3.11.2
subprocess, rendered two figures, and verified the corrected code in the response
and download. An AST and comment comparison passed across 180 argument layouts.

Before post-processing, all 69 translation and workflow tests passed. The
tests cover the verified API incompatibility, alternate call forms, line
numbers, unrelated calls, and unchanged valid source. They also cover the
token limit default, environment override, and validation. The installed Groq
SDK serialized `max_completion_tokens` when tested with a mocked HTTP 400
response. A `/run/` test paired mocked Groq responses with a real Python
subprocess and verified correlation and HTTP status mapping. It also verified
that the failed generation stays out of stderr, structured logs, and the HTTP
response with DEBUG enabled.

An earlier full suite run of 164 tests had two browser tests with 26 failures,
all reproduced against an isolated copy of the checked-in baseline.

## Generated figure spacing

The translation prompt calls for a layout pass on each completed figure before
rendering or saving. It prefers `fig.tight_layout()` and allows
`plt.tight_layout()` for the current figure. It reserves `fig.subplots_adjust()`
for additional spacing when needed and uses a single layout engine per figure.
The prompt requires preserving MATLAB's figure order, subplot arrangement, and
plot content, with figure resizing allowed when needed for readability.

Django's system check and all 70 translation and workflow tests passed. The
layout test checks the prompt text, and the request test checks the system
message sent through the mocked Groq SDK.
