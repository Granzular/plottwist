"""Native MATLAB translation engine backed by the pinned MISS_HIT parser."""

from __future__ import annotations

from .codegen import translate_script
from .ir import DiagnosticSeverity
from .miss_hit_adapter import MissHitAdapter


def _format_diagnostic(diagnostic):
    location = diagnostic.location
    prefix = (
        f"Line {location.line}, column {location.column + 1}: "
        if location is not None else ""
    )
    return prefix + diagnostic.message


def translate_matlab_native(source: str) -> dict:
    """Return the same translation result contract as the Groq engine.

    This engine is deliberately bounded by the constructs implemented in the
    Plottwist IR, semantic analyser and Python generator. Unsupported source
    fails closed; it is never sent to Groq as an implicit fallback.
    """
    if not isinstance(source, str) or not source.strip():
        return {
            "success": False, "python_code": "", "warnings": [],
            "error": "Enter MATLAB source code to translate.",
        }

    try:
        from miss_hit_core.config import Config
        from miss_hit_core.errors import Error, Message_Handler
        from miss_hit_core.m_language import MATLAB_Latest_Language
        from miss_hit_core.m_lexer import MATLAB_Lexer
        from miss_hit_core.m_parser import MATLAB_Parser

        filename = "workspace_input.m"
        language = MATLAB_Latest_Language()
        config = Config()
        config.language = language
        handler = Message_Handler("debug")
        handler.register_file(filename)
        lexer = MATLAB_Lexer(language, handler, source, filename)
        parser = MATLAB_Parser(handler, lexer, config)
        try:
            tree = parser.parse_file()
        except Error:
            tree = None

        if tree is None or handler.errors:
            return {
                "success": False, "python_code": "", "warnings": [],
                "error": "The native transpiler could not parse this MATLAB source. Check its syntax.",
            }
        if type(tree).__name__ != "Script_File":
            return {
                "success": False, "python_code": "", "warnings": [],
                "error": (
                    "MATLAB function files are not supported by the native transpiler; "
                    "only script files are currently supported."
                ),
            }

        script = MissHitAdapter().adapt(tree, filename)
        analysis, generated = translate_script(script)
        diagnostics = analysis.diagnostics
        warnings = [
            _format_diagnostic(item)
            for item in diagnostics
            if item.severity == DiagnosticSeverity.WARNING
        ]
        errors = [
            _format_diagnostic(item)
            for item in diagnostics
            if item.severity == DiagnosticSeverity.ERROR
        ]
        if errors or not generated.success:
            details = errors or [generated.error or "The native transpiler could not generate Python."]
            return {
                "success": False, "python_code": "", "warnings": warnings,
                "error": "Native translation is not supported for this source: " + " ".join(details),
            }

        return {
            "success": True,
            "python_code": generated.python_code,
            "warnings": warnings,
            "error": None,
        }
    except ImportError:
        return {
            "success": False, "python_code": "", "warnings": [],
            "error": "The native transpiler dependency is unavailable. Run `uv sync --locked` in this branch.",
        }
    except Exception:
        return {
            "success": False, "python_code": "", "warnings": [],
            "error": "Native translation could not complete. Check the server diagnostics.",
        }
