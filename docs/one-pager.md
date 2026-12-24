# Bottom-up multipass parsing — the one-pager

**Claim tested:** a parser that reduces an expression *bottom-up* — deepest
parentheses first, then `^`/unary, then `* /`, then `+ -`, one sweep per
precedence level, no split search — is a competitive way to evaluate
`-2 ^ 2 + 3 * (4 - 1)`, not just a curiosity.

## Verdict

- **It is correct.** It agrees with the other fourteen strategies, value or
  rejection, on every spec case and on 6 000 fuzzed inputs per run, in all
  four languages.
- **Against its own top-down family the fused form is ahead on every tested input** — of
  the 24 cells of the family scoreboard below (6 inputs × 4 languages) 23
  are *best* and one, Rust sumchain, is *ahead, narrowly* (+1…+8 %). It needs
  no worst-case machinery: its worst case *is* its average case. On the
  family's own C++ worst-case shapes the top-down variants trail the fused
  form by 2.1–5.6× (and the buffered version of it, itself 1.3–1.5× slower
  than the fused form there, by 1.7–3.9×). The buffered version is not ahead
  everywhere: it loses five of the 24 cells and ties three. The fused form
  is ahead of the whole family in every cell of all 12 runs of this batch,
  whatever the CPU, and like for like (tree against tree, no-tree against
  no-tree) by at least 18 %
  ([details](../FINDINGS.md#result-2--vs-its-family-the-fused-form-is-ahead-on-every-tested-input)).
- **Against the classic parsers it depends on the language:** ahead in C++,
  level or narrowly ahead on the Python corpus, **behind on the Rust
  corpus**, behind in Haskell. These numbers are after
  [same-rules tuning passes](../bench/TUNING.md) that offered every
  implementation hand optimisations.
  - C++: the fastest tree builder on the random corpus, by 3–6 % (5–6 % at
    n=1000), clearly ahead on towerchain and sumchain, narrowly on nestchain,
    level on powchain. Its no-tree form is the fastest real strategy: 11–13 %
    ahead of `direct-rd` and 12–15 % ahead of `direct-shunting-yard` on the
    corpus, and ahead on all four shapes (nestchain is the least certain of
    them, see the note under its table).
  - Rust: the tree form *loses* the random corpus to `ast-arena` by 3–5 %
    (4–6 % on the EPYC 7763), is level on powchain, narrowly ahead on
    sumchain and clearly ahead on towerchain and nestchain. The no-tree form
    loses the corpus to `direct-rd` by 10–13 %, is narrowly ahead on powchain
    and clearly ahead on the other three shapes.
  - Python: the tree form ties `ast-pratt` on the random corpus at both
    sizes, on towerchain and on nestchain, and loses powchain (9–13 %) and
    sumchain (3–5 %). It builds the same nested-tuple tree as the classics
    (an arena of tuples bought nothing in CPython; see
    [TUNING.md](../bench/TUNING.md)); in C++ and Rust it is an arena. The
    no-tree form is narrowly ahead of `direct-rd` on the random corpus
    (+1…+3 %), towerchain and sumchain, clearly ahead on nestchain, and loses
    powchain by 5–6 %.
- **In Haskell neither form wins a cell.** The tree form now builds the same
  pointer tree as the classics instead of an arena, which closed most of its
  gap: it trails the fastest classic by 3–4 % at n=1000 and 7–8 % at n=10000,
  ties towerchain and loses the other three shapes by 2–17 % (it was 1.1–1.3×
  slower everywhere). The arena's edge elsewhere appears to come from
  contiguous memory, and a runtime that boxes every node leaves little of
  that to exploit. The no-tree form ties recursive descent on powchain,
  towerchain and sumchain over the pooled batches (in this batch alone it is
  2–8 % behind) and is 4–16 % behind it on the corpus and nestchain.

## Scoreboard

### Tree-building form `multipass-reverse-fold` vs the best classic tree builder

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+5…+6 % vs `ast-arena`) | loses (-4 % vs `ast-arena`) | tie (0 % vs `ast-pratt`) | loses (-4…-3 % vs `ast-rd`) |
| random corpus (n=10000) | ahead, narrowly (+5 % vs `ast-arena`) | loses (-3 % vs `ast-arena`) | tie † (+1…+4 % vs `ast-pratt`) | loses (-8…-7 % vs `ast-rd`) |
| powchain | tie (0…+4 % vs `ast-arena`) | tie † (+1…+2 % vs `ast-arena`) | loses (-13…-9 % vs `ast-pratt`) | loses (-3…-2 % vs `ast-rd`) |
| towerchain | **best** (+21…+26 % vs `ast-arena`) | **best** (+10…+11 % vs `ast-arena`) | tie (-2…0 % vs `ast-pratt`) | tie (-2…+1 % vs `ast-rd`) |
| sumchain | **best** (+5…+10 % vs `ast-arena`) | ahead, narrowly (+2…+3 % vs `ast-arena`) | loses (-5…-3 % vs `ast-pratt`) | loses (-11…-2 % vs `ast-rd`) |
| nestchain | ahead, narrowly † (+7…+10 % vs `ast-arena`) | **best** (+35…+39 % vs `ast-arena`) | tie (0…+1 % vs `ast-pratt`) | loses (-17…-3 % vs `ast-pratt`) |

C++ on the corpus: the lead was +6…+9 % in the previous batch and is +3…+6 %
in this one, with neither parser changed in between. Treat it as "a few per
cent".

C++ sumchain: `ast-arena` runs at either ~27 or ~33 ns/leaf there, one mode
per run. All three runs here are in the fast mode; the slow one gave +24 % in
the previous batch.

### No-tree form `direct-reverse` vs the best classic no-tree evaluator

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+11…+12 % vs `direct-rd`) | loses (-12…-11 % vs `direct-rd`) | ahead, narrowly (+2…+3 % vs `direct-rd`) | loses (-4 % vs `direct-rd`) |
| random corpus (n=10000) | **best** (+11…+12 % vs `direct-rd`) | loses (-12…-11 % vs `direct-rd`) | ahead, narrowly (+1…+2 % vs `direct-rd`) | loses (-13…-8 % vs `direct-rd`) |
| powchain | **best** (+16…+21 % vs `direct-sy`) | ahead, narrowly (+2 % vs `direct-rd`) | loses (-6…-5 % vs `direct-rd`) | tie † (-8…-6 % vs `direct-rd`) |
| towerchain | **best** (+15 % vs `direct-rd`) | **best** (+13…+20 % vs `direct-rd`) | ahead, narrowly (+4…+6 % vs `direct-rd`) | tie † (-6…-3 % vs `direct-rd`) |
| sumchain | **best** (+16…+20 % vs `direct-rd`) | **best** (+14 % vs `direct-rd`) | ahead, narrowly (+1…+2 % vs `direct-rd`) | tie † (-4…-2 % vs `direct-rd`) |
| nestchain | **best** (+11…+18 % vs `direct-sy`) | **best** (+11 % vs `direct-rd`) | **best** (+11 % vs `direct-sy`) | loses (-16…-10 % vs `direct-rd`) |

