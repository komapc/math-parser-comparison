"""The fifteen strategies, idiomatic Python.

The axis that actually distinguishes them is *representation* × *parse order*:

  representation         builder        used by
  ------------------     -----------    -------------------------------------
  pointer AST (tuples)   TupleBuilder   ast-*, multipass,
                                        multipass-reverse-fold (*)
  arena (flat list)      ArenaBuilder   ast-arena, multipass-arena/-bfs,
                                        multipass-reverse

  (*) An arena in C++/Rust/Haskell. In Python a list of tuples indexed by
      int is no closer to the hardware than nested tuples, only slower
      (A/B 43224528039: +5…9 % on the corpus with tuples), so here the
      fold builds the same tree as ast-pratt — see bench/TUNING.md.
  none (inline float)    DirectBuilder  direct-* (except direct-scannerless,
                                        which has no separate builder)

  parse order            driver              used by
  ------------------     -----------------   -------------------------------
  recursive descent      rd_parse            ast-recursive-descent, ast-arena,
                                              direct-rd
  shunting-yard          sy_parse            ast-shunting-yard,
                                              direct-shunting-yard
  Pratt                  pratt_parse         ast-pratt
  divide & conquer       _MP.parse           multipass, multipass-arena, -bfs,
                                              direct-mp
  reverse (bottom-up)    reverse_mp_parse    multipass-reverse
  reverse, fused         reverse_fold_parse  multipass-reverse-fold,
                                              direct-reverse
  (bytecode-vm is its own compile-then-run two-phase; direct-scannerless
  fuses the lexer into a character-level recursive-descent evaluator, with
  no separate driver+builder split — see scannerless_eval below)

A builder exposes num/var/neg/pos/binop returning its representation, plus
result() to collapse the root to a float given the variable environment.
"""
import math
from bisect import bisect_left

from .lexer import _NUMBER_RE, _IDENT_RE
from .lexer import (
    NUM, IDENT, PLUS, MINUS, STAR, SLASH, CARET, LPAREN, RPAREN, END, tokenize,
)

BIN_CHAR = {PLUS: "+", MINUS: "-", STAR: "*", SLASH: "/", CARET: "^"}
UNARY_PREC = 3


def bin_prec(kind: int) -> int:
    if kind in (PLUS, MINUS):
        return 1
    if kind in (STAR, SLASH):
        return 2
    if kind == CARET:
        return 4
    return -1


# bin_prec as a table indexed by token kind: a list index, not a call, in the
# drivers' hot loops (the kinds are 0..9, see lexer.py).
PREC = [bin_prec(k) for k in range(END + 1)]


# ---- IEEE-faithful arithmetic (match C++ double: no exceptions, nan/inf) -----
def _odd_int(e: float) -> bool:
    return e == int(e) and int(e) % 2 != 0


def _div(a: float, b: float) -> float:
    try:
        return a / b
    except ZeroDivisionError:
        # IEEE: 0/0 and nan/0 are nan; otherwise the sign of x/±0 is the
        # XOR of both signs (1/-0 = -inf), not the numerator's alone
        if a == 0.0 or math.isnan(a):
            return float("nan")
        neg = (math.copysign(1.0, a) < 0) != (math.copysign(1.0, b) < 0)
        return -math.inf if neg else math.inf


def _pow(a: float, b: float) -> float:
    try:
        return math.pow(a, b)
    except ValueError:
        # math.pow refuses two IEEE-defined cases C++ std::pow handles:
        # pow(±0, negative) = ±inf (negative only for -0 with an odd
        # integral exponent); negative base with fractional exponent = nan
        if a == 0.0 and b < 0.0:
            neg = math.copysign(1.0, a) < 0 and _odd_int(b)
            return -math.inf if neg else math.inf
        return float("nan")
    except OverflowError:
        # magnitude overflow; the result is negative only for a negative
        # base raised to an odd integral exponent
        neg = a < 0.0 and _odd_int(b)
        return -math.inf if neg else math.inf


def apply_bin(op: str, l: float, r: float) -> float:
    if op == "+":
        return l + r
    if op == "-":
        return l - r
    if op == "*":
        return l * r
    if op == "/":
        return _div(l, r)
    return _pow(l, r)  # "^"


# ---- representations (builders) ---------------------------------------------
def eval_ast(node, vars):
    k = node[0]
    if k == "num":
        return node[1]
    if k == "var":
        return vars[node[1]] if vars is not None else 0.0
    if k == "neg":
        return -eval_ast(node[1], vars)
    if k == "pos":
        return eval_ast(node[1], vars)
    return apply_bin(k, eval_ast(node[1], vars), eval_ast(node[2], vars))


class TupleBuilder:
    """Pointer-AST analog: nested immutable tuples."""

    def __init__(self, vars):
        self.vars = vars

    def num(self, v):       return ("num", v)
    def var(self, i):       return ("var", i)
    def neg(self, a):       return ("neg", a)
    def pos(self, a):       return ("pos", a)
    def binop(self, op, l, r): return (op, l, r)
    def result(self, root): return eval_ast(root, self.vars)


