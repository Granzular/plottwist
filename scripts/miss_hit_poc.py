"""Isolated compatibility proof for the pinned MISS_HIT parser API.

This is deliberately not the production adapter or a MATLAB-to-Python
translator. It verifies that the published miss-hit-core wheel can parse the
MATLAB subset and the existing advanced DSP benchmark on Python 3.13.
"""
from __future__ import annotations

import sys
from pathlib import Path

from miss_hit_core.config import Config
from miss_hit_core.errors import Error, Message_Handler
from miss_hit_core.m_ast import AST_Visitor
from miss_hit_core.m_language import MATLAB_Latest_Language
from miss_hit_core.m_lexer import MATLAB_Lexer
from miss_hit_core.m_parser import MATLAB_Parser


class NodeCollector(AST_Visitor):
    def __init__(self) -> None:
        self.nodes: list[str] = []

    def visit(self, node, n_parent, relation) -> None:
        self.nodes.append(type(node).__name__)


def parse_source(source: str, filename: str) -> tuple[object, Message_Handler, list[str], bool]:
    language = MATLAB_Latest_Language()
    config = Config()
    config.language = language
    handler = Message_Handler("debug")
    handler.register_file(filename)
    lexer = MATLAB_Lexer(language, handler, source, filename)
    parser = MATLAB_Parser(handler, lexer, config)
    parse_failed = False
    try:
        tree = parser.parse_file()
    except Error:
        # MISS_HIT raises its own Error for fatal syntax errors. In this
        # release that exception is the reliable rejection signal; the
        # handler's aggregate error counter is not incremented for it.
        tree = None
        parse_failed = True

    collector = NodeCollector()
    if tree is not None:
        tree.visit(None, collector, "Root")
    return tree, handler, collector.nodes, parse_failed


def assert_parses(source: str, filename: str) -> tuple[object, list[str]]:
    tree, handler, nodes, parse_failed = parse_source(source, filename)
    if parse_failed or tree is None or handler.errors:
        handler.debug_dump()
        raise AssertionError(
            f"{filename}: MISS_HIT reported {handler.errors} parser/lexer error(s)"
        )
    return tree, nodes


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    benchmark = root / "docs" / "benchmark4.m"
    benchmark_source = benchmark.read_text(encoding="utf-8")
    benchmark_tree, benchmark_nodes = assert_parses(
        benchmark_source, str(benchmark)
    )
    print(
        "PASS: Benchmark 4 parsed:",
        type(benchmark_tree).__name__,
        f"({len(benchmark_nodes)} AST nodes)",
    )

    syntax_fixture = """fs = 1000;
t = 0:1/fs:1-1/fs;
x = [1 2   3];
M = [1 2; 3 4];
A = M';
B = M.';
y = sin(2*pi*10*t);
[b, a] = butter(4, 100/(fs/2));
z = filter(b, a, y);
if fs > 0
    for k = 1:3
        z(k) = z(k) + 1;
    end
end
"""
    fixture_tree, fixture_nodes = assert_parses(
        syntax_fixture, "miss_hit_poc_fixture.m"
    )
    expected_nodes = {"Script_File", "Matrix_Expression", "Range_Expression"}
    missing = expected_nodes.difference(fixture_nodes)
    if missing:
        raise AssertionError(f"Expected AST node types not observed: {sorted(missing)}")
    print(
        "PASS: DSP syntax fixture parsed:",
        type(fixture_tree).__name__,
        f"({len(fixture_nodes)} AST nodes)",
    )

    # A malformed statement must be rejected rather than accepted silently.
    malformed_tree, malformed_handler, _, malformed_parse_failed = parse_source(
        "x = [1 2;\ny = ;\n", "malformed_poc_fixture.m"
    )
    if not malformed_parse_failed and malformed_handler.errors == 0:
        raise AssertionError("Malformed MATLAB fixture was accepted without errors")
    if malformed_tree is not None:
        raise AssertionError("Malformed MATLAB fixture unexpectedly produced an AST")
    print(
        "PASS: malformed source rejected:",
        "fatal parser diagnostic" if malformed_parse_failed
        else f"{malformed_handler.errors} diagnostic(s)",
    )

    # The lexer is the source of truth for token locations. Verify a real
    # token location survives parsing setup and is one-based.
    language = MATLAB_Latest_Language()
    handler = Message_Handler("debug")
    handler.register_file("location_fixture.m")
    lexer = MATLAB_Lexer(
        language, handler, "value = [1 2];\n", "location_fixture.m"
    )
    tokens = []
    while True:
        token = lexer.token()
        if token is None:
            break
        tokens.append(token)
    assignment = next(token for token in tokens if token.kind == "IDENTIFIER")
    if assignment.location.line != 1 or assignment.location.col_start != 0:
        raise AssertionError(
            "Unexpected MISS_HIT token source location: "
            f"line={assignment.location.line}, column={assignment.location.col_start}"
        )
    print(
        "PASS: token source location preserved:",
        f"line {assignment.location.line}, zero-based column {assignment.location.col_start}",
    )

    print("MISS_HIT parser proof of concept: all checks passed.")
    print("Python:", sys.version.split()[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
