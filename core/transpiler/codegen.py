"""Generate standalone native Python from semantically analyzed MATLAB IR.

MATLAB-specific behaviour is lowered into Python, NumPy, SciPy and Matplotlib
expressions/statements. The generated program does not import Plottwist modules.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

from .ir import (
    Assignment, BinaryExpression, ColonExpression, CommandCallExpression, Expression,
    ExpressionStatement, ForStatement, IfStatement, Literal, MatrixExpression,
    Name, RangeExpression, ReferenceExpression, Script, UnaryExpression,
    UnsupportedExpression, UnsupportedStatement, TranslationDiagnostic,
)
from .semantic import (
    ReferenceKind, SemanticAnalysis, analyze_script,
)
from .standalone import make_standalone


@dataclass(frozen=True, slots=True)
class CodeGenerationResult:
    success: bool
    python_code: str
    error: str | None = None
    diagnostics: tuple[TranslationDiagnostic, ...] = ()


_FUNCTIONS = {
    "mtimes": "np.matmul",
    "mrdivide": "MATLAB right matrix division",
    "mldivide": "MATLAB left matrix division",
    "mpower": "np.linalg.matrix_power",
    "ctranspose": "np.conjugate",
    "transpose": "np.transpose",
    "bilinear": "signal.bilinear",
    "rng": "np.random.seed",
    "randn": "np.random.randn",
    "fprintf": "print",
    "string": "str",
    "figure": "plt.figure",
    "subplot": "plt.subplot",
    "plot": "plt.plot",
    "stem": "plt.stem",
    "grid": "plt.grid",
    "title": "plt.title",
    "xlabel": "plt.xlabel",
    "ylabel": "plt.ylabel",
    "xline": "plt.axvline",
    "xlim": "plt.xlim",
    "zplane": "plt.plot",
    "clear": "None",
    "clc": "None",
    "close": "plt.close",
    "butter": "signal.butter",
    "filter": "signal.lfilter",
    "freqz": "signal.freqz",
    "fft": "np.fft.fft",
    "ifft": "np.fft.ifft",
    "sin": "np.sin",
    "tan": "np.tan",
    "cos": "np.cos",
    "abs": "np.abs",
    "angle": "np.angle",
    "unwrap": "np.unwrap",
    "log10": "np.log10",
    "tf2zp": "signal.tf2zpk",
    "impz": "signal.lfilter",
    "nextpow2": "np.ceil",
    "length": "max",
    "size": "np.shape",
    "all": "np.all",
    "max": "np.max",
}


class PythonGenerator:
    """Generate Python from the currently supported semantic subset."""

    def generate(self, analysis: SemanticAnalysis) -> CodeGenerationResult:
        if analysis.errors:
            messages = "; ".join(item.message for item in analysis.errors)
            return CodeGenerationResult(
                False, "", f"Semantic analysis failed: {messages}",
                analysis.diagnostics,
            )
        self._temp_counter = 0
        self._static_values = {}
        self._static_kinds = {}
        self._static_strings = {}
        self._references = {id(item.expression): item for item in analysis.references}
        self._operators = {id(item.expression): item.mapping for item in analysis.operators}
        self._operand_facts = {id(item.expression): item for item in analysis.operand_facts}
        try:
            body = self._statements(analysis.script.statements)
        except (ValueError, TypeError, SyntaxError) as exc:
            return CodeGenerationResult(False, "", str(exc), analysis.diagnostics)
        if not body:
            return CodeGenerationResult(
                False, "", "No executable statements were generated.",
                analysis.diagnostics,
            )
        code = "\n".join(body) + "\n"
        try:
            code = make_standalone(code)
            ast.parse(code)
        except (SyntaxError, TypeError, ValueError) as exc:
            return CodeGenerationResult(
                False, "", f"Generated invalid or unresolved standalone Python: {exc}",
                analysis.diagnostics,
            )
        return CodeGenerationResult(True, code, diagnostics=analysis.diagnostics)

    def _statements(self, statements: tuple, indent: int = 0) -> list[str]:
        output: list[str] = []
        pad = "    " * indent
        for statement in statements:
            if isinstance(statement, Assignment):
                if len(statement.targets) == 1 and isinstance(statement.targets[0], ReferenceExpression):
                    target = statement.targets[0]
                    resolution = self._references.get(id(target))
                    if resolution is None or resolution.kind != ReferenceKind.ARRAY_INDEX:
                        raise ValueError("Indexed assignment target has no array-index resolution.")
                    if not isinstance(target.base, Name):
                        raise ValueError("Only named arrays can be assigned through an index.")
                    indices = [
                        self._index_argument(arg, target.base.value, position, len(target.arguments))
                        for position, arg in enumerate(target.arguments)
                    ]
                    temporary = f"__pt_index_{self._temp_counter}"
                    self._temp_counter += 1
                    self._static_values.pop(target.base.value, None)
                    self._static_strings.pop(target.base.value, None)
                    self._static_kinds[target.base.value] = "array"
                    output.append(f"{pad}{temporary} = np.array({target.base.value}, copy=True)")
                    if len(indices) == 1:
                        flat = f"{temporary}.ravel(order='F').copy()"
                        flat_name = f"{temporary}_flat"
                        output.append(f"{pad}{flat_name} = {flat}")
                        output.append(f"{pad}{flat_name}[{indices[0]}] = {self._expr(statement.value)}")
                        output.append(f"{pad}{target.base.value} = {flat_name}.reshape({temporary}.shape, order='F')")
                    else:
                        output.append(f"{pad}{temporary}[({', '.join(indices)},)] = {self._expr(statement.value)}")
                        output.append(f"{pad}{target.base.value} = {temporary}")
                elif all(isinstance(target, Name) for target in statement.targets):
                    lhs = ", ".join(target.value for target in statement.targets)
                    static_size = (
                        self._constant_number(statement.value)
                        if isinstance(statement.value, ReferenceExpression)
                        and isinstance(statement.value.base, Name)
                        and statement.value.base.value == "size"
                        and len(statement.value.arguments) == 2
                        else None
                    )
                    if len(statement.targets) == 1 and static_size is not None:
                        output.append(f"{pad}{lhs} = {static_size!r}")
                    else:
                        output.append(f"{pad}{lhs} = {self._expr(statement.value)}")
                    if len(statement.targets) == 1:
                        self._remember_assignment(statement.targets[0], statement.value)
                    else:
                        for target in statement.targets:
                            self._static_values.pop(target.value, None)
                            self._static_strings.pop(target.value, None)
                            self._static_kinds.pop(target.value, None)
                else:
                    raise ValueError("This indexed/destructuring assignment form is not supported.")
            elif isinstance(statement, ExpressionStatement):
                output.append(f"{pad}{self._expr(statement.expression)}")
            elif isinstance(statement, IfStatement):
                incoming = (self._static_values.copy(), self._static_kinds.copy(), self._static_strings.copy())
                branch_states = []
                for index, branch in enumerate(statement.branches):
                    self._static_values, self._static_kinds, self._static_strings = (incoming[0].copy(), incoming[1].copy(), incoming[2].copy())
                    keyword = "if" if index == 0 else "elif"
                    output.append(f"{pad}{keyword} {self._expr(branch.condition)}:")
                    nested = self._statements(branch.body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
                    branch_states.append((self._static_values.copy(), self._static_kinds.copy(), self._static_strings.copy()))
                if statement.else_body:
                    self._static_values, self._static_kinds, self._static_strings = (incoming[0].copy(), incoming[1].copy(), incoming[2].copy())
                    output.append(f"{pad}else:")
                    nested = self._statements(statement.else_body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
                    branch_states.append((self._static_values.copy(), self._static_kinds.copy(), self._static_strings.copy()))
                else:
                    branch_states.append(incoming)
                def common_facts(index):
                    common = branch_states[0][index].copy()
                    for state in branch_states[1:]:
                        common = {key: value for key, value in common.items() if key in state[index] and state[index][key] == value}
                    return common
                self._static_values = common_facts(0)
                self._static_kinds = common_facts(1)
                self._static_strings = common_facts(2)
            elif isinstance(statement, ForStatement):
                if not isinstance(statement.iterable, RangeExpression):
                    raise ValueError("Only MATLAB colon ranges are supported as for-loop iterables.")
                output.append(f"{pad}for {statement.variable.value} in np.asarray({self._expr(statement.iterable)}).flat:")
                nested = self._statements(statement.body, indent + 1)
                output.extend(nested or [pad + "    pass"])
                # Loop bodies may execute zero or multiple times.
                self._static_values.clear()
                self._static_kinds.clear()
                self._static_strings.clear()
            elif isinstance(statement, UnsupportedStatement):
                raise ValueError(f"Unsupported MATLAB statement: {statement.node_type}")
            else:
                raise ValueError(f"Unsupported statement type: {type(statement).__name__}")
        return output

    def _contains_end(self, expression: Expression) -> bool:
        if isinstance(expression, Name):
            return expression.value == "end"
        if isinstance(expression, BinaryExpression):
            return self._contains_end(expression.left) or self._contains_end(expression.right)
        if isinstance(expression, RangeExpression):
            return self._contains_end(expression.start) or self._contains_end(expression.end) or (
                expression.step is not None and self._contains_end(expression.step)
            )
        if isinstance(expression, UnaryExpression):
            return self._contains_end(expression.operand)
        return False

    def _index_argument(
        self, expression: Expression, base: str, position: int, count: int
    ) -> str:
        if isinstance(expression, ColonExpression):
            return "slice(None)"
        if isinstance(expression, RangeExpression):
            start = self._index_expr(expression.start, base, position, count)
            stop = self._index_expr(expression.end, base, position, count)
            step = self._index_raw(expression.step, base, position, count) if expression.step is not None else "1"
            index_value = f"np.arange({start}, ({stop}) + (1 if ({step}) > 0 else -1), {step}, dtype=int)"
        else:
            index_value = self._index_expr(expression, base, position, count)
        shape = f"np.shape({base})"
        if count == 1:
            dimension_size = f"np.size({base})"
        else:
            dimension_size = f"({shape}[{position}] if {position} < {count - 1} and {position} < len({shape}) else int(np.prod({shape}[{position}:])) if {position} == {count - 1} and {position} < len({shape}) else 1)"
        return f"(np.asarray({index_value}) if np.asarray({index_value}).dtype == bool and np.asarray({index_value}).size == int({dimension_size}) else (np.zeros(int({dimension_size}) + 1, dtype=bool) if np.asarray({index_value}).dtype == bool else np.where((np.asarray({index_value}) >= 0) & (np.asarray({index_value}) < int({dimension_size})), np.asarray({index_value}), int({dimension_size}))))"

    def _index_raw(
        self, expression: Expression, base: str, position: int, count: int
    ) -> str:
        if isinstance(expression, Name) and expression.value == "end":
            shape = f"np.shape({base})"
            if count == 1:
                return f"np.size({base})"
            return f"({shape}[{position}] if {position} < {count - 1} and {position} < len({shape}) else int(np.prod({shape}[{position}:])) if {position} == {count - 1} and {position} < len({shape}) else 1)"
        if isinstance(expression, BinaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved index operator: {expression.operator}")
            left = self._index_raw(expression.left, base, position, count)
            right = self._index_raw(expression.right, base, position, count)
            if mapping.meaning == "matrix_multiplication":
                return f"({left} * {right})"
            if mapping.meaning == "matrix_power":
                return f"({left} ** {right})"
            if mapping.meaning == "matrix_left_division":
                return f"({right} / {left})"
            if mapping.meaning == "matrix_right_division":
                return f"({left} / {right})"
            if mapping.reverse_operands:
                return f"({right} {mapping.python_operator} {left})"
            if mapping.meaning == "elementwise_logical_and":
                return f"np.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"np.logical_or({left}, {right})"
            if mapping.meaning == "short_circuit_and":
                return f"(bool({left}) and bool({right}))"
            if mapping.meaning == "short_circuit_or":
                return f"(bool({left}) or bool({right}))"
            return f"({left} {mapping.python_operator} {right})"
        if isinstance(expression, UnaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved index unary operator: {expression.operator}")
            operand = self._index_raw(expression.operand, base, position, count)
            if mapping.meaning == "logical_not":
                return f"np.logical_not({operand})"
            return f"({mapping.python_operator}{operand})"
        return self._expr(expression)

    def _index_expr(
        self, expression: Expression, base: str, position: int, count: int
    ) -> str:
        raw = self._index_raw(expression, base, position, count)
        array = f"np.asarray({raw})"
        fact = self._operand_facts.get(id(expression))
        scalar = bool(
            fact is not None
            and fact.shape == (1, 1)
            and fact.kind in {"scalar", "logical"}
        )
        if count == 1 and not scalar:
            return (
                f"({array}.ravel(order='F') if {array}.dtype == bool else "
                f"(np.asarray({array}, dtype=int).ravel(order='F') - 1 "
                f"if np.all(np.equal({array}, np.floor({array}))) "
                f"else np.full({array}.shape, np.nan).ravel(order='F')))"
            )
        return (
            f"({array} if {array}.dtype == bool else "
            f"(np.asarray({array}, dtype=int) - 1 "
            f"if np.all(np.equal({array}, np.floor({array}))) "
            f"else np.full({array}.shape, np.nan)))"
        )

    def _known_axis(self, expression: Expression) -> int | None:
        """Return MATLAB's first nonsingleton axis when semantic shape is known."""
        fact = self._operand_facts.get(id(expression))
        if fact is None or fact.shape is None:
            return None
        for axis, dimension in enumerate(fact.shape):
            if dimension is None:
                return None
            if dimension > 1:
                return axis
        return 0

    def _literal_string(self, expression: Expression) -> str | None:
        if isinstance(expression, Name):
            return self._static_strings.get(expression.value)
        if not isinstance(expression, Literal):
            return None
        try:
            value = ast.literal_eval(expression.raw)
        except (ValueError, SyntaxError):
            return None
        return value if isinstance(value, str) else None

    def _function_call(self, name: str, arguments: tuple[Expression, ...]) -> str:
        args = [self._expr(arg) for arg in arguments]
        joined = ", ".join(args)
        if name in {"fft", "ifft"}:
            if not 1 <= len(args) <= 2:
                raise ValueError(f"MATLAB {name} supports one input and an optional transform length in this subset.")
            known_axis = self._known_axis(arguments[0])
            fact = self._operand_facts.get(id(arguments[0]))
            n_arg = f", n=int({args[1]})" if len(args) > 1 else ""
            if fact is not None and fact.kind == "scalar":
                if len(args) == 1:
                    return f"np.asarray({args[0]}).reshape(1, 1)"
                return f"np.fft.{name}(np.asarray({args[0]}).reshape(1, 1), n=int({args[1]}), axis=1)"
            if known_axis is not None:
                return f"np.fft.{name}({args[0]}{n_arg}, axis={known_axis})"
            axis = f"next((i for i, n in enumerate(np.shape({args[0]})) if n != 1), 0)"
            if fact is not None and fact.kind == "array":
                return f"np.fft.{name}({args[0]}{n_arg}, axis={axis})"
            return f"(np.asarray({args[0]}) if np.ndim({args[0]}) == 0 else np.fft.{name}({args[0]}{n_arg}, axis={axis}))"
        if name == "butter":
            if not 2 <= len(args) <= 4:
                raise ValueError("MATLAB butter supports order, cutoff, optional response type, and optional 's' analog flag in this subset.")
            order, cutoff = args[0], args[1]
            option = args[2] if len(args) > 2 else "'low'"
            option_value = self._literal_string(arguments[2]).lower() if len(args) > 2 and self._literal_string(arguments[2]) is not None else None
            analog_value = self._literal_string(arguments[3]).lower() if len(args) > 3 and self._literal_string(arguments[3]) is not None else None
            if len(args) == 4 and analog_value is not None and analog_value != "s":
                raise ValueError("Only the MATLAB 's' analog flag is supported as butter's fourth argument.")
            if len(args) == 4 and analog_value is None and self._literal_string(arguments[3]) is not None:
                raise ValueError("Only the MATLAB 's' analog flag is supported as butter's fourth argument.")
            if option_value is not None:
                if option_value == "s" and len(args) == 3:
                    btype_value, analog = "lowpass", "True"
                else:
                    btype_map = {"low": "lowpass", "lowpass": "lowpass", "high": "highpass", "highpass": "highpass", "bandpass": "bandpass", "stop": "bandstop", "bandstop": "bandstop"}
                    if option_value not in btype_map:
                        raise ValueError(f"Unsupported MATLAB butter response type: {option_value}")
                    btype_value = btype_map[option_value]
                    analog = "True" if len(args) == 4 else "False"
                btype = repr(btype_value)
            else:
                analog = (
                    "True" if analog_value == "s"
                    else (f"(str({option}).lower() == 's')" if len(args) == 3
                          else f"(str({args[3]}).lower() == 's')" if len(args) == 4
                          else "False")
                )
                btype = f"('lowpass' if str({option}).lower() in ('low', 'lowpass', 's') else 'highpass' if str({option}).lower() in ('high', 'highpass') else 'bandpass' if str({option}).lower() == 'bandpass' else 'bandstop' if str({option}).lower() in ('stop', 'bandstop') else (_ for _ in ()).throw(ValueError('Unsupported MATLAB butter response type')))"
            call = f"signal.butter(int({order}), np.asarray({cutoff}).squeeze(), btype={btype}, analog={analog}, output='ba')"
            return f"(lambda __pt_ba: (np.asarray(__pt_ba[0]).reshape(1, -1), np.asarray(__pt_ba[1]).reshape(1, -1)))({call})"
        if name == "filter":
            if len(args) != 3:
                raise ValueError("Only zero-state MATLAB filter(b, a, x) is supported; initial conditions and dimension arguments are not.")
            known_axis = self._known_axis(arguments[2])
            source_fact = self._operand_facts.get(id(arguments[2]))
            if source_fact is not None and source_fact.kind == "scalar":
                return f"(np.asarray({args[2]}) * np.asarray({args[0]}).ravel()[0] / np.asarray({args[1]}).ravel()[0])"
            if known_axis is not None:
                return f"signal.lfilter(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), {args[2]}, axis={known_axis})"
            axis = f"next((i for i, n in enumerate(np.shape({args[2]})) if n != 1), 0)"
            if source_fact is not None and source_fact.kind == "array":
                return f"signal.lfilter(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), {args[2]}, axis={axis})"
            return f"(np.asarray({args[2]}) * np.asarray({args[0]}).ravel()[0] / np.asarray({args[1]}).ravel()[0] if np.ndim({args[2]}) == 0 else signal.lfilter(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), {args[2]}, axis={axis}))"
        if name == "freqz":
            if not 2 <= len(args) <= 4:
                raise ValueError("MATLAB freqz supports b, a, optional point count, and optional sample rate in this subset.")
            count = f"int({args[2]})" if len(args) > 2 else "512"
            sample_rate = args[3] if len(args) > 3 else "2 * np.pi"
            call = f"signal.freqz(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), worN={count}, fs={sample_rate})"
            return f"(lambda __pt_response: (__pt_response[1].reshape(-1, 1), __pt_response[0].reshape(-1, 1)))({call})"
        if name == "tf2zp":
            if len(args) != 2:
                raise ValueError("MATLAB tf2zp requires exactly numerator and denominator coefficient vectors.")
            call = f"signal.tf2zpk(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel())"
            return f"(lambda __pt_roots: (__pt_roots[0].reshape(-1, 1), __pt_roots[1].reshape(-1, 1), np.asarray(__pt_roots[2]).reshape(1, 1)))({call})"
        if name == "impz":
            if not 2 <= len(args) <= 3:
                raise ValueError("MATLAB impz supports b, a, and an optional finite sample count in this subset.")
            count = f"int({args[2]})" if len(args) > 2 else "64"
            return f"(signal.lfilter(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), np.r_[1.0, np.zeros({count} - 1)]).reshape(-1, 1), np.arange({count}).reshape(1, -1))"
        if name == "bilinear":
            if len(args) != 3:
                raise ValueError("MATLAB bilinear requires numerator, denominator, and sample rate in this subset.")
            call = f"signal.bilinear(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel(), fs={args[2]})"
            return f"(lambda __pt_bilinear: (__pt_bilinear[0].reshape(1, -1), __pt_bilinear[1].reshape(1, -1)))({call})"
        if name == "rng":
            if not 1 <= len(args) <= 2:
                raise ValueError("Only rng(seed) and rng(seed, 'twister') are supported.")
            if len(args) == 2 and args[1].strip("'\\\"").lower() != "twister":
                raise ValueError("Only the MATLAB 'twister' generator selection is supported.")
            return f"np.random.seed({args[0]})"
        if name == "figure" and args and args[0].strip("'\\\"").lower() == "name":
            if len(args) != 2:
                raise ValueError("MATLAB figure('Name', value) requires exactly one name value pair in this subset.")
            return f"(plt.figure(), plt.gcf().canvas.manager.set_window_title(str({args[1]})), plt.gcf())[2]"
        if name == "unwrap" and args:
            known_axis = self._known_axis(arguments[0])
            if known_axis is not None:
                return f"np.unwrap({args[0]}, axis={known_axis})"
            axis = f"next((i for i, n in enumerate(np.shape({args[0]})) if n != 1), 0)"
            return f"np.unwrap({args[0]}, axis={axis})"
        if name == "grid":
            if len(args) > 1:
                raise ValueError("Only the zero-argument and single-state MATLAB grid forms are supported.")
            if args:
                state = args[0].strip("'\\\"").lower()
                if state not in {"on", "off", "true", "false", "1", "0"}:
                    raise ValueError("Only MATLAB grid states on/off are supported.")
                enabled = f"(str({args[0]}).lower() not in ('off', 'false', '0'))"
                return f"plt.grid({enabled})"
            return "plt.grid()"
        if name == "close":
            if len(args) > 1:
                raise ValueError("MATLAB close accepts at most one figure selector in this subset.")
            return f"plt.close({args[0]})" if args else "plt.close()"
        if name == "subplot":
            if len(args) != 3:
                raise ValueError("Only subplot(m, n, p) is supported.")
            return f"plt.subplot({joined})"
        if name in {"plot", "stem"} and not args:
            raise ValueError(f"MATLAB {name} requires at least one input.")
        if name in {"plot", "stem"} and len(args) == 1:
            return f"plt.{name}(np.asarray({args[0]}).squeeze())"
        if name in {"plot", "stem"} and len(args) >= 2:
            style = None
            property_start = 2
            if len(args) > 2 and args[2].startswith(("'", '"')) and args[2].strip("'\\\"").lower() not in {"linewidth", "markersize", "color", "linestyle", "marker", "markerfacecolor", "markeredgecolor", "displayname"}:
                style = args[2]
                property_start = 3
            properties = args[property_start:]
            if len(properties) % 2:
                raise ValueError(f"MATLAB {name} property arguments must be name-value pairs.")
            kwargs = "{" + ", ".join(
                f"str({properties[index]}).lower(): {properties[index + 1]}"
                for index in range(0, len(properties) - 1, 2)
            ) + "}"
            style_arg = f", {style}" if style is not None else ""
            return f"plt.{name}(np.asarray({args[0]}).squeeze(), np.asarray({args[1]}).squeeze(){style_arg}, **{kwargs})"
        if name == "xline":
            if not args:
                raise ValueError("MATLAB xline requires an x-coordinate.")
            if len(args) > 3:
                raise ValueError("Only xline(x), xline(x, LineSpec), and xline(x, LineSpec, Label) are supported.")
            style = args[1].strip("'\\\"") if len(args) >= 2 else ""
            valid_styles = {"-", "--", "-.", ":", "b", "g", "r", "c", "m", "y", "k", "w", "b-", "g-", "r-", "c-", "m-", "y-", "k-", "w-", "b--", "g--", "r--", "c--", "m--", "y--", "k--", "w--", "--b", "--g", "--r", "--c", "--m", "--y", "--k", "--w", "-.b", "-.g", "-.r", "-.c", "-.m", "-.y", "-.k", "-.w", ":b", ":g", ":r", ":c", ":m", ":y", ":k", ":w"}
            label = args[2] if len(args) == 3 else (args[1] if len(args) == 2 and style not in valid_styles else None)
            line_style = style if style in valid_styles else ""
            linestyle = "--" if "--" in line_style else "-." if "-." in line_style else ":" if ":" in line_style else "-"
            color = next((value for value in "bgrcmykw" if value in line_style), "C0")
            line = f"plt.axvline(float({args[0]}), linestyle={linestyle!r}, color={color!r})"
            if label is not None:
                return f"({line}, plt.text(float({args[0]}), plt.ylim()[1], str({label}), rotation=90, va='top', ha='right'))"
            return line
        if name == "xlim" and args:
            if len(args) != 1:
                raise ValueError("Only xlim([xmin, xmax]) and xlim('auto'|'tight') are supported.")
            return f"(plt.autoscale(enable=True, axis='x') if str({args[0]}).lower() == 'auto' else (plt.margins(x=0) if str({args[0]}).lower() == 'tight' else (plt.xlim(*np.asarray({args[0]}).ravel()) if np.asarray({args[0]}).size == 2 else (_ for _ in ()).throw(ValueError('Unsupported MATLAB xlim mode or limit shape')))))"
        if name == "string" and args:
            if len(args) != 1:
                raise ValueError("MATLAB string supports exactly one input in this subset.")
            value = args[0]
            fact = self._operand_facts.get(id(arguments[0]))
            kind = fact.kind if fact is not None else "unknown"
            if kind in {"scalar", "string"}:
                return f"(str(np.asarray({value}).item()).lower() if np.asarray({value}).dtype == bool else str(np.asarray({value}).item()))"
            if kind in {"array", "string_array"}:
                return f"(np.where(np.asarray({value}, dtype=bool), 'true', 'false') if np.asarray({value}).dtype == bool else np.char.mod('%s', np.asarray({value})))"
            raise ValueError("MATLAB string input type cannot be established statically in this subset.")
        if name == "fprintf" and args:
            if not arguments or self._operand_facts.get(id(arguments[0]), None) is None or self._operand_facts[id(arguments[0])].kind != "string":
                raise ValueError("MATLAB fprintf requires a statically known scalar format string in this subset.")
            if any(
                self._operand_facts.get(id(argument)) is None
                or self._operand_facts[id(argument)].kind not in {"scalar", "string"}
                for argument in arguments[1:]
            ):
                raise ValueError("MATLAB fprintf currently supports scalar format values only.")
            if len(args) == 1:
                return f"print(str({args[0]}), end='')"
            values = ", ".join(args[1:])
            return f"print(str({args[0]}) % tuple(np.asarray(v).item() if np.asarray(v).size == 1 else v for v in ({values},)), end='')"
        if name == "zplane":
            if len(args) != 2:
                raise ValueError("MATLAB zplane requires numerator and denominator coefficient vectors.")
            if any(self._operand_kind(argument) != "array" for argument in arguments):
                raise ValueError("MATLAB zplane requires statically known coefficient arrays in this subset.")
            circle = "np.linspace(0, 2 * np.pi, 512)"
            roots = f"signal.tf2zpk(np.asarray({args[0]}).ravel(), np.asarray({args[1]}).ravel())"
            return f"(lambda __pt_roots: (plt.plot(np.cos({circle}), np.sin({circle}), 'k--', linewidth=0.8), plt.plot(__pt_roots[0].real, __pt_roots[0].imag, 'ob', markerfacecolor='none'), plt.plot(__pt_roots[1].real, __pt_roots[1].imag, 'xr'), plt.axhline(0, color='black', linewidth=0.5), plt.axvline(0, color='black', linewidth=0.5), plt.gca().set_aspect('equal', adjustable='box'), plt.xlabel('Real'), plt.ylabel('Imaginary'), plt.gca()))({roots})"
        if name == "length":
            if len(args) != 1:
                raise ValueError("MATLAB length accepts exactly one input.")
            return f"(max(np.shape({args[0]})) if np.ndim({args[0]}) else 1)"
        if name == "nextpow2":
            if len(args) != 1:
                raise ValueError("MATLAB nextpow2 accepts exactly one input.")
            return f"(lambda __pt_value: np.where(np.abs(__pt_value) <= 1, 0, np.ceil(np.log2(np.maximum(np.abs(__pt_value), 1)))).item() if np.ndim(__pt_value) == 0 else np.where(np.abs(__pt_value) <= 1, 0, np.ceil(np.log2(np.maximum(np.abs(__pt_value), 1))))) (np.asarray({args[0]}))"
        if name == "ctranspose":
            if len(args) != 1:
                raise ValueError("MATLAB ctranspose accepts exactly one input.")
            return f"np.conjugate(np.asarray({args[0]})).T"
        if name == "transpose":
            if len(args) != 1:
                raise ValueError("MATLAB transpose accepts exactly one input.")
            return f"np.asarray({args[0]}).T"
        if name in {"mrdivide", "mldivide"}:
            if len(args) != 2:
                raise ValueError(f"MATLAB {name} requires exactly two inputs.")
            left_kind = self._operand_kind(arguments[0])
            right_kind = self._operand_kind(arguments[1])
            left, right = args
            if name == "mrdivide":
                if right_kind == "scalar":
                    return f"({left} / {right})"
                if left_kind == "scalar":
                    return f"({left} * np.linalg.pinv({right}))"
                return f"np.linalg.lstsq(np.asarray({right}).conj().T, np.asarray({left}).conj().T, rcond=None)[0].conj().T"
            if left_kind == "scalar":
                return f"({right} / {left})"
            if right_kind == "scalar":
                return f"(np.linalg.pinv({left}) * {right})"
            return f"np.linalg.lstsq({left}, {right}, rcond=None)[0]"
        if name == "mtimes":
            if len(args) != 2:
                raise ValueError("MATLAB mtimes requires exactly two inputs.")
            left_kind = self._operand_kind(arguments[0])
            right_kind = self._operand_kind(arguments[1])
            operator = "*" if left_kind == "scalar" or right_kind == "scalar" else "@"
            return f"({args[0]} {operator} {args[1]})"
        if name == "mpower":
            if len(args) != 2:
                raise ValueError("MATLAB mpower requires exactly two inputs.")
            if self._operand_kind(arguments[0]) == "scalar":
                return f"({args[0]} ** {args[1]})"
            return f"np.linalg.matrix_power({args[0]}, int({args[1]}))"
        if name == "all":
            if not 1 <= len(args) <= 2:
                raise ValueError("MATLAB all supports an input and optional dimension in this subset.")
            known_axis = self._known_axis(arguments[0])
            if len(args) > 1:
                dimension = self._constant_number(arguments[1])
                axis = str(int(dimension) - 1) if dimension is not None and dimension > 0 and float(dimension).is_integer() else f"(int({args[1]}) - 1)"
            else:
                axis = str(known_axis) if known_axis is not None else f"next((i for i, n in enumerate(np.shape({args[0]})) if n != 1), 0)"
            source_fact = self._operand_facts.get(id(arguments[0]))
            if source_fact is not None and source_fact.kind == "scalar":
                if len(args) == 1:
                    return f"np.asarray({args[0]}, dtype=bool).reshape(1, 1)"
                dimension = self._constant_number(arguments[1]) if len(args) > 1 else None
                if dimension is not None and (not float(dimension).is_integer() or dimension <= 0):
                    raise ValueError("MATLAB all dimension must be a positive integer.")
                if dimension is not None:
                    return f"np.asarray({args[0]}, dtype=bool).reshape(1, 1)"
            if len(args) > 1:
                dimension = self._constant_number(arguments[1])
                if dimension is not None:
                    if not float(dimension).is_integer() or dimension <= 0:
                        raise ValueError("MATLAB all dimension must be a positive integer.")
                    if source_fact is not None and source_fact.shape is not None:
                        if int(dimension) > len(source_fact.shape):
                            return f"np.asarray({args[0]}, dtype=bool)"
                        axis = int(dimension) - 1
                        return f"np.all({args[0]}, axis={axis}, keepdims=True)"
                return f"(lambda __pt_dim: (np.asarray({args[0]}, dtype=bool) if int(__pt_dim) > np.ndim({args[0]}) else (np.all({args[0]}, axis=int(__pt_dim) - 1, keepdims=True).reshape(1, 1) if np.ndim({args[0]}) == 1 else np.all({args[0]}, axis=int(__pt_dim) - 1, keepdims=True))) if float(__pt_dim).is_integer() and int(__pt_dim) > 0 else (_ for _ in ()).throw(ValueError('MATLAB all dimension must be a positive integer')))({args[1]})"
            if source_fact is not None and source_fact.shape is not None and len(source_fact.shape) == 2:
                return f"np.all({args[0]}, axis={axis}, keepdims=True)"
            return f"(np.all({args[0]}, axis={axis}, keepdims=True).reshape(1, 1) if np.ndim({args[0]}) == 1 else np.all({args[0]}, axis={axis}, keepdims=True))"
        if name == "max":
            if len(args) == 1:
                known_axis = self._known_axis(arguments[0])
                axis = str(known_axis) if known_axis is not None else f"next((i for i, n in enumerate(np.shape({args[0]})) if n != 1), 0)"
                fact = self._operand_facts.get(id(arguments[0]))
                if fact is not None and fact.kind == "scalar":
                    return f"np.asarray({args[0]}).reshape(1, 1)"
                if fact is not None and fact.shape is not None and len(fact.shape) == 2:
                    return f"np.max({args[0]}, axis={axis}, keepdims=True)"
                return f"(np.max({args[0]}, axis={axis}, keepdims=True).reshape(1, 1) if np.ndim({args[0]}) == 1 else np.max({args[0]}, axis={axis}, keepdims=True))"
            if len(args) == 2:
                return f"np.maximum({args[0]}, {args[1]})"
            raise ValueError("This subset supports max(A) and elementwise max(A, B) only.")
        if name == "size":
            if not args:
                raise ValueError("MATLAB size requires an input.")
            if len(args) not in (1, 2):
                raise ValueError("MATLAB size supports one input and an optional dimension in this subset.")
            if len(args) == 1:
                return f"((1, 1) if np.ndim({args[0]}) == 0 else np.shape({args[0]}))"
            return f"(lambda __pt_dim: (np.shape({args[0]})[int(__pt_dim) - 1] if float(__pt_dim).is_integer() and 0 < int(__pt_dim) <= np.ndim({args[0]}) else (1 if float(__pt_dim).is_integer() and int(__pt_dim) > np.ndim({args[0]}) else (_ for _ in ()).throw(ValueError('MATLAB size dimension must be a positive integer')))))({args[1]})"
        if name == "randn":
            if not args:
                return "np.random.standard_normal()"
            if len(args) == 1:
                return f"(lambda __pt_dims: np.random.standard_normal((int(__pt_dims[0]), int(__pt_dims[0]))) if len(__pt_dims) == 1 else np.random.standard_normal(tuple(int(v) for v in __pt_dims))) (np.asarray({args[0]}).ravel() if np.ndim({args[0]}) > 0 else np.asarray([{args[0]}]))"
            return f"np.random.standard_normal(({', '.join(f'int({arg})' for arg in args)}))"
            return f"np.random.standard_normal(({', '.join(args)}))"
        if name in {"clear", "clc"}:
            return "None"
        target = _FUNCTIONS.get(name)
        if target is None:
            raise ValueError(f"Function '{name}' has no implemented code-generation mapping.")
        return f"{target}({joined})"

    def _constant_number(self, expression: Expression):
        """Evaluate only side-effect-free numeric expressions known at translation time."""
        import operator
        binary = {
            "+": operator.add, "-": operator.sub, "*": operator.mul,
            ".*": operator.mul, "/": operator.truediv, "./": operator.truediv,
            "^": operator.pow, ".^": operator.pow,
        }
        if isinstance(expression, Literal):
            try:
                value = ast.literal_eval(expression.raw)
                return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
            except (ValueError, SyntaxError):
                return None
        if isinstance(expression, Name):
            if expression.value == "pi":
                import math
                return math.pi
            return self._static_values.get(expression.value)
        if isinstance(expression, UnaryExpression):
            value = self._constant_number(expression.operand)
            if value is None:
                return None
            return -value if expression.operator == "-" else value if expression.operator == "+" else None
        if isinstance(expression, BinaryExpression) and expression.operator in binary:
            left = self._constant_number(expression.left)
            right = self._constant_number(expression.right)
            if left is None or right is None:
                return None
            try:
                value = binary[expression.operator](left, right)
                return value if isinstance(value, (int, float)) and abs(value) != float("inf") else None
            except (ArithmeticError, OverflowError, ValueError):
                return None
        if isinstance(expression, ReferenceExpression) and isinstance(expression.base, Name) and expression.base.value == "size" and len(expression.arguments) == 2:
            source_fact = self._operand_facts.get(id(expression.arguments[0]))
            dimension = self._constant_number(expression.arguments[1])
            if source_fact is not None and source_fact.shape is not None and dimension is not None and float(dimension).is_integer() and dimension > 0:
                index = int(dimension) - 1
                return source_fact.shape[index] if index < len(source_fact.shape) else 1
        return None

    def _remember_assignment(self, target: Name, value: Expression) -> None:
        constant = self._constant_number(value)
        literal_string = self._literal_string(value)
        if constant is not None:
            self._static_values[target.value] = constant
            self._static_strings.pop(target.value, None)
            self._static_kinds[target.value] = "scalar"
        elif literal_string is not None:
            self._static_values.pop(target.value, None)
            self._static_strings[target.value] = literal_string
            self._static_kinds[target.value] = "string"
        elif isinstance(value, (MatrixExpression, RangeExpression)):
            self._static_values.pop(target.value, None)
            self._static_strings.pop(target.value, None)
            self._static_kinds[target.value] = "array"
        elif isinstance(value, UnaryExpression) and value.operator in {"'", ".'"}:
            self._static_values.pop(target.value, None)
            self._static_strings.pop(target.value, None)
            self._static_kinds[target.value] = "array"
        else:
            self._static_values.pop(target.value, None)
            self._static_strings.pop(target.value, None)
            kind = self._operand_kind(value)
            if kind is None:
                self._static_kinds.pop(target.value, None)
            else:
                self._static_kinds[target.value] = kind

    def _operand_kind(self, expression: Expression) -> str | None:
        """Read operand classification produced by semantic analysis."""
        fact = self._operand_facts.get(id(expression))
        if fact is not None and fact.kind in {"scalar", "array"}:
            return fact.kind
        if isinstance(expression, Literal):
            try:
                float(expression.raw)
                return "scalar"
            except (TypeError, ValueError):
                return None
        if isinstance(expression, Name) and expression.value in {"pi", "end"}:
            return "scalar"
        return None

    def _constant_range(self, expression: RangeExpression):
        start = self._constant_number(expression.start)
        stop = self._constant_number(expression.end)
        step = self._constant_number(expression.step) if expression.step is not None else 1
        if start is None or stop is None or step is None or step == 0:
            return None
        if (step > 0 and start > stop) or (step < 0 and start < stop):
            return []
        count = max(0, int(__import__("math").floor((stop - start) / step + 1e-12)) + 1)
        values = [start + step * index for index in range(count)]
        tolerance = 1e-12 * max(1.0, abs(start), abs(stop))
        return [value for value in values if value <= stop + tolerance] if step > 0 else [value for value in values if value >= stop - tolerance]

    def _expr(self, expression: Expression) -> str:
        if isinstance(expression, Name):
            constants = {"pi": "np.pi", "eps": "np.finfo(float).eps", "true": "True", "false": "False"}
            return constants.get(expression.value, expression.value)
        if isinstance(expression, Literal):
            try:
                value = ast.literal_eval(expression.raw)
            except (ValueError, SyntaxError):
                if expression.kind == "number":
                    raise ValueError(f"Invalid MATLAB numeric literal: {expression.raw}")
                if expression.kind in {"char_array", "string"}:
                    # MISS_HIT token text is not consistently quote-preserving
                    # for command-form string arguments (for example: clear all).
                    return repr(expression.raw)
                raise ValueError(f"Unsupported MATLAB literal: {expression.raw}")
            return repr(value)
        if isinstance(expression, MatrixExpression):
            rows = ["[" + ", ".join(self._expr(item) for item in row) + "]" for row in expression.rows]
            if not rows:
                return "np.empty((0, 0))"
            if len(rows) == 1:
                return "np.array(" + rows[0] + ", ndmin=2)"
            return "np.array([" + ", ".join(rows) + "], ndmin=2)"
        if isinstance(expression, RangeExpression):
            folded = self._constant_range(expression)
            if folded is not None:
                start_value = self._constant_number(expression.start)
                step_value = self._constant_number(expression.step) if expression.step is not None else 1
                if not folded:
                    return "np.empty((1, 0), dtype=float)"
                return f"({start_value!r} + {step_value!r} * np.arange({len(folded)}, dtype=float)).reshape(1, -1)"
            start = self._expr(expression.start)
            end = self._expr(expression.end)
            step = self._expr(expression.step) if expression.step is not None else "1"
            return f"(lambda __s, __d, __e: (__s + __d * np.arange(max(0, int(np.floor((__e - __s) / __d + 1e-12 * max(1.0, abs((__e - __s) / __d)))) + 1), dtype=float)).reshape(1, -1) if __d != 0 else (_ for _ in ()).throw(ValueError('MATLAB colon step cannot be zero')))({start}, {step}, {end})"
        if isinstance(expression, ColonExpression):
            raise ValueError("Standalone colon indexing is not supported by this code-generation slice.")
        if isinstance(expression, UnaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved unary operator: {expression.operator}")
            operand = self._expr(expression.operand)
            if mapping.meaning == "conjugate_transpose":
                return f"np.conjugate(np.asarray({operand})).T"
            if mapping.meaning == "nonconjugate_transpose":
                return f"np.asarray({operand}).T"
            if mapping.meaning == "logical_not":
                return f"np.logical_not({operand})"
            return f"({mapping.python_operator}{operand})"
        if isinstance(expression, BinaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved binary operator: {expression.operator}")
            left, right = self._expr(expression.left), self._expr(expression.right)
            left_kind = self._operand_kind(expression.left)
            right_kind = self._operand_kind(expression.right)
            if mapping.meaning == "matrix_multiplication":
                if left_kind == "scalar" or right_kind == "scalar":
                    return f"({left} * {right})"
                return f"({left} @ {right})"
            if mapping.meaning == "matrix_power":
                if left_kind == "scalar":
                    return f"({left} ** {right})"
                return f"np.linalg.matrix_power({left}, int({right}))"
            if mapping.meaning == "matrix_right_division":
                if right_kind == "scalar":
                    return f"({left} / {right})"
                if left_kind == "scalar":
                    return f"({left} * np.linalg.pinv({right}))"
                return f"np.linalg.lstsq(np.asarray({right}).conj().T, np.asarray({left}).conj().T, rcond=None)[0].conj().T"
            if mapping.meaning == "matrix_left_division":
                if left_kind == "scalar":
                    return f"({right} / {left})"
                if right_kind == "scalar":
                    return f"(np.linalg.pinv({left}) * {right})"
                return f"np.linalg.lstsq({left}, {right}, rcond=None)[0]"
            if mapping.reverse_operands:
                return f"({right} {mapping.python_operator} {left})"
            if mapping.meaning == "elementwise_logical_and":
                return f"np.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"np.logical_or({left}, {right})"
            if mapping.meaning == "short_circuit_and":
                return f"(bool({left}) and bool({right}))"
            if mapping.meaning == "short_circuit_or":
                return f"(bool({left}) or bool({right}))"
            if mapping.lowering:
                raise ValueError(f"Operator '{expression.operator}' requires an unimplemented helper: {mapping.lowering}")
            return f"({left} {mapping.python_operator} {right})"
        if isinstance(expression, ReferenceExpression):
            resolution = self._references.get(id(expression))
            if resolution is None:
                raise ValueError("Reference has no semantic resolution.")
            if resolution.kind == ReferenceKind.ARRAY_INDEX:
                if not isinstance(expression.base, Name):
                    raise ValueError("Only named arrays can be indexed.")
                indices = [
                    self._index_argument(arg, expression.base.value, position, len(expression.arguments))
                    for position, arg in enumerate(expression.arguments)
                ]
                if len(indices) == 1:
                    if isinstance(expression.arguments[0], ColonExpression):
                        return f"np.asarray({expression.base.value}).ravel(order='F').reshape(-1, 1)"
                    selected = f"np.asarray({expression.base.value}).ravel(order='F')[{indices[0]}]"
                    return f"({selected}.reshape(1, -1) if np.ndim({selected}) > 0 and np.asarray({expression.base.value}).ndim == 2 and np.asarray({expression.base.value}).shape[0] == 1 else {selected}.reshape(-1, 1) if np.ndim({selected}) > 0 else {selected})"
                return f"np.asarray({expression.base.value})[({', '.join(indices)},)]"
            name = expression.base.value if isinstance(expression.base, Name) else ""
            target = _FUNCTIONS.get(name)
            if target is None:
                raise ValueError(f"Function '{name}' has no implemented code-generation mapping.")
            return self._function_call(name, expression.arguments)
        if isinstance(expression, CommandCallExpression):
            target = _FUNCTIONS.get(expression.name)
            if target is None:
                raise ValueError(f"Command-form function '{expression.name}' has no implemented mapping.")
            return self._function_call(expression.name, expression.arguments)
        if isinstance(expression, UnsupportedExpression):
            raise ValueError(f"Unsupported MATLAB expression: {expression.node_type}")
        raise ValueError(f"Unsupported expression type: {type(expression).__name__}")


def generate_python(analysis: SemanticAnalysis) -> CodeGenerationResult:
    return PythonGenerator().generate(analysis)


def translate_script(script: Script) -> tuple[SemanticAnalysis, CodeGenerationResult]:
    analysis = analyze_script(script)
    return analysis, generate_python(analysis)