class ArenaBuilder:
    """Arena analog: one flat list; children referenced by integer index."""

    def __init__(self, vars):
        self.vars = vars
        self.nodes = []  # each: (kind, a, b, value)

    def _emit(self, node):
        self.nodes.append(node)
        return len(self.nodes) - 1

    def num(self, v):       return self._emit(("num", -1, -1, v))
    def var(self, i):       return self._emit(("var", i, -1, 0.0))
    def neg(self, a):       return self._emit(("neg", a, -1, 0.0))
    def pos(self, a):       return self._emit(("pos", a, -1, 0.0))
    def binop(self, op, l, r): return self._emit((op, l, r, 0.0))

    def _walk(self, i):
        kind, a, b, value = self.nodes[i]
        if kind == "num":
            return value
        if kind == "var":
            return self.vars[a] if self.vars is not None else 0.0
        if kind == "neg":
            return -self._walk(a)
        if kind == "pos":
            return self._walk(a)
        return apply_bin(kind, self._walk(a), self._walk(b))

    def result(self, root):
        return self._walk(root)


class DirectBuilder:
    """No tree: every node collapses to a float as it is built."""

    def __init__(self, vars):
        self.vars = vars

    def num(self, v):       return v
    def var(self, i):       return self.vars[i] if self.vars is not None else 0.0
    def neg(self, a):       return -a
    def pos(self, a):       return a
    def binop(self, op, l, r): return apply_bin(op, l, r)
    def result(self, root): return root


# ---- driver: recursive descent ----------------------------------------------
# Hand-tuned the way a compiler would tune it: power and primary are inlined
# into unary (they are not recursive on their own), and each rule reads the
# current token once. CPython inlines nothing; in C++ the compiler does this.
# Every Python driver was given the same treatment (2026-11 tuning audit);
# it was kept where CI measured a gain — RD, Pratt, shunting-yard, bytecode.
# The fused reducer's and multipass's versions measured no gain and were
# dropped; a narrower change to the fused reducer measured later (skip the
# fold() call on an empty segment, bench/TUNING.md) was kept.
def rd_parse(tokens, B):
    num = B.num; var = B.var; neg = B.neg; pos = B.pos; binop = B.binop  # cached bound methods
    i = 0

    def expr():
        nonlocal i
        left = term()
        k = tokens[i].kind
        while k == PLUS or k == MINUS:
            i += 1
            left = binop("+" if k == PLUS else "-", left, term())
            k = tokens[i].kind
        return left

    def term():
        nonlocal i
        left = unary()
        k = tokens[i].kind
        while k == STAR or k == SLASH:
            i += 1
            left = binop("*" if k == STAR else "/", left, unary())
            k = tokens[i].kind
        return left

    # unary   := ('+'|'-') unary | power
    # power   := primary ('^' unary)?
    # primary := NUM | IDENT | '(' expr ')'
    def unary():
        nonlocal i
        tok = tokens[i]; k = tok.kind
        if k == PLUS or k == MINUS:
            i += 1
            c = unary()
            return neg(c) if k == MINUS else pos(c)
        if k == NUM:
            i += 1; base = num(tok.value)
        elif k == IDENT:
            i += 1; base = var(int(tok.value))
        elif k == LPAREN:
            i += 1
            base = expr()
            if tokens[i].kind != RPAREN:
                raise ValueError(f"expected ')' at position {tokens[i].pos}")
            i += 1
        else:
            raise ValueError(f"expected number or '(' at position {tok.pos}")
        if tokens[i].kind == CARET:
            i += 1
            return binop("^", base, unary())
        return base

    root = expr()
    if tokens[i].kind != END:
        raise ValueError(f"unexpected token at position {tokens[i].pos}")
    return root


# ---- driver: Pratt / precedence climbing ------------------------------------
# nud is inlined into parse and the binding power is a table lookup (same
# hand-inlining as rd_parse).
def pratt_parse(tokens, B):
    num = B.num; var = B.var; neg = B.neg; pos = B.pos; binop = B.binop  # cached bound methods
    i = 0

    def parse(rbp):
        nonlocal i
        tok = tokens[i]; i += 1
        k = tok.kind
        if k == NUM:
            left = num(tok.value)
        elif k == IDENT:
            left = var(int(tok.value))
        elif k == PLUS or k == MINUS:
            operand = parse(UNARY_PREC)  # rbp 3 < ^ lbp 4, so prefix grabs a power
            left = neg(operand) if k == MINUS else pos(operand)
        elif k == LPAREN:
            left = parse(0)
            if tokens[i].kind != RPAREN:
                raise ValueError(f"expected ')' at position {tokens[i].pos}")
            i += 1
        else:
            raise ValueError(f"unexpected token at position {tok.pos}")
        while True:
            k = tokens[i].kind
            lb = PREC[k]  # -1 for a non-operator, and rbp >= 0: stops
            if lb <= rbp:
                break
            i += 1
            right = parse(lb - 1 if k == CARET else lb)
            left = binop(BIN_CHAR[k], left, right)
        return left

    root = parse(0)
    if tokens[i].kind != END:
        raise ValueError(f"unexpected token at position {tokens[i].pos}")
    return root


