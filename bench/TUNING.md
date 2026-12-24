# Same-rules tuning audit (2026-11)

Every implementation, ours included, was offered the same kind of hand tuning,
and every idea was measured. This file records what was tried, what was kept
and why, so a reader can check that the rivals were not left untuned.

## Rules

- **Measurement.** A full-build A/B on GitHub runners (the temporary `ab`
  workflow on the tuning branch). `base` is `main`, `var`
  is the tuning branch. Both are built in the same job and run interleaved,
  with the order alternated per round, and every job is compared within
  itself. Strategies whose code did not change are the controls. Laptop runs
  were not used to decide anything: untouched strategies moved 20–40 % there.
- **Accept** a change if it gains beyond the controls' spread and **no cell
  of any strategy sharing that code gets worse** than the controls.
- **Tie-break, added during the audit:** when a *rival's* result is
  ambiguous (it gains in some jobs and is neutral in others, with no worse
  cell), keep it. That can only make our claims more conservative. Our own
  changes get no such benefit of the doubt.
- **At most 2–3 ideas per strategy.** A technique the fused fold already has
  is offered to every strategy whose shape allows it.

## Grid

Percentages are base/var − 1, medians over jobs (+ means the change made the
strategy faster). Run IDs are `ab` workflow runs.

| Lang | Technique | Applied to | Result | Kept? | Runs |
|---|---|---|---|---|---|
| C++ | two-mode operand/operator scan | shunting-yard (tree + direct) | neutral to −7 % | no | 42925215038 |
| C++ | `^ leaf` fast path (twin of the sign fast path) | fold (tree + direct) | direct powchain +11 %, but direct nestchain −5 % and tree powchain −9 % on 9V74 | no | 42985526677 |
| Rust | level-aware builder forms (`add_sub`/`mul_div`/`pow`) in RD — the C++ RD already writes these inline | recursive descent | direct-rd corpus +7…+10 %, nestchain +13…+37 %; ast-arena flat | yes | 42983981414, 43112168784 |
| Rust | two-mode scan | shunting-yard | direct-SY +3 % corpus/powchain in one sample, −1…+2 % in the other; no worse cell (tie-break) | yes | 43110431215, 43112168784 |
| Rust | two-mode scan | bytecode compile | powchain −5 % on 9V74 | no | 43110431215 |
| Rust | `^ leaf` fast path | fold (tree + direct) | direct powchain +11 %, nestchain +10 %; tree nestchain −1…−3.5 % vs control in 8/9 jobs | no | 42983981414, 43112168784 |
| Python | hand inlining (cached token kind, helpers folded into the caller, precedence table) | RD, Pratt, SY, bytecode | classics +5…+10 % corpus, +4…+13 % powchain, +25…+35 % nestchain (RD/Pratt/arena) | yes | 42927364429, 42983981414, 43112168784 |
| Python | the same treatment | fold, multipass candidates | within the controls | no | 42927364429 |
| Python | `^ leaf` fast path | fold (tree + direct) | powchain +1…+5 %; other cells within the controls | yes | 42983981414, 43112168784 |
| Haskell | strict `case` on (result, rest) pairs instead of a lazy `let` | RD, Pratt, scannerless | relative to the five controls: direct-rd corpus +2…+5 %, powchain +6…+7 %; ast-arena powchain +5…+7 % | yes | 43111184403, 43112168784, 43180075680, 43181187054 |
| Haskell | operator kinds tested directly, not by `elem` | SY, bytecode | within noise; kept for symmetry with the fold | yes | 43111184403 |
| Haskell | the same `elem` change | multipass candidates, reverse-mp | within noise | no (they serve as controls) | 43111184403 |
| Haskell | pending level as (kind, operand) arguments, not `Maybe (Op, r)`; sign and `^ leaf` fast paths | fold (tree + direct) | relative to controls: tree powchain +4 %, but sumchain −2.6 % and nestchain −3.9 % | no | 43180075680 |
| Haskell | sign and `^ leaf` fast paths only (old `Maybe` pending) | fold (tree + direct) | relative to controls: tree powchain +4 %, sumchain −2.1 %, nestchain −2.0 %; direct form flat | no | 43181187054 |
| Rust | each sub-range receives its slice of the candidate list instead of binary-searching for it (C++ and Haskell already did); only the depths used by the previous call are cleared | top-down family | corpus +16…+81 %, powchain +74…+178 %, towerchain +56…+118 %, sumchain +55…+159 %, nestchain flat | yes | 51063994370 |
| Python | the same slice passing | top-down family | corpus +9…+23 %, chains +12…+26 %, nestchain +7…+9 % | yes | 51063994370 |
| C++ | clear only the depths used by the previous call | top-down family | corpus and chains within the controls; `direct-mp` −1…−4 % | no | 51063994370 |

