<div align="center">

# 🧮 Math-Expression Parser & Evaluator

**Fifteen strategies for turning `-2 ^ 2 + 3 * (4 - 1)` into `5` — nine tree builders, five direct evaluators and one lexer-free control — in C++, Rust, Haskell, and Python.**

</div>

This repo tests one algorithm — **`multipass-reverse`**, a bottom-up
expression parser — against the classic parsers and against its own top-down
family. Full tables and analysis: **[FINDINGS.md](FINDINGS.md)**.
Just the verdict, one page: **[docs/one-pager.md](docs/one-pager.md)**.

**In short:**
- **It is correct.** All 15 strategies share one lexer, one grammar and one
  spec suite, and must agree on 6 000 fuzzed inputs per run, in every
  language and across languages.
- **Against its own top-down family, the fused form is ahead on every tested
  input**, narrowly on one (Rust sumchain). The buffered form leads on the
  random corpus but loses five of the 24 cells, all structured shapes
  (see Result 2). The worst case of both is their average case. The top-down
  variants needed scan budgets, buckets and SIMD just to stay O(n log n), and
  they still trail the fused form by 2.1–5.6× on their own C++ worst-case
  shapes.
- **Against the classic parsers it depends on the language.** In C++ it is
  ahead: on the random corpus by 3–6 % as a tree builder and by 11–13 %
  without a tree, and it loses no structured shape. In Python the tree form is level with
  `ast-pratt` from n=1000 up and the no-tree form 1–3 % ahead there. **In
  Rust it loses the random corpus**, by 3–5 % to `ast-arena` and by 10–13 %
  without a tree, and is level or ahead on the structured shapes. In Haskell
  neither form wins a cell: the tree form is 3–8 % behind on the corpus, the
  no-tree form 3–13 %. All of
  this is after [same-rules tuning passes](bench/TUNING.md) in which
  every implementation, ours included, was offered hand optimisations.
- **How to read the numbers.** Every number is a range over three CI runs on
  one CPU model; a margin that flips sign across runs — or between batches
  weeks apart — is reported as a tie.

## The algorithm

`multipass-reverse` reduces the *tightest-binding* constructs first — deepest
parentheses, then `^`, then `*` `/`, then `+` `-` — one in-place sweep per
precedence level, until a single node remains. It builds the tree in the
opposite order, and that tree evaluates identically to every other parser's on
every spec and fuzz input (checked by value, not by shape). For this fixed
four-level grammar it never searches for a split point, so it is
**Θ(n) on every input, with no fallback machinery**. A fused form,
`multipass-reverse-fold` (and its no-tree twin `direct-reverse`), performs the
same level reductions on the fly with two accumulators per parenthesis frame —
no recursion, no prepass, every token touched once.
([C++](cpp/src/multipass_reverse.cpp) ·
[Rust](rust/src/fold.rs) ·
[Python](python/mathparser/evaluators.py) ·
[Haskell](haskell/src/MathParser/Strategies.hs) ·
**[full walk-through](docs/multipass-reverse.md)**)

## Result 1 — vs the classics: ahead in C++, level in Python, mixed in Rust, behind in Haskell

Random corpus, ns/leaf at n=1000, neutral 4-vCPU CI runner, median of three
independent runs of one commit on one CPU model (2026-12-24, AMD EPYC 9V74),
normalised to the fastest tree builder per language (**bold** = fastest):

| tree builder | representation | C++ | Rust | Python | Haskell |
|---|---|--:|--:|--:|--:|
| `ast-recursive-descent` | pointer AST | 2.15 | 1.84 | 1.03 | **1.00** |
| `ast-shunting-yard` | pointer AST | 2.14 | 1.90 | 1.06 | 1.17 |
| `ast-pratt` | pointer AST | 2.12 | 1.84 | **1.00** | 1.04 |
| `ast-arena` | arena AST | 1.06 | **1.00** | 1.18 | 1.10 |
| `multipass` | pointer AST | 3.24 | 2.73 | 1.69 | 1.63 |
| `multipass-arena` | arena AST | 2.00 | 1.87 | 1.96 | 1.79 |
| `multipass-bfs` | arena AST | 2.13 | 2.17 | 2.46 | 2.14 |
| `multipass-reverse` | arena AST | 1.52 | 1.42 | 1.52 | 1.46 |
| `multipass-reverse-fold` | arena AST ¹ | **1.00** | 1.04 | **1.00** | 1.04 |

¹ Pointer AST in Python (nested tuples) and Haskell (`Expr`), like the
classics there: an arena bought nothing in either runtime
([TUNING.md](bench/TUNING.md)).

**Tree form (`multipass-reverse-fold`):**
- **C++:** the fastest of nine tree builders on the random corpus, 3–6 %
  ahead of `ast-arena` in all 12 size×run measurements (5–8 % on the EPYC
  7763). In the previous batch, with the same code, it was 6–9 %.