# ---- driver: shunting-yard --------------------------------------------------
# Operator stack entries: (kind, prec, right_assoc, unary, lparen).
# Two-mode scan (operand / operator) like the fused reducer, emit inlined, and
# the precedence a table lookup.
def sy_parse(tokens, B):
    num = B.num; var = B.var; neg = B.neg; pos = B.pos; binop = B.binop  # cached bound methods
    out = []
    ops = []
    i = 0

    def emit(op):  # cold path: ')' and the final drain
        kind, _prec, _ra, unary, lparen = op
        if lparen:
            raise ValueError("mismatched parenthesis")
        if unary:
            x = out.pop()
            out.append(neg(x) if kind == MINUS else pos(x))
        else:
            r = out.pop(); l = out.pop()
            out.append(binop(BIN_CHAR[kind], l, r))

    while True:
        # -- operand mode: number, variable, '(' or a prefix sign
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            if k == NUM:
                out.append(num(tok.value)); break
            if k == LPAREN:
                ops.append((LPAREN, 0, False, False, True)); continue
            if k == PLUS or k == MINUS:
                ops.append((k, UNARY_PREC, True, True, False)); continue
            if k == IDENT:
                out.append(var(int(tok.value))); break
            if k == END:
                raise ValueError("unexpected end of input")
            if k == RPAREN:
                raise ValueError("empty parentheses")
            raise ValueError("unexpected operator")
        # -- operator mode: binary op, ')' or end; ')' stays in this mode
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            prec = PREC[k]
            if prec > 0:
                ra = (k == CARET)
                while ops:
                    top = ops[-1]
                    tp = top[1]
                    if top[4] or not (tp > prec or (tp == prec and not ra)):
                        break
                    ops.pop()
                    if top[3]:
                        x = out.pop()
                        out.append(neg(x) if top[0] == MINUS else pos(x))
                    else:
                        r = out.pop(); l = out.pop()
                        out.append(binop(BIN_CHAR[top[0]], l, r))
                ops.append((k, prec, ra, False, False))
                break
            if k == RPAREN:
                while ops and not ops[-1][4]:
                    emit(ops.pop())
                if not ops:
                    raise ValueError("mismatched parenthesis")
                ops.pop()
                continue
            if k == END:
                while ops:
                    emit(ops.pop())
                if len(out) != 1:
                    raise ValueError("invalid expression")
                return out[-1]
            if k == NUM:
                raise ValueError("unexpected number")
            if k == IDENT:
                raise ValueError("unexpected variable")
            raise ValueError("unexpected '('")


# ---- driver: divide & conquer (multipass family) ----------------------------
# Candidate: (pos, prec, right_assoc, unary).
def _build_candidates(tokens):
    n = len(tokens)
    cbd = []            # candidates bucketed by paren-nesting depth
    paren_match = [0] * n
    depth = 0
    expect_operand = True
    stack = []
    for i in range(n - 1):  # exclude END sentinel
        k = tokens[i].kind
        if k == LPAREN:
            stack.append(i); depth += 1; expect_operand = True
        elif k == RPAREN:
            if not stack:
                raise ValueError("mismatched parenthesis")
            o = stack.pop(); paren_match[o] = i; paren_match[i] = o
            depth -= 1; expect_operand = False
        elif k in (NUM, IDENT):
            expect_operand = False
        elif k in (PLUS, MINUS, STAR, SLASH, CARET):
            if expect_operand:
                if k not in (PLUS, MINUS):
                    raise ValueError("unexpected operator")
                cand = (i, UNARY_PREC, False, True)
            else:
                cand = (i, bin_prec(k), k == CARET, False)
            while depth >= len(cbd):
                cbd.append([])
            cbd[depth].append(cand)
            expect_operand = True
    return cbd, paren_match


def _better(a, b):
    # True if a should be the root: lower prec wins; on a tie, right-assoc
    # prefers the leftmost, left-assoc the rightmost.
    if a[1] != b[1]:
        return a[1] < b[1]
    return (a[0] < b[0]) if a[2] else (a[0] > b[0])


# Linear scans inside _MP give up after this many candidates and consult the
# per-precedence buckets instead (see _MP._buckets) — caps the two former
# Theta(n^2) worst cases (powchain / towerchain in adversarial.py) at
# O(n log n) while leaving short ranges on the unchanged fast path.
SCAN_BUDGET = 16


