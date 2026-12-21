"""Lexer for OpenUI Lang 1.0, matching @openuidev/lang-core byte-for-byte."""

import json
import math
from typing import List, Optional, Union

from .tokens import T, Token


def _is_alpha_start(c: str) -> bool:
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_"


def _is_ident_char(c: str) -> bool:
    return _is_alpha_start(c) or ("0" <= c <= "9")


def _parse_js_number(raw: str) -> Union[int, float]:
    try:
        if "." not in raw and "e" not in raw and "E" not in raw:
            val = int(raw, 10)
            return val
        f = float(raw)
        if math.isnan(f) or math.isinf(f):
            return f
        if f.is_integer() and abs(f) < 1e16:
            return int(f)
        return f
    except ValueError:
        return math.nan


def tokenize(src: str) -> List[Token]:
    tokens: List[Token] = []
    i = 0
    n = len(src)

    while i < n:
        while i < n and src[i] in (" ", "\t", "\r"):
            i += 1
        if i >= n:
            break

        c = src[i]

        if c == "\n":
            tokens.append(Token(T.Newline, start=i))
            i += 1
            continue

        if c == "(":
            tokens.append(Token(T.LParen))
            i += 1
            continue
        if c == ")":
            tokens.append(Token(T.RParen))
            i += 1
            continue
        if c == "[":
            tokens.append(Token(T.LBrack))
            i += 1
            continue
        if c == "]":
            tokens.append(Token(T.RBrack))
            i += 1
            continue
        if c == "{":
            tokens.append(Token(T.LBrace))
            i += 1
            continue
        if c == "}":
            tokens.append(Token(T.RBrace))
            i += 1
            continue
        if c == ",":
            tokens.append(Token(T.Comma))
            i += 1
            continue
        if c == ":":
            tokens.append(Token(T.Colon))
            i += 1
            continue

        if c == "=":
            if i + 1 < n and src[i + 1] == "=":
                tokens.append(Token(T.EqEq))
                i += 2
            else:
                tokens.append(Token(T.Equals))
                i += 1
            continue

        if c == "!":
            if i + 1 < n and src[i + 1] == "=":
                tokens.append(Token(T.NotEq))
                i += 2
            else:
                tokens.append(Token(T.Not))
                i += 1
            continue

        if c == ">":
            if i + 1 < n and src[i + 1] == "=":
                tokens.append(Token(T.GreaterEq))
                i += 2
            else:
                tokens.append(Token(T.Greater))
                i += 1
            continue

        if c == "<":
            if i + 1 < n and src[i + 1] == "=":
                tokens.append(Token(T.LessEq))
                i += 2
            else:
                tokens.append(Token(T.Less))
                i += 1
            continue

        if c == "&":
            if i + 1 < n and src[i + 1] == "&":
                tokens.append(Token(T.And))
                i += 2
            else:
                tokens.append(Token(T.And))
                i += 1
            continue

        if c == "|":
            if i + 1 < n and src[i + 1] == "|":
                tokens.append(Token(T.Or))
                i += 2
            else:
                tokens.append(Token(T.Or))
                i += 1
            continue

        if c == ".":
            tokens.append(Token(T.Dot))
            i += 1
            continue
        if c == "?":
            tokens.append(Token(T.Question))
            i += 1
            continue
        if c == "+":
            tokens.append(Token(T.Plus))
            i += 1
            continue
        if c == "*":
            tokens.append(Token(T.Star))
            i += 1
            continue

        if c == "#" or (c == "/" and i + 1 < n and src[i + 1] == "/"):
            while i < n and src[i] != "\n":
                i += 1
            continue

        if c == "/":
            tokens.append(Token(T.Slash))
            i += 1
            continue
        if c == "%":
            tokens.append(Token(T.Percent))
            i += 1
            continue

        if c == '"':
            start = i
            i += 1
            is_closed = False
            while i < n:
                if src[i] == "\\":
                    i += 2
                elif src[i] == '"':
                    i += 1
                    is_closed = True
                    break
                else:
                    i += 1
            raw_string = src[start:i]
            try:
                valid_json_string = raw_string if is_closed else raw_string + '"'
                # Allow control characters inside multiline strings (spec 1.3/1.4: strings may hold raw newlines)
                parsed = json.loads(valid_json_string, strict=False)
                tokens.append(Token(T.Str, v=parsed))
            except Exception:
                stripped = raw_string[1:-1] if is_closed and len(raw_string) >= 2 else raw_string[1:]
                tokens.append(Token(T.Str, v=stripped))
            continue

        if c == "'":
            i += 1
            chars: List[str] = []
            while i < n:
                if src[i] == "\\":
                    i += 1
                    if i < n:
                        esc = src[i]
                        if esc == "'":
                            chars.append("'")
                        elif esc == "\\":
                            chars.append("\\")
                        elif esc == "n":
                            chars.append("\n")
                        elif esc == "t":
                            chars.append("\t")
                        else:
                            chars.append(esc)
                        i += 1
                elif src[i] == "'":
                    i += 1
                    break
                else:
                    chars.append(src[i])
                    i += 1
            tokens.append(Token(T.Str, v="".join(chars)))
            continue

        if c == "-":
            prev: Optional[Token] = tokens[-1] if tokens else None
            after_value = prev is not None and prev.t in (
                T.Num,
                T.Str,
                T.Ident,
                T.Type,
                T.RParen,
                T.RBrack,
                T.TrueLit,
                T.FalseLit,
                T.NullLit,
                T.StateVar,
                T.BuiltinCall,
            )
            if not after_value and i + 1 < n and "0" <= src[i + 1] <= "9":
                pass
            else:
                tokens.append(Token(T.Minus))
                i += 1
                continue

        is_digit = "0" <= c <= "9"
        is_neg_digit = c == "-" and i + 1 < n and "0" <= src[i + 1] <= "9"
        if is_digit or is_neg_digit:
            start = i
            if src[i] == "-":
                i += 1
            while i < n and "0" <= src[i] <= "9":
                i += 1
            if i < n and src[i] == "." and i + 1 < n and "0" <= src[i + 1] <= "9":
                i += 1
                while i < n and "0" <= src[i] <= "9":
                    i += 1
            if i < n and src[i] in ("e", "E"):
                i += 1
                if i < n and src[i] in ("+", "-"):
                    i += 1
                while i < n and "0" <= src[i] <= "9":
                    i += 1
            tokens.append(Token(T.Num, v=_parse_js_number(src[start:i])))
            continue

        if c == "$" and i + 1 < n and _is_alpha_start(src[i + 1]):
            start = i
            i += 1
            while i < n and _is_ident_char(src[i]):
                i += 1
            tokens.append(Token(T.StateVar, v=src[start:i], start=start))
            continue

        if _is_alpha_start(c):
            start = i
            while i < n and _is_ident_char(src[i]):
                i += 1
            word = src[start:i]
            if word == "true":
                tokens.append(Token(T.TrueLit))
                continue
            if word == "false":
                tokens.append(Token(T.FalseLit))
                continue
            if word == "null":
                tokens.append(Token(T.NullLit))
                continue
            kind = T.Type if "A" <= c <= "Z" else T.Ident
            tokens.append(Token(kind, v=word, start=start))
            continue

        if c == "@" and i + 1 < n and _is_alpha_start(src[i + 1]):
            i += 1
            start = i
            while i < n and _is_ident_char(src[i]):
                i += 1
            tokens.append(Token(T.BuiltinCall, v=src[start:i]))
            continue

        i += 1

    tokens.append(Token(T.EOF, start=n))
    return tokens
