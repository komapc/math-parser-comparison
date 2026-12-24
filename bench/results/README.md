# Archived benchmark outputs

GitHub deletes workflow artifacts after 90 days, so every CI run that the
docs cite is copied here verbatim from its `benchmark-results` artifact
(`gh run download <id> -R komapc/math-parser-comparison`). One directory per
run id; the files are the unmodified outputs of `.github/workflows/bench.yml`.

| runs | date | commit | used for |
|---|---|---|---|
| 51579469133, 51579501025, 51579512725 | 2026-12-24 | 1ae7778 | every published table (EPYC 9V74): the only three of 12 dispatched runs that landed on it |
| 51579488946, 51579508894 (EPYC 7763), 51579472904, 51579476940, 51579493097 (Xeon 8573C), 51579480938, 51579504659 (Xeon 6975P-C), 51579485048, 51579496978 (EPYC 9V45) | 2026-12-24 | 1ae7778 | the other nine; the "Other CPU models" table in FINDINGS and the "all 12 runs" statements |
| 51084335687, 51084354463, 51085916658 | 2026-12-22 | 7d7d25c | the previous published tables; `--prior` batch (EPYC 9V74): the first three of 21 dispatched runs that landed on it |
| 51085960085, 51085979796, 51087367821, 51087406389, 51088971982 | 2026-12-22 | 7d7d25c | the other five EPYC 9V74 runs of that batch |
| 51082657590, 51084299338, 51087425960 | 2026-12-22 | 7d7d25c | the same commit on EPYC 7763 |
| 51082641531, 51082675630, 51088930254 | 2026-12-22 | 7d7d25c | the same commit on EPYC 9V45; the first has the one family cell the fused form loses |
| 51082692735, 51085937151, 51087385378, 51088952319 (6975P-C), 51084316751 (6973P-C), 51078323715 (8370C), 51088992297 (8573C) | 2026-12-22 | 7d7d25c | the same commit on Xeons; used for the statements about all 21 runs of that batch |
| 43227113612, 43227138258, 43231342538 | 2026-11-12 | fold-only pass | after the fold-only tuning pass ([TUNING.md](../TUNING.md)); `--prior` batch (EPYC 9V74) |
| 43227145326, 43227152139, 43231354248 | 2026-11-12 | fold-only pass | the same commit on EPYC 7763 |
| 43186179671, 43186221304, 43201629859 | 2026-11-12 | a7f2a16 | after the same-rules tuning pass; `--prior` batch (EPYC 9V74) |
| 43186189949, 43186200491, 43201661232 | 2026-11-12 | a7f2a16 | the same commit on EPYC 7763 |
| 43186170714, 43186210593, 43201619944 | 2026-11-12 | a7f2a16 | the same commit on Xeon Platinum 8573C |
| 42805297064, 42806389267, 42806442518 | 2026-11-10 | 7b83ad4 | `--prior` batch (EPYC 9V74) for tables up to 2026-12-22 |
| 42805321027, 42805332588, 42806415065 | 2026-11-10 | 7b83ad4 | the same commit on EPYC 7763 |
| 42791921436, 42791964111, 42793955904 | 2026-11-10 | d2474e2 | `--prior` batch (EPYC 9V74) for tables up to 2026-12-22 |
| 36226353574, 36226831278, 36227295521 | 2026-09-26 | 921ec7f | `--prior` batch (EPYC 9V74) for tables up to 2026-12-22 |
| 36163486136, 36163570591, 36163577544 | 2026-09-25 | 3064d0f | earlier batch, cited in FINDINGS |
| 34136843367, 34137622680, 34138407724 | 2026-09-07 | 5674fb5 | cited in FINDINGS (predate `env.txt`) |

The 2026-12-24 runs were dispatched on the branch head d09a02b, before the
squash-merge; its tree is identical to 1ae7778.

Regenerate the published tables (priors newest first — the order matters):

```bash
R=bench/results
python3 bench/tables.py $R/51579469133 $R/51579501025 $R/51579512725 \
    --prior $R/51084335687 $R/51084354463 $R/51085916658 \
    --prior $R/43227113612 $R/43227138258 $R/43231342538 \
    --prior $R/43186179671 $R/43186221304 $R/43201629859
```

The `--prior` batches ran on the same CPU model. A label is pooled over
the newest *k* of them, where *k* (`POOL_DEPTH` in `tables.py`, per
language and column) is how far back the code on both sides of the
comparison stayed unchanged. Between 921ec7f and 7b83ad4 the code changed
only in the top-down family (C++ `multipass`, `multipass-arena`,
`multipass-bfs`; Rust's whole family including `direct-mp`, plus its
`tokenize_into` lexer entry point), the Haskell `multipass-reverse` error
path, the Haskell lexer's long-exponent path, and tests. Between 7b83ad4
and a7f2a16 the same-rules tuning pass changed both sides of every Python
column and the Rust and Haskell classics. The fold-only pass after a7f2a16
changed only the Python fold. The 2026-12 changes after it (#40–#42)
touched the C++ fold, tree and direct, the arena evaluation in C++ and Rust,
and the Rust and Python top-down parsers; in the Haskell library only an
error message changed. Since then (#44, #45) only C++ `direct-rd` and the Haskell
tree fold changed. No column reaches further back than a7f2a16, so the older
batches are no longer passed. So:

| column | C++ | Rust | Python | Haskell |
|---|--:|--:|--:|--:|
| tree | 1 | 1 | 2 | 0 |
| no tree | 0 | 3 | 2 | 3 |
| family | 1 | 1 | 1 | 0 |

Ranges and every other number come from the main batch. Labels that the
main batch alone would have given differently are marked †. The family table
uses the `perrun` rule (the fastest rival of each run), because the bimodal
C++ `direct-mp` makes the per-rival range misleading (see the one-pager's
note).

For the model-dependence note, run the same script on another model's
directories alone and compare labels.

**Known bias in the archived C++ nestchain columns.** Until 2026-12
`adversarial_bench` cross-checked m=8192 on the same evaluator instances it
then timed. The top-down family clears one buffer per depth it has ever seen
on every eval, so its m=512 and m=2048 nestchain cells read too slow in every
run archived here from before 2026-12-22 (~1.7–2.5× at m=512 in a local A/B; other strategies did not
move). The published tables use m=8192, which is not affected.