### Second pass on the fused form only (2026-11-12)

A pass aimed only at our own algorithm, under the same rules. Every
candidate, kept or not:

| Lang | Technique | Applied to | Result | Kept? | Runs |
|---|---|---|---|---|---|
| Python | test for an empty segment before calling `fold()`; `close()` inlined on `)` | fold (tree + direct) | fold +1…+3 % on the corpus (all sizes), nestchain +2…+6 %; direct-reverse +1…+3.5 %; no cell below the controls; reproduced in a second run | yes | 43219850832, 43222282097 |
| Python | tree built with `TupleBuilder` (nested tuples, as `ast-pratt`/`ast-rd`) instead of `ArenaBuilder` — a representation change, made with the author's approval | fold (tree form) | +5…+9 % on the corpus at n ≤ 1000, +0…+3 % at n=10000, +3…+14 % on the shapes; controls within ±1 % | yes | 43224528039 |
| Python | the same guard before `close_seg()` (lone-operand segment) | buffered `multipass-reverse` | within the controls | no | 43222282097 |
| Python | (rivals) the same guard | SY, bytecode | not applicable: their hot path already has no such call | — | — |
| Rust | stacks pre-sized to the source length and indexed by local tops (safe, bounds-checked) instead of `push`/`pop`/`len` | fold (tree + direct) | direct nestchain +7…+9 %, tree powchain +2…+7 %; the corpus gain (+3…+5 %) is matched by untouched `direct-rd` and `ast-arena` in the same jobs (binary layout); direct powchain −1.4…−2.0 % in every 9V74/7763 job | no | 43219336881, 43219932773 |
| Rust | the same, with the segment folded as one reversed slice (one range check) | fold (tree + direct) | the same picture; direct powchain −1.5 % on 9V74 | no | 43222196667 |
| Haskell | strict `Pend` / `Frame` constructors instead of `Maybe (Op, r)` and tuples | fold (tree + direct) | relative to controls: tree corpus +2.1 / +2.6 % (two runs), direct corpus +0.6 / +1.3 %, direct powchain −1.8 / −1.1 %; absolute numbers of all strategies moved by up to 25 % between builds | no (not separable from noise; a worse cell) | 43219343072, 43220540360 |
| Haskell | `Pend` plus the sign fast path | fold (tree + direct) | tree powchain −2.6 %, direct corpus −1.6 % | no | 43219349474 |

The Python tree form's gap to `ast-pratt` was mostly the arena
representation, not the scan: a list of tuples indexed by int buys nothing
in CPython (`ast-arena` trails `ast-rd` by the same margin). With tuples the
fold is now on the classics' representation in Python, and only there; it
stayed an arena in C++, Rust and Haskell (Haskell followed in the fourth
pass below). Haskell's gap, where every arena
form trails the pointer classics, is untouched.

### Third pass: fold variants (2026-12-22)

Same rules. The first run measured the ideas in steps, the second the
version that was kept, against `main`.

| Lang | Technique | Applied to | Result | Kept? | Runs |
|---|---|---|---|---|---|
| C++ | tokens read where they are used, no lookahead slot | fold (tree + direct) | direct form +13…+15 % on the corpus, +10…+27 % on the shapes; tree form +2 % on the corpus, +8 % on powchain and towerchain, −4 % on sumchain and nestchain (within the controls there) | yes | 51070414539, 51073081571 |
| C++, Rust | the arena is evaluated in one forward pass (children always precede their parent) instead of a recursive walk | every arena strategy, rivals included | corpus: fold +7…+9 %, `ast-arena` +5…+9 %, top-down members +2…+5 %; more on the shapes, with `ast-arena` gaining more than the fold on C++ sumchain (+45 % vs +4 %) | yes | 51070414539, 51073081571 |
| Rust | no lookahead slot | fold (tree + direct) | corpus +4…+11 %, but −8…−18 % on all four shapes | no | 51070414539 |
| Python | builder methods cached in locals; the fold's closures written out | RD, Pratt, SY, fold (tree + direct) | nothing beyond the controls; SY powchain −9 % | no | 51070414539 |

### The same technique offered to the C++ classics (2026-12-22)

The fold's no-lookahead change raised an obvious question: would the C++
classics gain from it too? `direct-sy` and `ast-sy` read their tokens in a
plain loop and never had a slot. The others keep the current token in a
member. Ten jobs per run on mixed CPUs; the second run measured the kept
version alone.