- **Rust:** 3–5 % *behind* `ast-arena` at every size on this CPU, 4–6 %
  behind on the EPYC 7763.
- **Python:** level. Built as nested tuples, like the classics, it ties
  `ast-pratt` at n=1000 (−0.3…+0.3 %) and, over the pooled batches, at
  n=10000 (+1…+4 % in this one), and is 5–6 % ahead of the fastest classic
  (`ast-shunting-yard`) at n=10 and 100.
- **Haskell:** it loses, but narrowly since it stopped using an arena: 3–5 %
  behind `ast-rd` up to n=1000, 7–8 % at n=10000 (it was ~1.15× and ~1.3×).
  Every arena form trails the pointer classics there: contiguous
  memory is the likely edge in C++ and Rust, and a runtime that boxes every
  node leaves little of it.
- **Structured shapes:** in C++ clearly ahead on towerchain and sumchain,
  narrowly on nestchain, level on powchain (0…+4 %); in Rust clearly ahead on
  nestchain and towerchain, narrowly on sumchain, level on powchain; in
  Python it ties `ast-pratt` on nestchain and towerchain and trails it on the
  other two by 3–13 %; in Haskell it ties `ast-rd` on towerchain and loses
  the other three by 2–17 %.
- The buffered `multipass-reverse` sits ~1.4–1.5× behind the fold at n=1000.

**No-tree form (`direct-reverse`):**
- **C++:** the fastest real strategy: on the random corpus 11–13 % ahead of
  `direct-rd` and 12–15 % ahead of `direct-shunting-yard`; ahead on all four
  shapes, by 11–21 % over the fastest rival (nestchain, +11…+18 %, was only
  +4 % in the previous batch with the same code on both sides).
- **Rust:** loses to `direct-rd` on the random corpus (−10…−13 %); ahead on
  every structured shape on this CPU (powchain is a tie on the EPYC 7763).
- **Python:** ahead of `direct-rd` on the random corpus at every size
  (+1…+15 %, +2…+3 % at n=1000); loses powchain by 5–6 %, narrowly ahead on
  towerchain and sumchain, clearly on nestchain.
- **Haskell:** 3–13 % behind `direct-rd` on the random corpus and 10–16 % on
  nestchain; ties the other three shapes over the pooled batches (2–8 %
  behind in this one).

The lexer-free control `direct-scannerless` sits below the fastest real
strategy by ~12 % in C++, ~14 % in Python, ~31 % in Rust and ~10 % in
Haskell; see "Same rules" below. Every input ×
language, labelled: [one-pager](docs/one-pager.md); full prose:
[FINDINGS.md](FINDINGS.md).

## Result 2 — vs its family: the fused form is ahead on every tested input

The top-down `multipass` variants build the same tree by scanning for the
loosest operator and splitting. That scan is attackable: a flat
mixed-precedence chain (`3^2 * 2^2 / 2^2 * …` — a factored monomial) makes it
**Θ(n²)**. C++ powchain, m=8192, ns/leaf, neutral runner:

| strategy | before the rescue patch | after | worst-case machinery |
|---|--:|--:|---|
| `multipass` | 3 791 | 127 | scan budget + buckets |
| `multipass-arena` | 4 864 | 62 | budget + buckets + AVX2 |
| `direct-mp` | 3 236 | 54 | budget + buckets + AVX2 |
| `multipass-bfs` | 84 † | 63 | O(n log n) sparse-table RMQ |
| **`multipass-reverse`** | **43** | **32** | **none** |
| **`multipass-reverse-fold`** | — (new) | **26** | **none** |

`multipass-reverse` and its fused form are **the only members of the family
whose worst case is their average case**. The others needed bounded scans,
precedence buckets and AVX2 to get down to O(n log n), and they still trail
the buffered form by 1.7–3.9× and the fused form by 2.1–5.6× (powchain and
towerchain). Bottom-up's own worst case, deep parenthesis nesting, is flat
too, and the fused form is narrowly the fastest tree builder there (27 vs
`ast-arena` 29 ns/leaf at m=8192).

"Ahead on every tested input" is the fused form's result: *best* in 23 of
the 24 family cells and narrowly ahead (+1…+8 %) in Rust sumchain. It is
ahead in every cell of all 12 runs of this batch, on five CPU models; the
previous batch had one exception in 21 runs (C++ sumchain on an EPYC 9V45,
−9 % against `direct-mp`, which builds no tree). The buffered
`multipass-reverse` is *best* in 15 of the 24, narrowly ahead in one, ties
three and loses five: sumchain in Rust and Python (by 18–28 %), Rust
nestchain (18–24 %), and Python powchain and towerchain (2–8 %).