† (both tables) Label over this batch plus the earlier 9V74 batches whose code
on both sides of the comparison is unchanged (see "Earlier batches" below).
This batch's three runs alone would say *ahead, narrowly* for the tree form on
the Python corpus at n=10000 and on Rust powchain, *best* for it on C++
nestchain, and *loses* for Haskell's no-tree form on all three † shapes.

C++ nestchain: read *best* with care. The column is labelled from this batch
alone because `direct-rd` changed, but the rival in this cell is `direct-sy`,
which did not. The previous batch had the same two parsers at +4 %, which
would make the cell *ahead, narrowly*.

### `multipass-reverse-fold` vs the best of its own top-down family

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+39 % vs `direct-mp`) | **best** (+36 % vs `direct-mp`) | **best** (+39…+40 % vs `direct-mp`) | **best** (+36…+39 % vs `multipass`) |
| random corpus (n=10000) | **best** (+40 % vs `direct-mp`) | **best** (+39…+40 % vs `direct-mp`) | **best** (+39…+41 % vs `direct-mp`) | **best** (+53…+62 % vs `direct-mp`) |
| powchain | **best** (+52…+54 % vs `direct-mp`) | **best** (+34…+35 % vs `direct-mp`) | **best** (+8…+12 % vs `direct-mp`) | **best** (+56…+58 % vs `multipass`) |
| towerchain | **best** (+65…+66 % vs `direct-mp`) | **best** (+18…+19 % vs `direct-mp`) | **best** (+9…+10 % vs `direct-mp`) | **best** (+62…+63 % vs `multipass`) |
| sumchain | **best** (+13…+25 % vs `direct-mp`) | ahead, narrowly (+1…+8 % vs `direct-mp`) | **best** (+7 % vs `direct-mp`) | **best** (+31…+37 % vs `multipass`) |
| nestchain | **best** (+49…+55 % vs `multipass-arena`) | **best** (+34…+36 % vs `direct-mp`) | **best** (+44 % vs `direct-mp`) | **best** (+53…+54 % vs `multipass`) |

