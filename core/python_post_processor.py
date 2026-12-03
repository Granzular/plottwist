"""Apply verified compatibility corrections to generated Python source."""

import ast
from bisect import bisect_left
from io import StringIO
from itertools import accumulate
import tokenize

from .python_compatibility import STEM_APIS, find_resolved_calls


# Entries pair an obsolete keyword with the APIs for which removal is safe.
TOKEN_REMOVAL_RULES = (('use_line_collection', STEM_APIS),)
_HORIZONTAL_SPACE = ' \t\f'
_LAYOUT_TOKENS = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}


class PythonPostProcessor:
    def __init__(self, *, token_removal_rules=TOKEN_REMOVAL_RULES):
        self._keywords_by_api = {}
        for keyword, apis in token_removal_rules:
            for api in apis:
                self._keywords_by_api.setdefault(api, set()).add(keyword)

    def process(self, source: str) -> str:
        """Run the processing tasks in order and return the resulting source."""
        for task in (self._remove_tokens,):
            source = task(source)
        return source

    def _remove_tokens(self, source):
        calls = find_resolved_calls(ast.parse(source), self._keywords_by_api, for_rewrite=True)
        # Removing a literal value cannot drop an evaluated call or name lookup.
        keywords = [
            keyword
            for api, call in calls
            for keyword in call.keywords
            if keyword.arg in self._keywords_by_api[api] and isinstance(keyword.value, ast.Constant)
        ]
        if not keywords:
            return source

        lines = StringIO(source, newline='').readlines()
        encoded_lines = [line.encode('utf-8') for line in lines]
        offsets = list(accumulate(map(len, lines), initial=0))
        tokens = []
        comments = {}
        for token in tokenize.generate_tokens(StringIO(source, newline=None).readline):
            if token.type == tokenize.COMMENT:
                comments[token.start[0]] = token.start[1]
            elif token.type not in _LAYOUT_TOKENS:
                tokens.append(token)

        token_starts = [token.start for token in tokens]
        removals = []
        for keyword in keywords:
            start, end = _argument_span(keyword, encoded_lines, tokens, token_starts)
            removals.extend(_line_removals(lines, offsets, comments, start, end))

        parts = []
        cursor = 0
        for start, end in sorted(removals):
            parts.append(source[cursor:start])
            cursor = max(cursor, end)
        parts.append(source[cursor:])
        return ''.join(parts)


def _argument_span(keyword, lines, tokens, token_starts):
    # AST columns count UTF-8 bytes, while tokenize columns count characters.
    start = keyword.lineno, len(lines[keyword.lineno - 1][:keyword.col_offset].decode('utf-8'))
    end = keyword.end_lineno, len(lines[keyword.end_lineno - 1][:keyword.end_col_offset].decode('utf-8'))
    previous = tokens[bisect_left(token_starts, start) - 1]
    next_index = bisect_left(token_starts, end)
    following = tokens[next_index]
    has_comma = _is_operator(following, ',')
    closing = tokens[next_index + 1] if has_comma else following
    if _is_operator(previous, ',') and previous.end[0] == start[0] and _is_operator(closing, ')'):
        return previous.start, end
    return start, following.end if has_comma else end


def _is_operator(token, operator):
    return token.type == tokenize.OP and token.string == operator


def _line_removals(lines, offsets, comments, start, end):
    for row in range(start[0], end[0] + 1):
        line = lines[row - 1].rstrip('\r\n')
        offset = offsets[row - 1]
        indentation = len(line) - len(line.lstrip(_HORIZONTAL_SPACE))
        left = start[1] if row == start[0] else indentation
        right = end[1] if row == end[0] else len(line)
        comment = comments.get(row)
        if comment is not None and left <= comment < right:
            right = len(line[:comment].rstrip(_HORIZONTAL_SPACE))
        if right <= left:
            continue
        prefix = line[:left].strip(_HORIZONTAL_SPACE)
        suffix = line[right:]
        remaining = suffix.lstrip(_HORIZONTAL_SPACE)
        if not prefix and not remaining:
            yield offset, offsets[row]
        else:
            if not prefix or not remaining.startswith('#'):
                right += len(suffix) - len(remaining)
            yield offset + left, offset + right
