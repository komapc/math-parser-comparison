# `multipass-reverse` — bottom-up, one pass per precedence level

A **bottom-up** expression parser that reduces the *tightest-binding*
constructs first — deepest parentheses, then `^`, then `*` `/`, then `+` `-` —
until a single node remains: "multipass" in the original sense, **one
reduction pass per precedence level**, like a human simplifying on paper.

The two results, in one line each ([data](../FINDINGS.md)):
**vs the classics it depends on the language** — the fused form
(`multipass-reverse-fold`, [below](#the-fused-variant)) is the fastest tree
builder of nine in C++; in Python it leads by 5–6 % at n=10 and
100 and ties `ast-pratt` at n=1000 and 10000; in Rust it trails `ast-arena`
by 3–5 % on the random corpus, and in Haskell it trails `ast-rd` by 3–8 %;
**vs its top-down family the fused
form is ahead on every tested input** (the buffered form is not: it loses
five of 24 cells), and the bottom-up forms are the only members whose worst
case is their average case.

Implementations: [C++](../cpp/src/multipass_reverse.cpp) ·
[Rust](../rust/src/reverse.rs) ·
[Python](../python/mathparser/evaluators.py) ·
[Haskell](../haskell/src/MathParser/Strategies.hs) (`reverseMpParse`).

## Top-down vs bottom-up

Classic `multipass` (and `multipass-arena`, `multipass-bfs`, `direct-mp`) is
**top-down** divide-and-conquer: scan for the *lowest-precedence* operator —
the root, evaluated *last* — split there, recurse. `multipass-reverse` is its
exact dual:

| | top-down (`multipass*`) | bottom-up (`multipass-reverse`) |
|---|---|---|
| first decision | the **root** (loosest-binding op) | the **innermost leaves** (tightest-binding) |
| mechanism | find split → recurse on halves | one reduction sweep per precedence level |
| per-level cost | scan candidates *per split* | **one pass, no scanning** |
| recursion | per split (depth ~ tree height) | per parenthesis group only |
| result | the same tree | the same tree, built in reverse order |

Both produce **numerically identical results** (construction order — and
hence arena node indices — differs, and no test in this repo compares node
counts or tree shape directly). Equivalence is enforced by the differential
fuzz suites ([C++](../cpp/tests/fuzz_differential.cpp) ·
[Rust](../rust/tests/fuzz.rs) ·
[Python](../python/test_fuzz.py)): every strategy must agree with every other
on thousands of random and mutated inputs.

## The pipeline

```mermaid
flowchart LR
    A["tokens"] --> B["match parens<br/>(one O(n) scan)"]
    B --> C["materialise items,<br/>recursing into parens<br/>(innermost first)"]
    C --> D["pass 1<br/>fold ^ and unary ±<br/>right-to-left, per segment"]
    D --> E["pass 2<br/>contract * /<br/>left-to-right"]
    E --> F["pass 3<br/>contract + −<br/>left-to-right"]
    F --> G["root node"]
```

The working state is a flat list of **items**: `Opd` (number, variable, or
reduced subtree), `Un` (pending prefix sign), `Op` (pending binary operator).
A `*` `/` `+` `-` is a **barrier**: the moment one arrives, everything since
the previous barrier — a *segment* of operands, prefix signs and `^` — folds
to a single `Opd`. After the scan the list is `Opd (Op Opd)*` with only
`* / + -` left; two in-place passes (`* /`, then `+ -`) contract it to one node.

## Worked example

`-2 ^ 2 + 3 * (4 - 1)` — which is **5**, because `^` binds tighter than unary
minus: `-(2²) + 3·3 = -4 + 9`.

```text
tokens:   -  2  ^  2  +  3  *  (  4  -  1  )

materialise (recursing into the parens):
  items:  [un-  2  ^  2]                       ← segment so far
  '+' is a barrier → fold segment right-to-left:
          acc = 2;  see '^' → acc = 2^2;  see un- → acc = -(2^2)   = N
  items:  [N  +]                                ← new segment opens
  items:  [N  +  3]
  '*' is a barrier → fold segment [3] → 3       (lone operand: free)
  items:  [N  +  3  *]
  '(' → recurse on "4 - 1" → S = (4-1)          (same machinery, one level down)
  items:  [N  +  3  *  S]
  end → fold segment [S] → S

pass * / :  [N  +  M]        where M = 3*S
pass + - :  [R]              where R = N+M      ← the root

evaluate:  N = -4,  S = 3,  M = 9,  R = 5
```

```mermaid
graph TD
    R["+ (root — decided LAST)"]
    N["unary −"]
    P["^"]
    a["2"]
    b["2"]
    M["*"]
    c["3"]
    S["− (in parens — decided FIRST)"]
    d["4"]
    e["1"]
    R --> N
    N --> P
    P --> a
    P --> b
    R --> M
    M --> c
    M --> S
    S --> d
    S --> e
```

Top-down multipass walks this picture from the root down; `multipass-reverse`
walks it from the parens up.

## Why fold segments right-to-left?

A segment is `un* opd (^ un* opd)*`, and the grammar has two corners:
`^` is **right-associative** (`2^3^2 = 512`) and binds **tighter than unary
minus** (`-2^2 = -4`, `2^-3 = 0.125`). Folding right-to-left makes both fall
out with no recursion or look-ahead — walking leftward you always hold the
fully-folded exponent in an accumulator:

```text
2 ^ -3 ^ 2   (reversed walk)        -2 ^ 2   (reversed walk)
acc = 2                             acc = 2
'^'  → acc = 3 ^ acc   = 3^2        '^'  → acc = 2 ^ acc = 2^2
un−  → acc = -(acc)    = -(3^2)     un−  → acc = -(acc)  = -(2^2)  ✓
'^'  → acc = 2 ^ acc   = 2^(-(3^2)) ✓
```

## Complexity — and the input family where bottom-up wins

Every token enters the item list once, every item is touched once per level
pass, and paren recursion partitions the input: **Θ(n) regardless of operator
structure**. The top-down family is usually fine too — but only thanks to two
fast paths (a flat-chain fold, and a prec-1 early exit in the split scan), and
each has an input that defeats it:

| input shape | `multipass` / `-arena` / `direct-mp` | `multipass-bfs` | `multipass-reverse` |
|---|---|---|---|
| random corpus (balanced) | ~Θ(n log n) | Θ(n log n) | **Θ(n)** |
| single-precedence chain `1+2-3+…` | Θ(n) (flat-chain fold) | Θ(n) | **Θ(n)** |
| mixed-precedence chain `b^e * b^e / …` (powchain) | **Θ(n²)** † | Θ(n log n) | **Θ(n)** |
| `^`-tower then `*`-run (towerchain) | **Θ(n²)** † | **Θ(n²)** † | **Θ(n)** |
| deep parens (nestchain — *bottom-up's* worst case) | Θ(n) | Θ(n) | **Θ(n)**, flat |

† Since patched in all four languages: scans bounded at 16 candidates with a
per-depth precedence-bucket fallback caps the family at **O(n log n)** —
[before/after numbers](../FINDINGS.md#result-2--vs-its-family-the-fused-form-is-ahead-on-every-tested-input).
Bottom-up needs no budget and no fallback, because it never asks a question
whose answer lies elsewhere in the range.

Measured pre-fix on the neutral CI runner — the climbing line is quadratic
(ns/leaf ~4× per 4× length), the flat ones are not:

```mermaid
xychart-beta
    title "C++ powchain: ns/leaf vs chain length (lower is better)"
    x-axis ["m=512", "m=2048", "m=8192"]
    y-axis "ns/leaf" 0 --> 5000
    line "multipass-arena (top-down)" [354.5, 1246.5, 4863.6]
    line "multipass-bfs (RMQ)" [72.5, 79.4, 84.2]
    line "multipass-reverse (bottom-up)" [38.7, 41.4, 42.5]
```

That was ~75–115× over top-down in C++ at m=8192 (~17× Python at m=1024, ~8×
Haskell at m=4096 — sizes differ, so ratios aren't cross-language comparable).
Post-fix the shipped binaries reproduce a ~1.7–3.9× gap on powchain (2.1–5.0× against
the fused form), still in bottom-up's favour, with no machinery on its side.

## Where it lands on the random corpora

Neutral runner, ns/leaf at n=1000 ([full tables](../FINDINGS.md#cross-language-results)):

| | C++ | Rust | Python | Haskell |
|---|--:|--:|--:|--:|
| fastest classic tree builder | `ast-arena` 54 | **`ast-arena` 59** | **`ast-pratt` 2 246** | **`ast-rd` 604** |
| **`multipass-reverse-fold`** | **51** | 61 | 2 252 ¹ | 629 ¹ |
| `multipass-reverse` | 77 | 83 | 3 417 | 881 |
| best *top-down* multipass | `direct-mp` 84 | `direct-mp` 96 | `direct-mp` 3 717 | `multipass` 983 |
| fastest *no-tree* classic | `direct-rd` 41 | **`direct-rd` 42** | `direct-rd` 2 098 | **`direct-rd` 610** |
| **`direct-reverse`** | **36** | 47 | **2 049** | 634 |
| *`direct-scannerless`* (lexer-free control) | *32* | *29* | *1 692* | *548* |

¹ A pointer tree like the classics' (nested tuples in Python, `Expr` in
Haskell); an arena in C++ and Rust ([TUNING.md](../bench/TUNING.md)).

Median of three CI runs on one CPU model (51579469133 / 51579501025 / 51579512725,
AMD EPYC 9V74, all four languages from one commit, 2026-12-24). The buffered
form beats the top-down family on the random corpus in every language. The
fused form is the fastest tree builder in C++ (+3…+6 % over `ast-arena`,
positive in all 12 size×run measurements), 3–5 % behind
`ast-arena` in Rust (4–6 % on the EPYC 7763), level with `ast-pratt` in
Python (−0.3…+0.3 % at this size, 5–6 % ahead of the fastest classic at n=10
and 100) and 3–4 % behind `ast-rd` in Haskell, level with `ast-pratt` there.
Its no-tree twin is the fastest real strategy in C++ (+11…+12 %
over `direct-rd` at this size, +13 % over `direct-sy`), narrowly ahead of
`direct-rd` in Python (+2…+3 % at this size, +11…+15 % at n=10 and 100), and
behind `direct-rd` in Rust (−12…−11 %) and Haskell (−4 %). In C++ and Rust
the fold shares `ast-arena`'s two structural advantages — contiguous arena
output and no per-node heap allocation — and adds a third: no recursion.

## The fused variant

`multipass-reverse-fold` (tree) and `direct-reverse` (no tree) keep the
bottom-up order — deepest parens, then `^`/unary, then `* /`, then `+ -` — but
perform the level passes *on the fly* instead of over a buffered item list.
The observation: once a `^`/unary segment has folded on a barrier, what is
left of the grammar is two left-associative levels,
`sum := term ((+|-) term)*` and `term := seg ((*|/) seg)*`, and a bottom-up
reducer for that needs two accumulators with a pending operator each, not a
list. A `*` or `/` barrier closes the segment into `term`; a `+` or `-`
barrier closes `term` into `sum` as well; a `(` pushes the accumulators on a
frame stack and a `)` pops them. Consequences:

- **no recursion, no paren-match prepass, no per-level re-scan** — every
  token is read exactly once, in order, straight from the streaming lexer
  (no token array; at most one token of lookahead, none in C++);
- the current operand lives in a register; the segment buffer is written only
  when a `^` or a prefix sign is actually pending (a signed leaf such as `-16`
  folds straight into the register: take the leaf, then look at the one token
  after it), so on ordinary input the parse runs entirely in `val` / `term` /
  `sum`;
- the scan alternates an *operand mode* and an *operator mode*, each with its
  own small dispatch — the same context recursive descent gets from its call
  structure, without the calls;
- worst case is still the average case: nothing ever looks for a split, and a
  nesting level costs one 24-byte frame push, where recursive descent spends
  ~5 call frames (`expr → term → unary → power → primary`).

Implementations: [C++](../cpp/src/multipass_reverse_fold.cpp) (one template,
two policies) · [Rust](../rust/src/fold.rs) ·
[Python](../python/mathparser/evaluators.py) (`reverse_fold_parse`) ·
[Haskell](../haskell/src/MathParser/Strategies.hs) (`reverseFoldParse`).

### Where it lands

Neutral 4-vCPU CI runner (structured shapes at m=8192; full tables in
[FINDINGS.md](../FINDINGS.md)), median of three CI runs
(51579469133 / 51579501025 / 51579512725, all on AMD EPYC 9V74;
rustc 1.98.1):

| C++, ns/leaf | `mp-reverse-fold` | `ast-arena` | `direct-reverse` | `direct-rd` | `direct-sy` | *`direct-scannerless`* (control) |
|---|--:|--:|--:|--:|--:|--:|
| random corpus, n=1000 | 51 | 54 | 36 | 41 | 42 | *32* |
| powchain (mixed precedence) | 26 | 26 | 18 | 22 | 22 | *21* |
| towerchain (`^` run then `*` run) | 18 | 23 | 15 | 17 | 18 | *16* |
| sumchain (single precedence) | 26 | 28 | 12 | 14 | 15 | *12* |
| nestchain (deep parens) | 27 | 29 | 18 | 43 | 21 | *20* |

The verdicts below use per-run ratios, as time saved against the rival
(1 − ours/rival). A margin that changed sign against an earlier same-CPU
batch whose code on both sides is unchanged makes the verdict a tie even
if this batch alone looks one-sided — see
[bench/results/](../bench/results/README.md).

**C++.** Tree tier: the fastest tree builder on the random corpus (+3…+6 %
over `ast-arena`, positive in all 12 size×run measurements; +6…+9 % in the
previous batch with the same code), clearly ahead on towerchain (+21…+26 %)
and sumchain (+5…+10 %), narrowly on nestchain (+7…+10 % here, less in the
previous batch), level on powchain (0…+4 %). No-tree tier: ahead of both
lexer-based classics everywhere. On the corpus by 11–13 % over `direct-rd`
and 12–15 % over `direct-sy`; on powchain, towerchain and sumchain by
15–20 % over `direct-rd` and 16–21 % over `direct-sy`; on nestchain by
54–63 % over `direct-rd`, whose recursion pays for the deep nesting that
`direct-reverse` never recurses through, and by 11–18 % over `direct-sy`
(+4 % in the previous batch, so read that one as "ahead" and no more).

**Rust.** The fold trails `ast-arena` on the random corpus (−3…−5 %), is
level on powchain (+1…+2 % here, a tie over the pooled batches), narrowly
ahead on sumchain (+2…+3 %) and clearly ahead on towerchain (+10…+11 %) and
nestchain (+35…+39 %). `direct-reverse` loses the corpus to `direct-rd`
(−10…−13 %) but is ahead of it on every structured shape (+2 % powchain,
+13…+20 % towerchain, +14 % sumchain, +11 % nestchain); against `direct-sy`
it is level on the corpus and wins every structured shape (+19…+26 %). On the
EPYC 7763 the fold trails `ast-arena` by 4–6 % on the corpus and
`direct-reverse` ties powchain (−6…+3 %). Two C++
techniques did not carry over: pre-sized stacks indexed by locals, and
reading tokens without a lookahead slot, which gained on the corpus and lost
8–18 % on the shapes ([TUNING.md](../bench/TUNING.md)).

**Python.** Built from nested tuples, like the classics, the fold is level
with `ast-pratt` at n=1000 (−0.3…+0.3 %) and, over the pooled batches, at
n=10000 (+1…+4 % here), and 5–6 % ahead of the
fastest classic at n=10 and 100; on the structured shapes it ties `ast-pratt`
on nestchain (0…+1 %) and towerchain (−2…0 %) and trails it on powchain
(−13…−9 %) and sumchain (−5…−3 %). An arena
buys nothing in CPython: a list of tuples indexed by int is no closer to the
hardware than nested tuples, only slower. `direct-reverse` is ahead of
`direct-rd` at every size (+11…+15 % at n=10 and 100, +1…+3 % above) and of
`direct-sy` by 6–8 %; on the shapes it loses powchain to `direct-rd`
(−6…−5 %), is narrowly ahead on towerchain (+4…+6 %) and sumchain (+1…+2 %) and
clearly ahead on nestchain (+11 % over `direct-sy`, +24…+25 % over
`direct-rd`, whose call per grammar level per leaf is what deep nesting
multiplies).

**Haskell.** The fold builds `Expr`, like the pointer classics, since
2026-12-24, and trails `ast-rd` by 3–5 % up to n=1000 and 7–8 % at n=10000
(~1.15× and ~1.3× as an arena); it ties towerchain and trails the fastest
classic by 2–17 % on the other shapes. `direct-reverse` trails `direct-rd` by
3–13 % on the corpus, in every run, and by 10–16 % on nestchain; the other
three shapes are ties over the pooled batches (2–8 % behind in this one).

The *pedagogical* `multipass-reverse` (buffered item list, three explicit
passes) stays in the suite because it is the version the walk-through above
describes; the fused form is the same algorithm with the passes interleaved.

## Scope and limits

The whole design targets one fixed, simple grammar: numbers, `+ - * / ^`,
unary ±, parens — four precedence levels. "One sweep per precedence level" is
tuned to exactly that and does not carry over for free to what real-world
parsers deal with: function calls of arbitrary arity, mixed associativity,
statements, or a language with a dozen-plus precedence levels (where the number
of sweeps grows with the level count). For those, recursive descent and Pratt
parsing stay the general-purpose default — they extend to a new construct by
adding a rule, where a per-level reduction does not. Everything measured here is
about the narrow expression-evaluation job; whether the bottom-up idea
generalizes beyond it is an open question, not a claim this repo makes.

## Implementation notes

Three things make the hot path fast (a rewrite measuring ~1.9× in C++, ~1.6×
in Python by interleaved A/B):

1. **One shared item stack** — each `reduceRange` works above its own base in
   one reusable vector and truncates on exit; recursion only per paren group.
2. **Fold-on-barrier** — segments fold right-to-left the moment a barrier
   closes them; a lone-operand segment (the common case) is a no-op.
3. **In-place level contraction** — the `* /` and `+ -` passes rewrite the
   list with a read/write index, allocating nothing.

The Haskell port gets the right-to-left walk for free: segments accumulate in
reverse order and `reduceSegRev` folds the reversed list directly.

## Reproduce

```sh
./build/adversarial_bench            # C++     (cmake --build build first)
cargo run --release --bin adversarial # Rust   (from rust/)
python3 python/adversarial.py        # Python
cd haskell && cabal run adversarial  # Haskell
```

Each prints all four shapes for all fifteen strategies. The shipped top-down
variants include the bounded-scan fix, so these reproduce the **post-fix**
gaps; the pre-fix numbers above are preserved from the last CI run before the
fix. Current numbers: [CI bench workflow](../.github/workflows/bench.yml).
