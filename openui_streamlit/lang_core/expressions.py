"""Pratt precedence expression parser for OpenUI Lang 1.0."""

from typing import List, Tuple

from .ast_nodes import ASTNode
from .builtins import is_builtin
from .ecmascript import to_js_string
from .tokens import T, Token

PREC_TERNARY = 1
PREC_OR = 2
PREC_AND = 3
PREC_EQ = 4
PREC_CMP = 5
PREC_ADD = 6
PREC_MUL = 7
PREC_UNARY = 8
PREC_MEMBER = 9

_INFIX_PREC = {
    T.Question: PREC_TERNARY,
    T.Or: PREC_OR,
    T.And: PREC_AND,
    T.EqEq: PREC_EQ,
    T.NotEq: PREC_EQ,
    T.Greater: PREC_CMP,
    T.Less: PREC_CMP,
    T.GreaterEq: PREC_CMP,
    T.LessEq: PREC_CMP,
    T.Plus: PREC_ADD,
    T.Minus: PREC_ADD,
    T.Star: PREC_MUL,
    T.Slash: PREC_MUL,
    T.Percent: PREC_MUL,
    T.Dot: PREC_MEMBER,
    T.LBrack: PREC_MEMBER,
}


def parse_expression(tokens: List[Token]) -> ASTNode:
    pos = 0
    n = len(tokens)

    def cur() -> Token:
        return tokens[pos] if pos < n else Token(T.EOF)

    def adv() -> Token:
        nonlocal pos
        tok = cur()
        pos += 1
        return tok

    def eat(kind: T) -> None:
        nonlocal pos
        if cur().t == kind:
            pos += 1

    def parse_expr(min_prec: int = 0) -> ASTNode:
        left = parse_prefix()
        while _INFIX_PREC.get(cur().t, 0) > min_prec:
            left = parse_infix(left)
        return left

    def parse_prefix() -> ASTNode:
        tok = cur()

        if tok.t == T.Str:
            adv()
            return {"k": "Str", "v": tok.v}
        if tok.t == T.Num:
            adv()
            return {"k": "Num", "v": tok.v}
        if tok.t == T.TrueLit:
            adv()
            return {"k": "Bool", "v": True}
        if tok.t == T.FalseLit:
            adv()
            return {"k": "Bool", "v": False}
        if tok.t == T.NullLit:
            adv()
            return {"k": "Null"}
        if tok.t == T.LBrack:
            return parse_arr()
        if tok.t == T.LBrace:
            return parse_obj()

        if tok.t == T.StateVar:
            name = str(tok.v)
            adv()
            if cur().t == T.Equals:
                adv()
                return {"k": "Assign", "target": name, "value": parse_expr(0)}
            return {"k": "StateRef", "n": name}

        if tok.t == T.Type:
            name = str(tok.v)
            next_t = tokens[pos + 1].t if pos + 1 < n else T.EOF
            if next_t == T.LParen and (not is_builtin(name) or name == "Action"):
                return parse_comp()
            adv()
            return {"k": "Ref", "n": name}

        if tok.t == T.BuiltinCall:
            next_t = tokens[pos + 1].t if pos + 1 < n else T.EOF
            if next_t == T.LParen:
                call = parse_comp()
                if call.get("k") == "Comp" and not is_builtin(call["name"]):
                    call["fn"] = True
                return call
            adv()
            return {"k": "Ref", "n": str(tok.v)}

        if tok.t == T.Ident:
            adv()
            return {"k": "Ref", "n": str(tok.v)}

        if tok.t == T.Not:
            adv()
            return {"k": "UnaryOp", "op": "!", "operand": parse_expr(PREC_UNARY)}

        if tok.t == T.Minus:
            adv()
            return {"k": "UnaryOp", "op": "-", "operand": parse_expr(PREC_UNARY)}

        if tok.t == T.LParen:
            adv()
            inner = parse_expr(0)
            eat(T.RParen)
            return inner

        adv()
        return {"k": "Null"}

    def parse_infix(left: ASTNode) -> ASTNode:
        tok = cur()
        if tok.t == T.Plus:
            adv()
            return {"k": "BinOp", "op": "+", "left": left, "right": parse_expr(PREC_ADD)}
        if tok.t == T.Minus:
            adv()
            return {"k": "BinOp", "op": "-", "left": left, "right": parse_expr(PREC_ADD)}
        if tok.t == T.Star:
            adv()
            return {"k": "BinOp", "op": "*", "left": left, "right": parse_expr(PREC_MUL)}
        if tok.t == T.Slash:
            adv()
            return {"k": "BinOp", "op": "/", "left": left, "right": parse_expr(PREC_MUL)}
        if tok.t == T.Percent:
            adv()
            return {"k": "BinOp", "op": "%", "left": left, "right": parse_expr(PREC_MUL)}
        if tok.t == T.EqEq:
            adv()
            return {"k": "BinOp", "op": "==", "left": left, "right": parse_expr(PREC_EQ)}
        if tok.t == T.NotEq:
            adv()
            return {"k": "BinOp", "op": "!=", "left": left, "right": parse_expr(PREC_EQ)}
        if tok.t == T.Greater:
            adv()
            return {"k": "BinOp", "op": ">", "left": left, "right": parse_expr(PREC_CMP)}
        if tok.t == T.Less:
            adv()
            return {"k": "BinOp", "op": "<", "left": left, "right": parse_expr(PREC_CMP)}
        if tok.t == T.GreaterEq:
            adv()
            return {"k": "BinOp", "op": ">=", "left": left, "right": parse_expr(PREC_CMP)}
        if tok.t == T.LessEq:
            adv()
            return {"k": "BinOp", "op": "<=", "left": left, "right": parse_expr(PREC_CMP)}
        if tok.t == T.And:
            adv()
            return {"k": "BinOp", "op": "&&", "left": left, "right": parse_expr(PREC_AND)}
        if tok.t == T.Or:
            adv()
            return {"k": "BinOp", "op": "||", "left": left, "right": parse_expr(PREC_OR)}
        if tok.t == T.Question:
            adv()
            then_branch = parse_expr(0)
            eat(T.Colon)
            else_branch = parse_expr(0)
            return {"k": "Ternary", "cond": left, "then": then_branch, "else": else_branch}
        if tok.t == T.Dot:
            adv()
            ft = cur()
            if ft.t in (T.Ident, T.Type, T.Str, T.Num):
                adv()
                field = to_js_string(ft.v)
            elif ft.t == T.StateVar:
                adv()
                field = str(ft.v).lstrip("$")
            else:
                adv()
                field = "?"
            return {"k": "Member", "obj": left, "field": field}
        if tok.t == T.LBrack:
            adv()
            idx = parse_expr(0)
            eat(T.RBrack)
            return {"k": "Index", "obj": left, "index": idx}
        return left

    def parse_comp() -> ASTNode:
        name = str(cur().v)
        adv()
        eat(T.LParen)
        args: List[ASTNode] = []
        while cur().t not in (T.RParen, T.EOF):
            args.append(parse_expr(0))
            if cur().t == T.Comma:
                adv()
        eat(T.RParen)
        return {"k": "Comp", "name": name, "args": args}

    def parse_arr() -> ASTNode:
        adv()
        els: List[ASTNode] = []
        while cur().t not in (T.RBrack, T.EOF):
            els.append(parse_expr(0))
            if cur().t == T.Comma:
                adv()
        eat(T.RBrack)
        return {"k": "Arr", "els": els}

    def parse_obj() -> ASTNode:
        adv()
        entries: List[Tuple[str, ASTNode]] = []
        while cur().t not in (T.RBrace, T.EOF):
            kt = cur()
            if kt.t in (T.Ident, T.Str, T.Type, T.Num):
                adv()
                key = to_js_string(kt.v)
            elif kt.t == T.StateVar:
                adv()
                key = str(kt.v).lstrip("$")
            else:
                adv()
                key = "?"
            eat(T.Colon)
            entries.append((key, parse_expr(0)))
            if cur().t == T.Comma:
                adv()
        eat(T.RBrace)
        return {"k": "Obj", "entries": entries}

    return parse_expr(0)
