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
  are *best* and one, Rust sumchain, is *ahead, narrowly* (+4 %). It needs
  no worst-case machinery: its worst case *is* its average case. On the
  family's own C++ worst-case shapes the top-down variants trail the fused
  form by 2.1–5.5× (and the buffered version of it, itself 1.3–1.5× slower
  than the fused form there, by 1.6–3.9×). The buffered version is not ahead
  everywhere: it loses seven of the 24 cells, sumchain in three languages
  among them. Like for like (tree against tree, no-tree against no-tree)
  bottom-up is ahead in every cell of all 21 runs of this batch, whatever
  the CPU ([details](../FINDINGS.md#result-2--vs-its-family-the-fused-form-is-ahead-on-every-tested-input)).
- **Against the classic parsers it depends on the language:** ahead in C++,
  level or narrowly ahead on the Python corpus, **behind on the Rust
  corpus**, behind in Haskell. These numbers are after
  [same-rules tuning passes](../bench/TUNING.md) that offered every
  implementation hand optimisations.
  - C++: the fastest tree builder on the random corpus (+8 % at the two
    sizes below, +6…+9 % over all four), clearly ahead on towerchain and
    sumchain, narrowly on nestchain, level on powchain. Its no-tree form is
    the fastest real strategy: +11 % over `direct-shunting-yard` on the
    corpus, clearly ahead on three shapes and narrowly on nestchain.
  - Rust: the tree form *loses* the random corpus to `ast-arena` by 3–5 %
    (4–7 % on the EPYC 7763), is level on powchain, narrowly ahead on
    sumchain and clearly ahead on towerchain and nestchain. The no-tree form
    loses the corpus to `direct-rd` by 10–13 %, is narrowly ahead on powchain
    and clearly ahead on the other three shapes.
  - Python: the tree form ties `ast-pratt` on the random corpus at both
    sizes and on nestchain and loses the other three shapes by 1–15 %. It
    builds the same nested-tuple tree as the classics (an arena of tuples
    bought nothing in CPython; see [TUNING.md](../bench/TUNING.md)); in C++
    and Rust it is an arena, and Haskell moved to a pointer tree on
    2026-12-24, after these tables. The no-tree form is narrowly ahead
    of `direct-rd` on the random corpus (+1…+3 %), towerchain and sumchain,
    clearly ahead on nestchain, and loses powchain by 4–5 %.
- **In Haskell neither form wins a cell.** The tree form is 1.1–1.3× slower
  than the pointer-AST classics on every input. Its edge elsewhere appears to
  come from contiguous memory, and a runtime that boxes every node leaves
  little of that to exploit. The no-tree form ties recursive descent on
  powchain, towerchain and sumchain and is 5–15 % behind it on the corpus
  and nestchain.

## Scoreboard

### Tree-building form `multipass-reverse-fold` vs the best classic tree builder

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+8 % vs `ast-arena`) | loses (-4 % vs `ast-arena`) | tie (-1…0 % vs `ast-pratt`) | loses (1.2× slower than `ast-rd`) |
| random corpus (n=10000) | **best** (+8 % vs `ast-arena`) | loses (-3 % vs `ast-arena`) | tie (0…+2 % vs `ast-pratt`) | loses (1.3× slower than `ast-rd`) |
| powchain | tie (-5…0 % vs `ast-arena`) | tie (0…+1 % vs `ast-arena`) | loses (-15…-11 % vs `ast-pratt`) | loses (1.2–1.3× slower than `ast-rd`) |
| towerchain | **best** (+19…+23 % vs `ast-arena`) | **best** (+8…+10 % vs `ast-arena`) | loses (-2…-1 % vs `ast-pratt`) | loses (1.1× slower than `ast-rd`) |
| sumchain | **best** (+6…+24 % vs `ast-arena`) | ahead, narrowly (+3 % vs `ast-arena`) | loses (-4…-3 % vs `ast-pratt`) | loses (1.1–1.2× slower than `ast-rd`) |
| nestchain | ahead, narrowly (+4…+8 % vs `ast-arena`) | **best** (+35…+37 % vs `ast-arena`) | tie (0…+1 % vs `ast-pratt`) | loses (1.2× slower than `ast-pratt`) |

C++ sumchain: `ast-arena` runs at either ~27 or ~33 ns/leaf there, one mode
per run, so +24 % is its slow mode and +6 % the usual margin.

### No-tree form `direct-reverse` vs the best classic no-tree evaluator

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+11 % vs `direct-sy`) | loses (-13…-12 % vs `direct-rd`) | ahead, narrowly (+2…+3 % vs `direct-rd`) | loses (-5 % vs `direct-rd`) |
| random corpus (n=10000) | **best** (+11 % vs `direct-sy`) | loses (-12…-11 % vs `direct-rd`) | ahead, narrowly (+1…+2 % vs `direct-rd`) | loses (-11 % vs `direct-rd`) |
| powchain | **best** (+17…+19 % vs `direct-sy`) | ahead, narrowly (+2 % vs `direct-rd`) | loses (-5…-4 % vs `direct-rd`) | tie † (-9…-7 % vs `direct-rd`) |
| towerchain | **best** (+15…+16 % vs `direct-sy`) | **best** (+12…+13 % vs `direct-rd`) | ahead, narrowly (+4…+6 % vs `direct-rd`) | tie (-5…0 % vs `direct-rd`) |
| sumchain | **best** (+18…+19 % vs `direct-rd`) | **best** (+14 % vs `direct-rd`) | ahead, narrowly (+2 % vs `direct-rd`) | tie † (+1…+4 % vs `direct-rd`) |
| nestchain | ahead, narrowly (+4 % vs `direct-sy`) | **best** (+11 % vs `direct-rd`) | **best** (+11…+12 % vs `direct-sy`) | loses (-15…-14 % vs `direct-rd`) |

