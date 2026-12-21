"""Statement splitter and auto-closing for OpenUI Lang 1.0 streaming."""

from dataclasses import dataclass
from typing import List, Literal, Optional, Tuple, Union

from .tokens import T, Token


@dataclass
class RawStmt:
    id: str
    id_token_type: T
    tokens: List[Token]
    start: Optional[int] = None
    end: Optional[int] = None


def auto_close(src: str) -> Tuple[str, bool]:
    stack: List[str] = []
    in_str: Union[Literal[False], Literal['"', "'"]] = False
    esc = False

    for c in src:
        if esc:
            esc = False
            continue
        if c == "\\" and in_str:
            esc = True
            continue
        if in_str:
            if c == in_str:
                in_str = False
            continue
        if c == '"' or c == "'":
            in_str = c
            continue
        if c in ("(", "[", "{"):
            stack.append(c)
        elif c == ")" and stack and stack[-1] == "(":
            stack.pop()
        elif c == "]" and stack and stack[-1] == "[":
            stack.pop()
        elif c == "}" and stack and stack[-1] == "{":
            stack.pop()

    was_incomplete = bool(in_str) or len(stack) > 0
    if not was_incomplete:
        return src, False

    out = src
    if in_str:
        if esc:
            out += "\\"
        out += in_str
    for ch in reversed(stack):
        out += ")" if ch == "(" else ("]" if ch == "[" else "}")
    return out, True


def split_statements(tokens: List[Token]) -> List[RawStmt]:
    stmts: List[RawStmt] = []
    pos = 0
    n = len(tokens)

    while pos < n:
        while pos < n and tokens[pos].t == T.Newline:
            pos += 1
        if pos >= n or tokens[pos].t == T.EOF:
            break

        tok = tokens[pos]
        if tok.t not in (T.Ident, T.Type, T.StateVar):
            while pos < n and tokens[pos].t not in (T.Newline, T.EOF):
                pos += 1
            continue

        stmt_id = str(tok.v)
        id_token_type = tok.t
        pos += 1

        if pos >= n or tokens[pos].t != T.Equals:
            while pos < n and tokens[pos].t not in (T.Newline, T.EOF):
                pos += 1
            continue
        pos += 1

        expr: List[Token] = []
        depth = 0
        ternary_depth = 0

        while pos < n and tokens[pos].t != T.EOF:
            tt = tokens[pos].t
            if tt == T.Newline and depth <= 0 and ternary_depth <= 0:
                peek = pos + 1
                while peek < n and tokens[peek].t == T.Newline:
                    peek += 1
                next_t = tokens[peek].t if peek < n else T.EOF
                if next_t == T.Question or (next_t == T.Colon and ternary_depth > 0):
                    pos += 1
                    continue
                break
            if tt == T.Newline:
                pos += 1
                continue
            if tt in (T.LParen, T.LBrack, T.LBrace):
                depth += 1
            elif tt in (T.RParen, T.RBrack, T.RBrace) and depth > 0:
                depth -= 1
            elif tt == T.Question and depth == 0:
                ternary_depth += 1
            elif tt == T.Colon and depth == 0 and ternary_depth > 0:
                ternary_depth -= 1
            expr.append(tokens[pos])
            pos += 1

        if expr:
            end_offset = tokens[pos].start if pos < n else None
            stmts.append(
                RawStmt(
                    id=stmt_id,
                    id_token_type=id_token_type,
                    tokens=expr,
                    start=tok.start,
                    end=end_offset,
                )
            )

    return stmts