class _MP:
    def __init__(self, tokens, with_sparse):
        self.t = tokens
        self.cbd, self.pm = _build_candidates(tokens)
        # candidate token positions per depth, for a key-free bisect
        self.cpos = [[c[0] for c in vd] for vd in self.cbd]
        self.st = self._build_sparse() if with_sparse else None
        self.bks = None  # per-depth precedence buckets, built on first need
        # nd[d][i]: first index after i whose candidate has a different
        # precedence class (unary prec 3 is its own class). One O(n) pass
        # makes every "is [b, e) flat?" question a single O(1) lookup:
        # flat iff v[b] is binary and nd[d][b] >= e.
        self.nd = []
        for vd in self.cbd:
            k = len(vd)
            nd = [0] * k
            for i in range(k - 1, -1, -1):
                if i + 1 < k and vd[i + 1][1] == vd[i][1]:
                    nd[i] = nd[i + 1]
                else:
                    nd[i] = i + 1
            self.nd.append(nd)

    # Per depth, the candidate *indices* of each precedence class, sorted —
    # (prec-1, prec-2, caret, unary). Lets a long range answer "rightmost
    # prec-1/-2 in [b, e)" and "is [b, e) single-class?" by bisect instead of
    # an O(k) rescan. Built lazily: random expressions rarely need it.
    def _buckets(self):
        if self.bks is None:
            self.bks = []
            for vd in self.cbd:
                b1, b2, bc, bu = [], [], [], []
                for i, (_, prec, _, unary) in enumerate(vd):
                    (bu if unary else
                     b1 if prec == 1 else
                     b2 if prec == 2 else bc).append(i)
                self.bks.append((b1, b2, bc, bu))
        return self.bks

    def _level_fold(self, B, v, b, e, lo, hi, depth):
        # Bucket fallback, folding a whole precedence level at once: the
        # lowest class present in [b, e) is prec-1, else prec-2 (both
        # left-assoc, so an iterative left fold over *all* its operators
        # builds the same tree as repeated rightmost splits — one bucket
        # slice per level instead of per split). Otherwise the range is
        # ^/unary only and its first candidate is the root — a leading unary
        # (lowest precedence present) or the leftmost right-assoc ^. A unary
        # not at the range start cannot be first: the token before it is a
        # same-depth operator, itself the earlier candidate.
        b1, b2, _, _ = self._buckets()[depth]
        for bk in (b1, b2):
            i0 = bisect_left(bk, b)
            i1 = bisect_left(bk, e, lo=i0)
            if i0 < i1:
                acc = self._range(B, lo, v[bk[i0]][0], depth)
                for j in range(i0, i1):
                    pos = v[bk[j]][0]
                    nhi = v[bk[j + 1]][0] if j + 1 < i1 else hi
                    rhs = self._range(B, pos + 1, nhi, depth)
                    acc = B.binop(BIN_CHAR[self.t[pos].kind], acc, rhs)
                return acc
        pos = v[b][0]
        if v[b][3]:  # leading unary
            operand = self._range(B, pos + 1, hi, depth)
            return B.neg(operand) if self.t[pos].kind == MINUS else B.pos(operand)
        l = self._range(B, lo, pos, depth)
        r = self._range(B, pos + 1, hi, depth)
        return B.binop(BIN_CHAR[self.t[pos].kind], l, r)

    # sparse table per depth: st[d][k][i] = argmin (_better) over [i, i+2^k)
    def _build_sparse(self):
        tables = []
        for v in self.cbd:
            n = len(v)
            if n == 0:
                tables.append([]); continue
            logn = n.bit_length()
            t = [[0] * n for _ in range(logn)]
            t[0] = list(range(n))
            for k in range(1, logn):
                half = 1 << (k - 1)
                row, prev = t[k], t[k - 1]
                for i in range(n - (1 << k) + 1):
                    a, b = prev[i], prev[i + half]
                    row[i] = a if _better(v[a], v[b]) else b
            tables.append(t)
        return tables

    def _st_query(self, depth, lo, hi):
        if lo >= hi:
            return -1
        v = self.cbd[depth]; t = self.st[depth]
        k = (hi - lo).bit_length() - 1
        a, b = t[k][lo], t[k][hi - (1 << k)]
        return a if _better(v[a], v[b]) else b

    def _cand_range(self, lo, hi, depth):
        if not 0 <= depth < len(self.cbd):
            return [], 0, 0
        v, pos = self.cbd[depth], self.cpos[depth]
        b = bisect_left(pos, lo)
        e = bisect_left(pos, hi, lo=b)
        return v, b, e

    def _split(self, v, b, e, lo, depth):
        if self.st is not None:
            si = self._st_query(depth, b, e)
            if si < 0:
                return -1
            c = v[si]
            if c[3] and c[0] != lo:  # non-leading unary can't be root
                for i in range(b, e):
                    if not v[i][3] or v[i][0] == lo:
                        return i
                return -1
            return si
        # linear right-to-left scan: free left-assoc tie-break + early exit.
        # Bounded: past SCAN_BUDGET candidates without a prec-1 hit, signal
        # the caller to fold the whole level from the buckets instead (-2) —
        # one bucket slice per level, never an O(k) rescan per split.
        best = -1
        stop = e - SCAN_BUDGET if e - b > SCAN_BUDGET else b
        i = e
        while i > stop:
            i -= 1
            pos, prec, ra, unary = v[i]
            if unary and pos != lo:
                continue
            if best == -1 or prec < v[best][1]:
                best = i
                if prec == 1 and not ra:
                    return best
            elif prec == v[best][1] and v[best][2]:
                best = i
        if stop == b:
            return best  # scanned everything: exact answer
        return -2

    def parse(self, B):
        return self._range(B, 0, len(self.t) - 1, 0)

    def _range(self, B, lo, hi, depth):
        if lo >= hi:
            raise ValueError("empty sub-expression")
        v, b, e = self._cand_range(lo, hi, depth)

        # flat chain: all candidates share one precedence — fold iteratively.
        # O(1) check via the precomputed next-class-change index.
        if b < e:
            chain_prec, chain_ra = v[b][1], v[b][2]
            if not v[b][3] and self.nd[depth][b] >= e:
                if not chain_ra:  # left fold
                    acc = self._range(B, lo, v[b][0], depth)
                    for i in range(b, e):
                        pos = v[i][0]
                        nhi = v[i + 1][0] if i + 1 < e else hi
                        rhs = self._range(B, pos + 1, nhi, depth)
                        acc = B.binop(BIN_CHAR[self.t[pos].kind], acc, rhs)
                    return acc
                # right fold (^)
                parts = []
                prev = lo
                for i in range(b, e):
                    parts.append(self._range(B, prev, v[i][0], depth))
                    prev = v[i][0] + 1
                parts.append(self._range(B, prev, hi, depth))
                acc = parts[-1]
                for idx in range(len(parts) - 2, -1, -1):
                    pos = v[b + idx][0]
                    acc = B.binop(BIN_CHAR[self.t[pos].kind], parts[idx], acc)
                return acc

        # general split
        s = self._split(v, b, e, lo, depth)
        if s == -2:  # budget exhausted: fold the whole level from the buckets
            return self._level_fold(B, v, b, e, lo, hi, depth)
        if s != -1:
            pos = v[s][0]
            if v[s][3]:  # unary
                operand = self._range(B, pos + 1, hi, depth)
                return B.neg(operand) if self.t[pos].kind == MINUS else B.pos(operand)
            l = self._range(B, lo, pos, depth)
            r = self._range(B, pos + 1, hi, depth)
            return B.binop(BIN_CHAR[self.t[pos].kind], l, r)

        # paren group or leaf
        if self.t[lo].kind == LPAREN and self.pm[lo] == hi - 1:
            return self._range(B, lo + 1, hi - 1, depth + 1)
        if hi - lo == 1:
            tok = self.t[lo]
            if tok.kind == NUM:
                return B.num(tok.value)
            if tok.kind == IDENT:
                return B.var(int(tok.value))
        raise ValueError(f"syntax error at position {self.t[lo].pos}")