Like for like (tree against tree, no-tree against no-tree) the bottom-up
forms lead by at least 18 % in every cell of every one of the 12 runs
([details](FINDINGS.md#result-2--vs-its-family-the-fused-form-is-ahead-on-every-tested-input)).

"Before" is the last pre-fix CI run; "after" is the 2026-12-24 runs on EPYC
9V74. The two columns ran on different runners, so compare within
a column. † `multipass-bfs`'s O(1) splits dodge the powchain, but a
`^`-tower catches it the same way.
[Details.](FINDINGS.md#result-2--vs-its-family-the-fused-form-is-ahead-on-every-tested-input)

Correctness: curated spec suites and differential fuzzing in all four
languages — all fifteen strategies must agree, value or
rejection, on 6 000 random and mutated inputs per run — and CI checks that
the four languages agree with each other on the same inputs, which is what
catches a bug in a language's shared lexer.

## Same rules for every parser

A rule that helps one strategy is applied to all of them or to none. Three
lexing rules came out of writing the shortest correct evaluator, and each was
then applied wherever it applies:

1. **Parse numbers on the fast path.** Haskell's shared lexer used `reads`,
   roughly two-thirds of the fastest Haskell strategies' time. Clinger's fast
   path (bit-identical, verified) made every Haskell strategy 1.6–2.9×
   faster; the tiers did not move.
2. **Don't materialise what the algorithm never indexes.** The shared C++
   lexer streams tokens to every strategy that reads left to right; only the
   divide-and-conquer family, whose algorithm indexes the token array, still
   builds it. Every streaming C++ strategy got 16–33 % faster.
3. **Measure the lexer, don't guess it.** `direct-scannerless` is
   `direct-recursive-descent` with the lexer fused into the grammar, so the
   gap between the two *is* the lexer's cost: a bit over a fifth of the time
   in C++ and Python, almost a third in Rust, and ~10 % in Haskell. It is
   included as a control, not as a parser using the common lexer, so it is
   left out of the rankings.

Details and per-strategy effects: [FINDINGS.md](FINDINGS.md#lexing-rules--applied-to-every-parser).

The same goes for hand tuning: in 2026-11 every implementation, ours
included, was offered the same optimisations (inlining, two-mode scans,
level-aware builders, fast paths), each measured in an interleaved CI A/B
against untouched controls. The rivals kept 5–10 % gains in Python and
Rust and a few per cent in Haskell; of the fold's own candidates only Python
changes survived: a fast path, a skipped call (1–3 %) and, in a second
pass aimed only at the fold, building its tree from tuples like the Python
classics (+5–9 %). In 2026-12 the top-down family in Rust and Python got the
candidate slices its C++ and Haskell versions already had, every arena
strategy in C++ and Rust got a non-recursive evaluation pass, and the C++
fold dropped its lookahead slot. The same idea was then offered to the C++
classics: shunting-yard never had the slot, `direct-rd` gained 1–3 % from a
lighter form of it, which was kept, and the others gained nothing or lost.
Last, the Haskell fold got the pointer tree its classics use (+10–21 % on the
corpus). Every attempt, kept or not, is in
[bench/TUNING.md](bench/TUNING.md).

## Scope

This is a *specialized* parser for one fixed grammar — numbers, five binary
operators, unary ±. The one-sweep-per-precedence-level structure is tuned to
exactly that and is **not** a general-purpose technique: richer grammars
(function calls, statements, many precedence levels) stay recursive descent's
and Pratt's home turf. The results above are claims about that narrow job —
whether the approach generalizes is an open question, not a claim.

Nor is bottom-up per-level reduction new: operator-precedence parsing and the
multi-pass expression translators of early compilers work the same way. What
this repo tests is whether a fused, single-sweep form of that old idea
competes with today's defaults under identical rules — and the answer is
measured, not assumed.

## Where to look

- [FINDINGS.md](FINDINGS.md) — grammar, build & run, the cross-language table,
  the lexing rules, both results in full.
- [docs/multipass-reverse.md](docs/multipass-reverse.md) — the algorithm,
  step by step, and the fused variant.
- [docs/one-pager.md](docs/one-pager.md) — every input × every language,
  labelled best / narrowly ahead / tie / loses from three runs.
- [cpp/](cpp/README.md) · [rust/](rust/README.md) · [python/](python/README.md) · [haskell/](haskell/README.md)
  — per-language implementations and tables.

## How this was built

Development was substantially assisted by Claude Code, which is why most
commits carry a `Co-Authored-By: Claude` line. The algorithm, the rules and
the conclusions are the author's. Every number above comes from the CI
runs cited in [FINDINGS.md](FINDINGS.md), regenerated by
[`bench/tables.py`](bench/tables.py) from the raw outputs archived in
[`bench/results/`](bench/results/) (GitHub deletes CI artifacts after 90
days), and every claim can be rechecked from the code in this repo.

Small margins depend on the machine. GitHub hands out different CPU models
per run, and between models the small margins move by a few per cent; even
on one model, batches run weeks apart moved single cells by up to 7 points
(runner image and kernel changed in between). Treat any cell within ~7 % of
a label boundary as environment-dependent (see the
[one-pager](docs/one-pager.md)).
