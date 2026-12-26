"""Inspect concrete MISS_HIT AST fields for Plottwist adapter planning.

Run with the pinned miss-hit-core release used by the parser PoC.
This reports observed node attributes and direct AST-child relationships;
it does not define or implement the production translation model.
"""
from __future__ import annotations

from pathlib import Path

from miss_hit_core.m_ast import AST_Visitor

from miss_hit_poc import assert_parses


class AstNodeCollector(AST_Visitor):
    def __init__(self) -> None:
        self.nodes: list[object] = []

    def visit(self, node, n_parent, relation) -> None:
        self.nodes.append(node)


def describe_value(value: object) -> str:
    if isinstance(value, (str, int, float, bool, type(None))):
        return repr(value)
    if isinstance(value, (list, tuple)):
        if not value:
            return f"{type(value).__name__}[]"
        return (
            f"{type(value).__name__}["
            + ", ".join(type(item).__name__ for item in value[:5])
            + (", ..." if len(value) > 5 else "")
            + "]"
        )
    if type(value).__name__ == "MATLAB_Token":
        attrs = vars(value) if hasattr(value, "__dict__") else {}
        summary = {key: describe_value(item) for key, item in attrs.items()}
        return f"MATLAB_Token{summary}"
    return type(value).__name__


def inspect_nodes(tree: object, wanted: set[str]) -> None:
    collector = AstNodeCollector()
    tree.visit(None, collector, "Root")

    found: set[str] = set()
    printed: dict[str, int] = {}
    observed_types = sorted({type(node).__name__ for node in collector.nodes})
    print("Observed node types:", ", ".join(observed_types))
    for node in collector.nodes:
        node_type = type(node).__name__
        if node_type not in wanted or node_type in found:
            continue
        found.add(node_type)
        print(f"\n[{node_type}]")
        attributes = vars(node) if hasattr(node, "__dict__") else {}
        if not attributes:
            print("  No __dict__ attributes exposed")
        for name, value in attributes.items():
            print(f"  {name}: {describe_value(value)}")

    missing = wanted - found
    if missing:
        print("Requested node types absent from this source:", ", ".join(sorted(missing)))


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    benchmark = root / "docs" / "benchmark4.m"
    benchmark_tree, _ = assert_parses(
        benchmark.read_text(encoding="utf-8"), str(benchmark)
    )
    print("=== Benchmark 4: selected AST nodes ===")
    inspect_nodes(
        benchmark_tree,
        {
            "Script_File",
            "Simple_Assignment_Statement",
            "Function_Call",
            "Identifier",
            "Number_Literal",
            "Range_Expression",
            "Matrix_Expression",
            "If_Statement",
            "General_For_Statement",
            "Action",
            "Row",
            "Row_List",
            "Binary_Operation",
            "Unary_Operation",
            "Compound_Assignment_Statement",
            "Reshape",
            "Action",
            "Row",
            "Row_List",
            "Binary_Operation",
            "Compound_Assignment_Statement",
            "Char_Array_Literal",
        },
    )

    fixture = """a = 2 + 3 * x;
[b, c] = butter(4, 100/(fs/2));
v = [1 2; 3 4];
r = 0:0.1:1;
q = v(1, :);
u = v';
w = v.';
if a > 0
    for k = 1:3
        a = a + k;
    end
end
"""
    fixture_tree, _ = assert_parses(fixture, "ast_inspection_fixture.m")
    print("\n=== Focused fixture: selected AST nodes ===")
    inspect_nodes(
        fixture_tree,
        {
            "Simple_Assignment_Statement",
            "Compound_Assignment_Statement",
            "Identifier",
            "Number_Literal",
            "Range_Expression",
            "Matrix_Expression",
            "Reference",
            "If_Statement",
            "General_For_Statement",
            "Action",
            "Binary_Operation",
            "Unary_Operation",
            "Reshape",
            "Row",
            "Row_List",
        },
    )


if __name__ == "__main__":
    main()