# ---- driver: REVERSE multipass (bottom-up, innermost/highest first) ---------
# The dual of _MP: instead of finding the lowest-precedence operator (the root)
# and splitting top-down, this reduces the *tightest-binding* things first —
# deepest parens, then ^, then */, then +- — agglomerating outward until one
# node is left. This is "multipass" in its original sense: one reduction pass
# per precedence level. Same tree, opposite construction order.
def _paren_match(tokens):
    n = len(tokens)
    pm = [0] * n
    stack = []
    for i in range(n - 1):
        k = tokens[i].kind
        if k == LPAREN:
            stack.append(i)
        elif k == RPAREN and stack:
            o = stack.pop(); pm[o] = i; pm[i] = o
    return pm


# Reduce one ^/unary segment — ('un'* 'opd' ('^' 'un'* 'opd')*) — to a single
# operand by folding RIGHT-TO-LEFT: right-assoc ^ and the ^-binds-tighter-than-
# unary corner (-a^a = -(a^a), a^-b = a^(-b)) fall out naturally, no recursion.
def _reduce_seg(seg, B):
    if not seg or seg[-1][0] != "opd":
        raise ValueError("malformed segment")
    acc = seg[-1][1]
    i = len(seg) - 2
    while i >= 0:
        kind, val = seg[i]
        if kind == "un":
            acc = B.neg(acc) if val == MINUS else B.pos(acc)
        elif kind == "op" and val == CARET and i > 0 and seg[i - 1][0] == "opd":
            i -= 1
            acc = B.binop("^", seg[i][1], acc)
        else:
            raise ValueError("malformed segment")
        i -= 1
    return acc


# Left-to-right left-associative contraction of one binary level.
def _reduce_bin_level(flat, B, ops):
    out = [flat[0]]
    i = 1
    while i < len(flat):
        op, rhs = flat[i], flat[i + 1]; i += 2
        if op[1] in ops:
            left = out.pop()
            out.append(("opd", B.binop(BIN_CHAR[op[1]], left[1], rhs[1])))
        else:
            out.append(op); out.append(rhs)
    return out