| Lang | Technique | Applied to | Result | Kept? | Runs |
|---|---|---|---|---|---|
| C++ | current token read in place, not copied on every `take()` | `direct-rd` | corpus +1…+3 % (medians; up to +8 % on Xeon, ~+1 % on EPYC 9V74), nestchain +5…+7 %; no worse cell | yes | 51094791139, 51095706160 |
| C++ | the same | `ast-rd`, `ast-pratt`, `ast-arena` | within the controls | no | 51094791139 |
| C++ | no slot at all: a rule takes its first token by value and returns the next one's kind and position in registers | `direct-rd` | corpus +2…+5 %, but towerchain −4 % (−12…0 %) | no | 51094791139 |
| C++ | the same | `ast-arena` | corpus −1 % (−9…+2 %), shapes −9…−29 % | no | 51094791139 |

So the fold's C++ margins do not come from a technique withheld from its
rivals. With the kept change `direct-reverse` still leads `direct-rd` in every
job and cell, by 8–16 % on the corpus. The tables published on 2026-12-22 predate this
change; those from 2026-12-24 on include it.

**Weak spot: C++ sumchain.** In the second run the kept version of the tree
form measured −9 % there (−17…+1 % over six jobs). Untouched strategies moved
from −34 to +70 % in the same cell, so the rules do not count it as a worse
cell, but a small real loss cannot be excluded. With `ast-arena` faster, the
tree form's margin over it on that shape drops from +16…+37 % to +3…+9 %.

### Fourth pass: Rust and Haskell (2026-12-24)

Aimed at the two languages where the fused form still trails the classics.
Results are relative to the median of six untouched strategies in the same
job, as medians over jobs on mixed CPUs.

| Lang | Technique | Applied to | Result | Kept? | Runs |
|---|---|---|---|---|---|
| Haskell | tree built as `Expr` (as `ast-rd`/`ast-pratt`) instead of the arena: a representation change, made with the author's approval | fold (tree form) | corpus +10…+13 % at n ≤ 1000, +21 % at n=10000; shapes +14…+19 %; positive in every job and cell | yes | 51575567708 |
| Haskell | the pending operator is a constructor, so each `sBin` gets a known `Op`, as in RD | fold (tree + direct) | corpus within the controls; towerchain −5 %, sumchain −8…−10 % | no | 51573649267 |
| Haskell | a known `Op` per branch, on top of the row above | Pratt, SY (tree + direct) | Pratt within the controls; `direct-sy` 0…+4 %, but `ast-sy`, which shares the code, slips 1…2 % on the larger corpus sizes and powchain, so the tie-break does not apply | no | 51573649267 |
| Rust | test for a lone operand first, segment loop moved out of line | fold (tree + direct) | corpus +2…+5 % in three runs, sumchain +4…+7 %, but tree nestchain −6…−7 % in all seven EPYC 7763 jobs and direct powchain −8 % in both Xeon 8370C jobs | no | 51573649267, 51575567708, 51577110118 |
| Rust | the same test, loop left inline | fold (tree + direct) | no effect | no | 51577110118 |
| Rust | the out-of-line loop plus no lookahead slot | fold (tree + direct) | corpus +7…+12 %, all four shapes −12…−17 % | no | 51573649267 |

The rejected Rust change gains on the EPYC 9V74, the model the tables are
published from. It was dropped because the losses on the other two models
repeat in every job there, and our own changes get no benefit of the doubt.

With `Expr` the Haskell tree form still trails the fastest classic tree
builder, by 4–7 % on the corpus (medians) instead of 13–23 %, and by 4–9 % on
the shapes instead of 18–23 %. The gain comes from no longer paying for the
arena, not from the scan. The fold now stays an arena only in C++ and Rust.

## What the 2026-11 passes changed

Only rivals' changes survived in Rust and Haskell. The changes to ours
that were kept are the Python `^ leaf` fast path (powchain only) and, in
the second pass, the Python empty-segment guard and the switch of the
Python tree form to tuples. C++ is
unchanged. In Haskell all fifteen strategies moved a few percent between
builds, untouched ones included, so the Haskell numbers above are taken
relative to the median of five untouched strategies in the same job. The published tables are regenerated from a fresh 3× EPYC 9V74
batch after these changes, and the labels are pooled only over batches with
unchanged code.

## Effect on the published scoreboard

The published tables were regenerated from runs 43186179671, 43186221304
and 43201629859 (2026-11-12, commit a7f2a16, EPYC 9V74). Against the
previously published batch, 19 of the 72 labels changed; 13 went against
the fused form:

- **Python, tree form:** the corpus at n=1000 (tie → loses), at n=10000
  (narrowly ahead → loses), towerchain and nestchain (tie → loses).
