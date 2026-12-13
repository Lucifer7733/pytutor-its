"""Executable models of each misconception ("buggy interpreters").

Each model rewrites a snippet's syntax tree to follow the faulty rule, runs it,
and returns what a learner holding that misconception would PREDICT. These
are predictions of a mental model, never claims about real Python behaviour;
real behaviour comes only from run_actual().
"""
from __future__ import annotations
import ast
import contextlib
import io


def _run(tree_or_src) -> str:
    code = compile(tree_or_src, "<snippet>", "exec") if not isinstance(tree_or_src, str) \
        else compile(tree_or_src, "<snippet>", "exec")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(code, {"__builtins__": {"print": print}}, {})
    return " ".join(buf.getvalue().split())


def run_actual(src: str) -> str:
    """What CPython really does. A SyntaxError is reported as 'SyntaxError'."""
    try:
        return _run(src)
    except SyntaxError:
        return "SyntaxError"


class _SwapAndOr(ast.NodeTransformer):           # M1
    def visit_BoolOp(self, node):
        self.generic_visit(node)
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        return node


class _ElifAsIf(ast.NodeTransformer):            # M2
    def _flatten(self, node):
        out = [node]
        while len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
            nxt = node.orelse[0]
            node.orelse = []
            out.append(nxt)
            node = nxt
        return out

    def visit_If(self, node):
        chain = self._flatten(node)          # flatten the whole chain first
        for n in chain:                      # then transform nested blocks
            n.body = [s for stmt in n.body for s in _as_list(self.visit(stmt))]
            n.orelse = [s for stmt in n.orelse for s in _as_list(self.visit(stmt))]
        return chain


def _as_list(x):
    return x if isinstance(x, list) else [x]


class _EqAsAssign(ast.NodeTransformer):          # M3
    def visit_Compare(self, node):
        self.generic_visit(node)
        if (len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)
                and isinstance(node.left, ast.Name)):
            return ast.NamedExpr(target=ast.Name(node.left.id, ast.Store()), value=node.comparators[0])
        return node


class _MostSpecificWins(ast.NodeTransformer):    # M4
    """For a chain testing one variable against constants with > / >= (or < / <=),
    run the branch whose true condition is the most specific (largest lower
    bound, or smallest upper bound), regardless of its position."""
    def visit_If(self, node):
        chain, cur = [], node
        while True:
            chain.append(cur)
            if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
                cur = cur.orelse[0]
            else:
                break
        final_else = cur.orelse
        conds = []
        for br in chain:
            t = br.test
            if not (isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.left, ast.Name)
                    and isinstance(t.comparators[0], ast.Constant)):
                return node
            conds.append((t.left.id, type(t.ops[0]), t.comparators[0].value))
        if len(conds) < 2 or len({c[0] for c in conds}) != 1:
            return node
        lower = all(op in (ast.Gt, ast.GtE) for _, op, _ in conds)
        upper = all(op in (ast.Lt, ast.LtE) for _, op, _ in conds)
        if not (lower or upper):
            return node
        order = sorted(range(len(chain)), key=lambda i: conds[i][2], reverse=lower)
        new = None
        for i in reversed(order):    # rebuild with most specific condition first
            br = chain[i]
            new = ast.If(test=br.test, body=br.body, orelse=[new] if new else final_else)
        return new


MODELS = {
    "M1_and_or_confusion": _SwapAndOr,
    "M2_elif_as_independent_if": _ElifAsIf,
    "M3_assignment_as_comparison": _EqAsAssign,
    "M4_branch_order_irrelevant": _MostSpecificWins,
}


def predict(misconception: str, src: str) -> str | None:
    """Output a learner holding `misconception` would predict, or None if the model
    cannot be applied (e.g. the snippet is not valid Python)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    tree = MODELS[misconception]().visit(tree)
    ast.fix_missing_locations(tree)
    try:
        return _run(tree)
    except Exception:
        return None