def reverse_mp_parse(tokens, B):
    pm = _paren_match(tokens)

    def close_seg(seg):
        # fast path: most segments are a lone operand
        if len(seg) == 1 and seg[0][0] == "opd":
            return seg[0]
        return ("opd", _reduce_seg(seg, B))

    def reduce_range(lo, hi):
        if lo >= hi:
            raise ValueError("empty sub-expression")
        # 1. materialise items, recursing into parens (innermost first);
        #    a */+- barrier closes the current ^/unary segment on the fly
        flat = []
        seg = []
        i = lo
        expect = True
        while i < hi:
            tok = tokens[i]; k = tok.kind
            if k == LPAREN:
                j = pm[i]
                seg.append(("opd", reduce_range(i + 1, j))); i = j + 1; expect = False
            elif k == NUM:
                seg.append(("opd", B.num(tok.value))); i += 1; expect = False
            elif k == IDENT:
                seg.append(("opd", B.var(int(tok.value)))); i += 1; expect = False
            elif k in (PLUS, MINUS, STAR, SLASH, CARET):
                if expect:
                    if k not in (PLUS, MINUS):
                        raise ValueError("unexpected operator")
                    seg.append(("un", k)); i += 1
                elif k == CARET:
                    seg.append(("op", k)); i += 1; expect = True
                else:  # barrier: close the segment
                    flat.append(close_seg(seg)); flat.append(("op", k))
                    seg = []; i += 1; expect = True
            else:
                raise ValueError("syntax error")
        if expect:
            raise ValueError("unexpected end of sub-expression")
        flat.append(close_seg(seg))

        # 2. contract */ then +- (skipped when the range was one segment)
        if len(flat) > 1:
            flat = _reduce_bin_level(flat, B, {STAR, SLASH})
            flat = _reduce_bin_level(flat, B, {PLUS, MINUS})
        if len(flat) != 1 or flat[0][0] != "opd":
            raise ValueError("reduction failed")
        return flat[0][1]

    return reduce_range(0, len(tokens) - 1)


# ---- multipass-reverse, fused ("fold") ----------------------------------------
# Same bottom-up order as reverse_mp_parse — deepest parens, then ^/unary,
# then * /, then + - — but the two binary levels are contracted in the SAME
# left-to-right sweep that materialises the items: after a ^/unary segment
# folds on a barrier, only two left-associative levels remain, and those need
# two accumulators (term, sum) with a pending operator each, not a list. A
# '(' pushes the accumulators on a frame stack, so there is no recursion, no
# paren-matching prepass and no per-level re-scan. Mirrors
# cpp/src/multipass_reverse_fold.cpp, including the two-mode (operand /
# operator) scan and the register fast path for a signed leaf.
def reverse_fold_parse(tokens, B):
    seg = []            # pending parts of the current ^/unary segment:
                        #   (0, kind)  prefix sign   |   (1, operand)  base of a ^
    frames = []         # (term, sum, seg_base, pend_mul, pend_add) per open '('
    seg_base = 0
    term = sum_ = cur = None
    pend_mul = pend_add = None   # None = nothing pending, else a BIN_CHAR op
    i = 0

    # Bound methods cached once; the segment fold is written out at each barrier
    # (right-to-left: right-assoc ^; ^ binds tighter than a sign), so a lone
    # operand costs one length test and no Python call.
    num = B.num; var = B.var; neg = B.neg; pos = B.pos; binop = B.binop

    while True:
        # -- operand mode: number, variable, '(' or a prefix sign
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            if k == NUM:
                cur = num(tok.value); break
            if k == LPAREN:
                frames.append((term, sum_, seg_base, pend_mul, pend_add))
                seg_base = len(seg); pend_mul = pend_add = None
                continue
            if k == MINUS or k == PLUS:
                nxt = tokens[i]
                if nxt.kind == NUM and tokens[i + 1].kind != CARET:
                    cur = num(nxt.value)
                    cur = neg(cur) if k == MINUS else pos(cur)
                    i += 1; break
                if nxt.kind == IDENT and tokens[i + 1].kind != CARET:
                    cur = var(int(nxt.value))
                    cur = neg(cur) if k == MINUS else pos(cur)
                    i += 1; break
                seg.append((0, k)); continue
            if k == IDENT:
                cur = var(int(tok.value)); break
            raise ValueError(f"expected operand at position {tok.pos}")
        # -- operator mode: binary op, ')' or end; ')' stays in this mode
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            if k == PLUS or k == MINUS:
                v = cur
                if len(seg) != seg_base:
                    for tag, x in reversed(seg[seg_base:] if seg_base else seg):
                        if tag: v = binop("^", x, v)
                        elif x == MINUS: v = neg(v)
                        else: v = pos(v)
                    del seg[seg_base:]
                term = v if pend_mul is None else binop(pend_mul, term, v)
                sum_ = term if pend_add is None else binop(pend_add, sum_, term)
                pend_add = BIN_CHAR[k]; pend_mul = None
                break
            if k == RPAREN:
                if not frames:
                    raise ValueError(f"mismatched parenthesis at position {tok.pos}")
                v = cur
                if len(seg) != seg_base:
                    for tag, x in reversed(seg[seg_base:] if seg_base else seg):
                        if tag: v = binop("^", x, v)
                        elif x == MINUS: v = neg(v)
                        else: v = pos(v)
                    del seg[seg_base:]
                if pend_mul is not None: v = binop(pend_mul, term, v)
                cur = v if pend_add is None else binop(pend_add, sum_, v)
                term, sum_, seg_base, pend_mul, pend_add = frames.pop()
                continue
            if k == STAR or k == SLASH:
                v = cur
                if len(seg) != seg_base:
                    for tag, x in reversed(seg[seg_base:] if seg_base else seg):
                        if tag: v = binop("^", x, v)
                        elif x == MINUS: v = neg(v)
                        else: v = pos(v)
                    del seg[seg_base:]
                term = v if pend_mul is None else binop(pend_mul, term, v)
                pend_mul = BIN_CHAR[k]
                break
            if k == CARET:
                # Fast path, the twin of the sign one: "x ^ leaf" where the leaf
                # is not itself a base ("2^3 * ...") folds straight into the
                # register; a pending sign or base below it still sees one value.
                nxt = tokens[i]; nk = nxt.kind
                if (nk == NUM or nk == IDENT) and tokens[i + 1].kind != CARET:
                    cur = binop("^", cur, num(nxt.value) if nk == NUM else var(int(nxt.value)))
                    i += 1; continue
                seg.append((1, cur)); break
            if k == END:
                if frames:
                    raise ValueError("missing ')'")
                v = cur
                if len(seg) != seg_base:
                    for tag, x in reversed(seg[seg_base:] if seg_base else seg):
                        if tag: v = binop("^", x, v)
                        elif x == MINUS: v = neg(v)
                        else: v = pos(v)
                    del seg[seg_base:]
                if pend_mul is not None: v = binop(pend_mul, term, v)
                return v if pend_add is None else binop(pend_add, sum_, v)
            raise ValueError(f"expected operator at position {tok.pos}")