- **Python, no-tree form:** n=1000 and sumchain (best → tie), n=10000
  (best → loses), powchain (tie → loses).
- **Rust, no-tree form:** the corpus at both sizes (tie → loses).
- **Rust, tree form:** towerchain (best → narrowly ahead).
- **Haskell, no-tree form:** powchain (narrowly ahead → loses) and
  towerchain (tie → loses).

Six went for it, and none comes from the fold getting faster:

- **Rust, tree form:** the corpus at both sizes, powchain and sumchain,
  tie → narrowly ahead. These moved because the column is no longer pooled
  with the earlier batches: `ast-arena` shares the recursive-descent parser
  that changed.
- **C++, no-tree form:** n=10000, loses → tie. C++ code is unchanged; this
  is run-to-run noise.
- **Haskell, no-tree form:** sumchain, loses → tie.


### After the fold-only pass

The tables were then regenerated from runs 43227113612, 43227138258 and
43231342538 (2026-11-12, EPYC 9V74), which include the two kept Python
changes. Against the batch above, 11 of the 72 labels changed:

- **Python, from the code change:** tree form at n=1000, n=10000 and
  nestchain (loses → tie, all against `ast-pratt`); no-tree form at
  n=1000, n=10000 and sumchain (tie or loses → narrowly ahead of
  `direct-rd`).
- **Unchanged code, batch-to-batch movement:** Rust tree form on the
  corpus at both sizes and on powchain (narrowly ahead → tie, against
  `ast-arena`; this batch alone gives the same labels); C++ tree form on
  towerchain (best → narrowly ahead, +3…+14 % across runs); Haskell
  no-tree form on powchain (loses → tie).

Three went against the fused form, all in code that did not change. The
pooling depth per column (`POOL_DEPTH` in `tables.py`) now lists which
earlier batches still share both sides' code with this one; see
[results/README.md](results/README.md).

### After the 2026-12 passes

The tables were regenerated from runs 51084335687, 51084354463 and
51085916658 (2026-12-22, commit 7d7d25c, EPYC 9V74). Against the batch
above, 17 of the 72 labels changed. Eleven went for the fused form:

- **C++, no-tree form:** all six cells (tie, narrowly ahead or loses → best;
  nestchain loses → narrowly ahead). The lookahead slot is gone.
- **C++, tree form:** the corpus at both sizes and towerchain (narrowly
  ahead → best).
- **Rust, tree form:** towerchain (narrowly ahead → best).
- **Haskell, no-tree form:** towerchain (loses → tie); unchanged code.

Six went against it:

- **Rust, tree form:** the corpus at both sizes (tie → loses, −3…−5 %). In
  the A/B both gained about equally from the shared evaluation pass; in
  this batch `ast-arena` comes out ahead.
- **C++, tree form:** powchain (best → tie) and nestchain (best → narrowly
  ahead). `ast-arena`, which shares the new evaluation pass, closed
  the gap.
- **Rust, family:** sumchain (best → narrowly ahead): the rivals got their
  candidate slices.
- **Python, no-tree form:** towerchain (best → narrowly ahead, +6 % →
  +4…+6 %); unchanged code.

One shift changed no label but is large: Rust `direct-reverse` went from
3–7 % to 10–13 % behind `direct-rd` on the corpus with neither source file
changed. The cause is not known.

### After the fourth pass

The tables were regenerated from runs 51579469133, 51579501025 and
51579512725 (2026-12-24, commit 1ae7778, EPYC 9V74): the three of 12
dispatched runs that landed on that model. The code differs from the batch
above in two places, C++ `direct-rd` and the Haskell tree fold. 4 of the 72
labels changed.

Three went for the fused form:

- **Haskell, tree form:** towerchain (loses → tie), from the code change. The
  other five cells are still *loses*, but by 2–17 % instead of 1.1–1.3×.
- **Python, tree form:** towerchain (loses → tie, −2…0 %); unchanged code.
- **C++, no-tree form:** nestchain (narrowly ahead → best, +4 % →
  +11…+18 %). Neither the fold nor the rival, `direct-sy`, changed: `direct-sy`
  ran at ~21 ns/leaf here and ~18 in the batch above. The label stands only
  because the column is not pooled (`direct-rd` changed); pooled, it would
  still be *ahead, narrowly*.

One went against it:

- **C++, tree form:** the corpus at n=10000 (best → narrowly ahead). Unchanged
  code: over the four sizes the lead over `ast-arena` went from +6…+9 % to
  +3…+6 %.

The lighter token read in `direct-rd` made it the closest no-tree rival in
C++: `direct-reverse` leads it by 11–13 % on the corpus (12–16 % before).
