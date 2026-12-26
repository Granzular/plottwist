"""Independent components for the native MATLAB transpiler.

The parser adapter and native translation engine use the pinned MISS_HIT API.
MISS_HIT is installed as a development dependency for this branch integration;
it is not part of the production dependency set while licensing is reviewed.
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