# ---- bytecode VM (compile shunting-yard -> opcode list, then run) -----------
def compile_bytecode(tokens):
    """Shunting-yard -> reusable opcode list: ('push',v) | ('load',i) | ('neg',) | ('bin',op)."""
    code = []
    ops = []

    def emit(op):
        kind, _p, _ra, unary, lparen = op
        if lparen:
            raise ValueError("mismatched parenthesis")
        if unary:
            if kind == MINUS:
                code.append(("neg",))
            # unary plus: identity, no opcode (matches C++ bytecode)
        else:
            code.append(("bin", BIN_CHAR[kind]))

    # Two-mode scan with inlined binary emit, as in sy_parse.
    i = 0
    while True:
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            if k == NUM:
                code.append(("push", tok.value)); break
            if k == LPAREN:
                ops.append((LPAREN, 0, False, False, True)); continue
            if k == PLUS or k == MINUS:
                ops.append((k, UNARY_PREC, True, True, False)); continue
            if k == IDENT:
                code.append(("load", int(tok.value))); break
            if k == END:
                raise ValueError("unexpected end of input")
            if k == RPAREN:
                raise ValueError("empty parentheses")
            raise ValueError("unexpected operator")
        while True:
            tok = tokens[i]; i += 1; k = tok.kind
            prec = PREC[k]
            if prec > 0:
                ra = (k == CARET)
                while ops:
                    top = ops[-1]
                    tp = top[1]
                    if top[4] or not (tp > prec or (tp == prec and not ra)):
                        break
                    ops.pop()
                    if top[3]:
                        if top[0] == MINUS:
                            code.append(("neg",))
                    else:
                        code.append(("bin", BIN_CHAR[top[0]]))
                ops.append((k, prec, ra, False, False))
                break
            if k == RPAREN:
                while ops and not ops[-1][4]:
                    emit(ops.pop())
                if not ops:
                    raise ValueError("mismatched parenthesis")
                ops.pop()
                continue
            if k == END:
                while ops:
                    emit(ops.pop())
                if not code:
                    raise ValueError("invalid expression")
                return code
            if k == NUM:
                raise ValueError("unexpected number")
            if k == IDENT:
                raise ValueError("unexpected variable")
            raise ValueError("unexpected '('")


def run_bytecode(code, vars):
    """Execute a compiled opcode list against a variable environment."""
    st = []
    for ins in code:
        t = ins[0]
        if t == "push":
            st.append(ins[1])
        elif t == "load":
            st.append(vars[ins[1]] if vars is not None else 0.0)
        elif t == "neg":
            st[-1] = -st[-1]
        else:  # bin
            r = st.pop()
            st[-1] = apply_bin(ins[1], st[-1], r)
    return st[-1]


def _bytecode_eval(tokens, vars):
    return run_bytecode(compile_bytecode(tokens), vars)