Sumchain is where the top-down members come closest to the fused form: its
single precedence level gives the split-scan machinery nothing to search, so
they do one trivial pass. The closest published cell is Rust, +1…+8 % over
`direct-mp`, which builds no tree while the fused form does; it is +12…+28 %
in the nine runs on other CPU models. C++ `direct-mp` on sumchain is bimodal
— ~30 or ~45 ns/leaf, switching between sizes and runs with no pattern — so
this table shows the per-run margin over the fastest member of each run. The
fused form trails no family cell in any of the 12 runs; the smallest margin
is +0.6 % (Python sumchain on an EPYC 9V45). In the previous batch, C++
`direct-mp` was 9 % ahead on sumchain in one of 21 runs, also on an EPYC
9V45.

The Rust and Python margins are smaller than in the tables published before
2026-12-22: their top-down parsers used to binary-search for a candidate slice
that the C++ and Haskell ones are handed, and now get it too
([TUNING.md](../bench/TUNING.md)).

Numbers behind the cells (ns/leaf, medians of the three runs) are in
[FINDINGS.md](../FINDINGS.md) and the per-language READMEs; the
walk-through of the algorithm is in [multipass-reverse.md](multipass-reverse.md).

## How it was tested

**Setup.** The same algorithm was implemented in C++, Rust, Python and
Haskell next to fourteen other strategies (recursive descent, shunting-yard,
Pratt, arena AST, bytecode VM, four top-down divide-and-conquer variants and
a lexer-free control), all sharing one lexer, one grammar, one spec suite
and differential fuzzing. Every strategy ran on a shared random corpus at
10, 100, 1 000 and 10 000 leaves and on four adversarial shapes
(mixed-precedence chains, `^`-towers, a single-precedence chain, deep
nesting), on a neutral 4-vCPU GitHub runner, **three independent times**,
all four languages from the same commit in the same runs. All three runs
landed on one CPU model (AMD EPYC 9V74, read from each run's `env.txt`),
toolchains pinned (GCC 14.2, rustc 1.98.1, GHC 9.6.7, the image's Python
3.12). Within each run the strategies are timed round-robin, so drift on
the runner falls on all of them alike. In an earlier batch one run ran
~1.3× slower in absolute terms on the same model, which is why only
within-run ratios are compared.

**Labels.** A cell is labelled from the *range across the three runs*
(lowest%, highest%):
- **best** if the low end is ≥5 % ahead;
- *ahead, narrowly* if the low end is ≥0.5 % ahead but under 5 %;
- *loses* if the high end is ≤0.5 % behind;
- *tie* otherwise — which covers a sign flip across runs, but also a range
  that sits entirely within ±0.5 %, ahead or behind, since that is noise on
  this runner.

**Earlier batches (†).** A column is labelled over this batch plus every
earlier 9V74 batch whose code on both sides of the comparison has not
changed since (`POOL_DEPTH` in `tables.py`). The C++ no-tree column and the
Haskell tree and family columns changed in this batch and use it alone. The
C++ and Rust tree and family columns and the Python family column pool over
two batches, the Python tree and no-tree columns over three, and the Rust and
Haskell no-tree columns over four (twelve runs, back to 2026-11-12). Batches run weeks apart have moved labels without
a code change, so a margin that clears a label boundary in only some batches
does not get that label. Cells marked † carry a label that this batch's three
runs alone would not give; the range shown is still this batch's.

**Runs per batch.** 12 runs of the commit were dispatched. Exactly three
landed on the EPYC 9V74, and those are the tables; the other nine landed on
four other CPU models and are used only for the next note.

**Other CPU models.** The range measures run-to-run spread on *one* CPU
model. GitHub hands out several models, and across them the ratios move by
more than that. Labelled by the same thresholds, but from their own two or
three runs alone, the other models differ from the 72 published labels in:

| model (runs) | labels that differ | against the fused form | for it |
|---|--:|--:|--:|
| EPYC 7763 (2) | 12 | 5 | 7 |
| Xeon 8573C (3) | 16 | 12 | 4 |
| Xeon 6975P-C (2) | 15 | 10 | 5 |
| EPYC 9V45 (2) | 18 | 10 | 8 |

Five or six in each row are † cells, where pooling rather than the CPU is
part of the difference. The ones that matter most for the claims above:

- C++'s tree form on the corpus at n=1000 is only narrowly ahead on both
  Xeons (+3…+5 %) and ties on the EPYC 9V45 (0…+1 %); on powchain it is ahead
  on all four models.
- C++'s no-tree form ties on towerchain (0…+7 %) and nestchain (−1…+4 %) on
  the Xeon 8573C.
- Rust's no-tree form ties powchain on the EPYC 7763 (−6…+3 %), and its tree
  form loses it on the Xeon 6975P-C (−2…−1 %).
- Haskell's tree form loses towerchain on three of the four (−19…−4 %).
- Rust's fused form is *best* of its family on sumchain on all four.

Every differing cell is listed in
[FINDINGS.md](../FINDINGS.md#other-cpu-models). The tables use EPYC 9V74
because the previously published batches ran on it, and they keep that model
for continuity rather than mixing models. Treat any cell within ~7 % of the
line as environment-dependent.

## What it does *not* claim

- It is not faster than a lexer-free evaluator: `direct-scannerless`, recursive
  descent with the lexer fused into the grammar, beats every strategy on the
  random corpus (median over sizes: C++ by ~12 %, Python ~14 %, Rust ~31 %,
  Haskell ~10 %). That is the cost of having a shared
  lexer at all and every real strategy in the table pays it; it is the
  control, not a rival.
- The design targets this one four-level grammar. "One sweep per precedence
  level" does not carry over for free to function calls of arbitrary arity,
  mixed associativity, statements, or a dozen-plus precedence levels; for
  those, recursive descent and Pratt parsing remain the general-purpose
  default.
- Margins under ~5 % are reported as ranges and labelled *narrowly* or *tie*
  on purpose: single-run numbers at that scale flip sign on the same runner,
  and batches run weeks apart moved single cells by up to 7 points.

*Data: CI bench runs 51579469133, 51579501025, 51579512725 (2026-12-24,
`main` at 1ae7778, all on AMD EPYC 9V74, the only three of 12 dispatched that
landed on it); pooled per column, as above, with the earlier 9V74 batches
51084335687, 51084354463, 51085916658 (2026-12-22, 7d7d25c), 43227113612,
43227138258, 43231342538 (2026-11-12, the fold-only pass) and 43186179671,
43186221304, 43201629859 (2026-11-12, a7f2a16). Other models: EPYC 7763
51579488946, 51579508894; Xeon 8573C 51579472904, 51579476940, 51579493097;
Xeon 6975P-C 51579480938, 51579504659; EPYC 9V45 51579485048, 51579496978.
All 12 runs are archived in
[`bench/results/`](../bench/results/) and the tables are regenerated with
[`bench/tables.py`](../bench/tables.py), command in its README.*