† Label over this batch plus the earlier 9V74 batches whose code on both
sides of the comparison is unchanged (see "Earlier batches" below). This
batch's three runs alone would say that Haskell's no-tree form *loses*
powchain and is *ahead, narrowly* on sumchain.

### `multipass-reverse-fold` vs the best of its own top-down family

| input | C++ | Rust | Python | Haskell |
|---|---|---|---|---|
| random corpus (n=1000) | **best** (+39 % vs `direct-mp`) | **best** (+36…+37 % vs `direct-mp`) | **best** (+39…+40 % vs `direct-mp`) | **best** (+34…+35 % vs `multipass`) |
| random corpus (n=10000) | **best** (+40…+41 % vs `direct-mp`) | **best** (+39…+40 % vs `direct-mp`) | **best** (+39…+42 % vs `direct-mp`) | **best** (+42…+43 % vs `multipass`) |
| powchain | **best** (+51…+53 % vs `direct-mp`) | **best** (+34…+35 % vs `direct-mp`) | **best** (+7…+11 % vs `direct-mp`) | **best** (+43…+49 % vs `multipass`) |
| towerchain | **best** (+66…+67 % vs `direct-mp`) | **best** (+18 % vs `direct-mp`) | **best** (+8…+9 % vs `direct-mp`) | **best** (+58…+59 % vs `direct-mp`) |
| sumchain | **best** (+14…+25 % vs the faster of `direct-mp` and `multipass-arena`) | ahead, narrowly (+4 % vs `direct-mp`) | **best** (+7…+8 % vs `direct-mp`) | **best** (+25…+26 % vs `multipass`) |
| nestchain | **best** (+50…+53 % vs `direct-mp`) | **best** (+35…+37 % vs `direct-mp`) | **best** (+43…+44 % vs `direct-mp`) | **best** (+44…+47 % vs `multipass`) |