# ---- direct-scannerless: the lexer fused into the grammar ------------------
def scannerless_eval(src, vars):
    """Direct recursive descent over *characters*: no token list is built.

    Same lexical rules as tokenize() (whitespace set, number and identifier
    syntax, error positions); whitespace is consumed exactly once, right after
    each token, by take(), so the grammar never has to think about it. Every
    other strategy pays for the token list first -- this one is the control
    for what that costs: here in Python, about a third of direct-rd's time
    (see FINDINGS.md's lexer-cost table); the interpreter's per-call overhead
    is the rest of what's being measured.
    """
    n = len(src)
    i = 0

    def skip():
        nonlocal i
        while i < n and src[i] in " \t\n\r":
            i += 1

    def take(c):
        nonlocal i
        if i < n and src[i] == c:
            i += 1
            skip()
            return True
        return False

    def expr():
        left = term()
        while True:
            if take("+"):   left = apply_bin("+", left, term())
            elif take("-"): left = apply_bin("-", left, term())
            else:           return left

    def term():
        left = unary()
        while True:
            if take("*"):   left = apply_bin("*", left, unary())
            elif take("/"): left = apply_bin("/", left, unary())
            else:           return left

    def unary():
        if take("-"): return -unary()
        if take("+"): return unary()
        return power()

    def power():
        base = primary()
        if take("^"):
            return apply_bin("^", base, unary())
        return base

    def primary():
        nonlocal i
        if take("("):
            e = expr()
            if not take(")"):
                raise ValueError(f"expected ')' at position {i}")
            return e
        if i < n:
            c = src[i]
            if c.isdigit() or c == ".":
                m = _NUMBER_RE.match(src, i)
                if not m:
                    # c.isdigit() is Unicode-aware (e.g. Arabic-Indic '١' or
                    # superscript '²'), so it can accept a character
                    # _NUMBER_RE (ASCII-only) rejects.
                    raise ValueError(f"invalid number at position {i}")
                v = float(m.group())
                i = m.end()
                skip()
                return v
            if c.isalpha() or c == "_":
                m = _IDENT_RE.match(src, i)
                if not m:
                    # c.isalpha() is Unicode-aware (e.g. Greek 'π'), so it
                    # can accept a character _IDENT_RE (ASCII-only) rejects.
                    raise ValueError(f"unexpected character {c!r} at position {i}")
                if len(m.group()) != 1 or c == "_":
                    raise ValueError(f"unknown identifier at position {i}")
                idx = ord(c.lower()) - ord("a")
                i = m.end()
                skip()
                return vars[idx] if vars is not None else 0.0
        raise ValueError(f"expected number or '(' at position {i}")

    skip()
    v = expr()
    if i != n:
        raise ValueError(f"unexpected token at position {i}")
    return v


# ---- registry ---------------------------------------------------------------
class Evaluator:
    def __init__(self, name, fn):
        self.name = name
        self._fn = fn

    def eval(self, src, vars=None):
        return self._fn(tokenize(src), vars)


class RawEvaluator(Evaluator):
    """A strategy that reads the source itself (no shared tokenize() call)."""

    def eval(self, src, vars=None):
        return self._fn(src, vars)


def _ast_rd(t, v):          B = TupleBuilder(v); return B.result(rd_parse(t, B))
def _ast_sy(t, v):          B = TupleBuilder(v); return B.result(sy_parse(t, B))
def _ast_pratt(t, v):       B = TupleBuilder(v); return B.result(pratt_parse(t, B))
def _ast_arena(t, v):       B = ArenaBuilder(v); return B.result(rd_parse(t, B))
def _multipass(t, v):       B = TupleBuilder(v); return B.result(_MP(t, False).parse(B))
def _multipass_arena(t, v): B = ArenaBuilder(v); return B.result(_MP(t, False).parse(B))
def _multipass_bfs(t, v):   B = ArenaBuilder(v); return B.result(_MP(t, True).parse(B))
def _multipass_reverse(t, v): B = ArenaBuilder(v); return B.result(reverse_mp_parse(t, B))
def _reverse_fold(t, v):       B = TupleBuilder(v); return B.result(reverse_fold_parse(t, B))
def _direct_reverse(t, v):     B = DirectBuilder(v); return B.result(reverse_fold_parse(t, B))
def _direct_mp(t, v):       B = DirectBuilder(v); return B.result(_MP(t, False).parse(B))
def _direct_rd(t, v):       B = DirectBuilder(v); return B.result(rd_parse(t, B))
def _direct_sy(t, v):       B = DirectBuilder(v); return B.result(sy_parse(t, B))
def _bytecode(t, v):        return _bytecode_eval(t, v)


def all_evaluators():
    """Same display order as cpp/src/evaluators.cpp."""
    return [
        Evaluator("ast-recursive-descent", _ast_rd),
        Evaluator("ast-shunting-yard", _ast_sy),
        Evaluator("ast-pratt", _ast_pratt),
        Evaluator("ast-arena", _ast_arena),
        Evaluator("multipass", _multipass),
        Evaluator("multipass-arena", _multipass_arena),
        Evaluator("direct-mp", _direct_mp),
        Evaluator("multipass-bfs", _multipass_bfs),
        Evaluator("multipass-reverse", _multipass_reverse),
        Evaluator("multipass-reverse-fold", _reverse_fold),
        Evaluator("direct-recursive-descent", _direct_rd),
        Evaluator("direct-shunting-yard", _direct_sy),
        Evaluator("direct-reverse", _direct_reverse),
        RawEvaluator("direct-scannerless", scannerless_eval),
        Evaluator("bytecode-vm", _bytecode),
    ]
