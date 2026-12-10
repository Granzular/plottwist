"""Independent components for the native MATLAB transpiler.

The dependency-free lexer and Plottwist-owned IR can be imported without
MISS_HIT. The experimental AST adapter lives in miss_hit_adapter and imports
the pinned MISS_HIT API explicitly; it is not wired into the application
package entry point or production dependencies yet.
"""

from .diagnostics import Diagnostic, Severity
from .lexer import LexResult, tokenize
from .tokens import Token, TokenType

__all__ = [
    "Diagnostic",
    "LexResult",
    "Severity",
    "Token",
    "TokenType",
    "tokenize",
]