Sumchain is where the top-down members come closest to the fused form: its
single precedence level gives the split-scan machinery nothing to search, so
they do one trivial pass. The closest cell is Rust, +4 % over `direct-mp`,
which builds no tree while the fused form does; it is +2…+28 % over all eight
9V74 runs and +8…+23 % in the 13 runs on other CPU models. C++
`direct-mp` on sumchain is bimodal — ~30 or ~46 ns/leaf, switching between
sizes and runs with no pattern — so that cell shows the per-run margin over
the faster of `direct-mp` and `multipass-arena`. In one of the 21 runs, on an
EPYC 9V45, C++ `direct-mp` was 9 % ahead of the fused form there; that is
the only family cell in any run where the fused form trails.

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
changed since (`POOL_DEPTH` in `tables.py`). The 2026-12 changes touched
every C++ column, the Rust tree and family columns and the Python family
column, so those use this batch alone. The Python tree and no-tree columns
pool over two batches, the Rust no-tree and the Haskell tree and no-tree
columns over three, and the Haskell family column over all six (eighteen
runs, back to 2026-09-26). Batches run weeks apart have moved labels without
a code change, so a margin that clears a label boundary in only some batches
does not get that label. Cells marked † carry a label that this batch's three
runs alone would not give; the range shown is still this batch's.

**More runs on the same model.** Of the 21 runs dispatched for this batch,
eight landed on the EPYC 9V74. The tables use the first three in dispatch
order, a rule fixed before the results were looked at. With all eight, 70 of
the 72 labels are the same; C++ tree sumchain would read *ahead, narrowly*
(+5…+24 %) instead of *best*, and Python tree towerchain *tie* (−2…0 % in the
eight) instead of *loses*.

**Other CPU models.** The range measures run-to-run spread on *one* CPU
model. GitHub hands out several models, and across them the ratios move by
more than that. On three **EPYC 7763** runs of the same commit, 9 of the 72
labels change.
- Against the fused form (5):
  - C++'s tree form is only narrowly ahead on sumchain (+5…+6 %);
  - Rust's tree form only ties on sumchain (−1…+6 %);
  - Rust's no-tree form loses powchain to `direct-rd` (−6 %);
  - Haskell's no-tree form loses powchain (−9…−6 %) and towerchain
    (−6…−5 %).
- For it (4):
  - C++'s tree form is narrowly ahead on powchain (+2…+3 %);
  - C++'s no-tree form is *best* on nestchain (+6…+21 %);
  - Python's tree form ties on towerchain (−1…0 %);
  - Rust's fused form is *best* of its family on sumchain (+8…+16 %).

The tables here use EPYC 9V74 because the previously published batches ran
on it, and they keep that model for continuity rather than mixing models;
the other models' results are reported here instead of being averaged in.
Treat any cell within ~7 % of the line as environment-dependent.

## What it does *not* claim

- It is not faster than a lexer-free evaluator: `direct-scannerless`, recursive
  descent with the lexer fused into the grammar, beats every strategy on the
  random corpus (median over sizes: C++ by ~13 %, Python ~14 %, Rust ~31 %,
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

*Data: CI bench runs 51084335687, 51084354463, 51085916658 (2026-12-22,
`main` at 7d7d25c, all on AMD EPYC 9V74, the first three of 21 dispatched
that landed on it); pooled per column, as above, with the earlier 9V74
batches 43227113612, 43227138258, 43231342538 (2026-11-12, the fold-only
pass), 43186179671, 43186221304, 43201629859 (2026-11-12, a7f2a16),
42805297064, 42806389267, 42806442518 (2026-11-10, 7b83ad4), 42791921436,
42791964111, 42793955904 (2026-11-10, d2474e2) and 36226353574, 36226831278,
36227295521 (2026-09-26, 921ec7f). EPYC 7763: 51082657590, 51084299338,
51087425960. All 21 runs are archived in
[`bench/results/`](../bench/results/) and the tables are regenerated with
[`bench/tables.py`](../bench/tables.py), command in its README.*
