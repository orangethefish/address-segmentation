# Recovery sweep review — 2026-11-30

This review records the pre-fix sweep. The latest
[positional-bound recovery follow-up](../INVESTIGATION.md#positional-bound-recovery-follow-up--2026-12-01)
reduces candidate-limit exhaustion with stronger necessary edit bounds; its
artifacts are under `reports/recovery-sweep/positional-bounds/`. The preceding
[dense-dictionary recovery follow-up](../INVESTIGATION.md#dense-dictionary-recovery-follow-up--2026-11-30)
adds complete partition retrieval and safe pruning; its separate artifacts are
under `reports/recovery-sweep/dense-retrieval/`. The preceding
[false-positive recovery follow-up](../INVESTIGATION.md#false-positive-recovery-follow-up--2026-11-30)
implements uppercase province-initial evidence and overlapping incomplete-name
abstention under exhaustion. Its validation artifacts are separate, under
`reports/recovery-sweep/false-positive-fix/`; the baseline findings below are
retained for comparison.

The broader sweep supplements the seven fixed investigation probes. It tests
source-label recovery across dictionary entries and records remaining failures
without changing matcher behavior. The harness is `tools/sweep_recovery.py`.

## Method

The public sweep selects all 467 eligible alphabetic labels from the 566-entry
teacher dictionary; 95 street and four ward labels are excluded because they
contain numbers or unsupported punctuation. The scale sweep selects up to five
labels per field and spaced body-name length, using seed 42, from a dictionary
with 23,800 streets, 340 wards and 34 provinces. Sampling is stratified, not
weighted by real address frequency.

Each selected label supplies exact and accent-folded controls, every distinct
within-word adjacent unequal-letter swap, one pair of disjoint swaps where
possible, compact words, joined markers, joined-marker transpositions, and
terminal-tone Telex/VNI encodings where spelling changes. Markers preserve the
canonical administrative type where present. The typing encoder is independent
of the matcher's decoder; it mechanically encodes shapes and terminal tones,
without simulating a full IME or escaping literal digraphs in foreign names.
Numeric names, arbitrary deletions/substitutions,
markerless multi-field inputs, delayed typing keys, alternate tone placement and
real-world noise are not covered by this corpus. Compact probes retain the
canonical accents, so their success does not establish tone-placement equivalence.

Generated inputs retain their source label. A different returned label is a
**source mismatch requiring review**, not independently established wrong-label
ground truth. Source-body collisions, literal alternatives and multiple generated
origins are flagged using dictionary text, never matcher predictions. These flags
do not enumerate every competing fuzzy interpretation. In particular, accentless
inputs cannot distinguish some canonical labels. Two disjoint swaps also exceed
the configured one-edit allowance for short names; their failures are not all
regressions. Name length in reports includes spaces between body words.

Tracing occurs in an untimed pass. Three seeded, shuffled repetitions measure
only `identify()` after matcher construction and trace collection. Timing excludes
construction, serialization, scoring and file I/O. Construction is recorded
separately. These measurements describe a reused matcher and do not replace the
fresh-process CLI benchmark. Every timed prediction must equal the untimed trace
prediction. Budget counts are per unique probe, not multiplied by repetitions.

`probes.jsonl` stores the generated input corpus. `report.json` stores all
predictions, source-label outcomes, unexpected fields, stage presence, rejection
reasons, operation counts and exhaustion flags, plus summaries by field, input
kind, length, kind/length and collision flag. Reports include dictionary, probe,
matcher-source and harness hashes, configuration and platform metadata.

## Public-dictionary findings

The 6,724 probes recovered the source field 6,462 times, abstained 261 times and
returned one different source-field label. Four additional probes emitted an
unexpected province while abstaining on their intended ward. No operation budget
was exhausted.

| Input kind | Probes | Source recovered | Other label | Abstained |
| --- | ---: | ---: | ---: | ---: |
| Exact control | 467 | 467 | 0 | 0 |
| Folded control | 467 | 461 | 0 | 6 |
| One adjacent transposition | 3,025 | 2,944 | 0 | 81 |
| Two disjoint transpositions | 466 | 311 | 1 | 154 |
| Compact | 465 | 465 | 0 | 0 |
| Joined marker | 467 | 466 | 0 | 1 |
| Joined marker + transposition | 467 | 453 | 0 | 14 |
| Telex | 450 | 447 | 0 | 3 |
| VNI | 450 | 448 | 0 | 2 |

The 81 single-transposition abstentions divide into 51 cases with the target
verified but not selected and 30 with no retrieved target. Of the 51 selection
cases, 48 involve known accent-folded source collisions; three others are
ambiguous (`na giang`, `phu avn`, `phu atn`). This does not justify relaxing
abstention generally. For two-transposition bodies of length at least nine,
310/318 source labels recover; most short-name two-swap failures are outside the
configured edit allowance.

Confirmed follow-ups:

1. **Province initials can still consume lowercase fragments.** `Thành phố na
   giagn` returns `Nghệ An` through the `na` initials candidate while the intended
   `An Giang` fails its short-name edit limit. `Phường hpu na`, `Phường atn na`,
   `Phường uhong na` and `Phường rtung na` also emit `Nghệ An`. The immediate
   cross-field marker guard does not cover a later token within the ward span.
2. **Embedded markers interrupt recovery.** Single swaps in names such as
   `Phượng Hoàng`, `An Dương Vương`, `Phố Hiến` and `Ngõ Nam Trung Đường Trần
   Hưng Đạo` can lose the target before verification. Accent folding makes
   ordinary name words resemble administrative markers.
3. **Short typing forms remain unsupported.** `Thành phố huees` and `Thành phố
   hue61` fail for `Huế`, consistent with the documented short-name gate.
4. **Joined-marker and literal/typing ambiguities remain.** `PHương An` fails
   for `Hương An`: its first folded token is `phuong`, so the marker-word guard
   blocks the `P` + `Hương` split. `Phường muwowngf toong` fails for `Mường
   Toong`: decoding treats the literal `oo` in `Toong` as a shape key. The latter
   is a mixed literal/typing probe, not proof of complete IME encoding support.

## Scale findings and timing

The scale run sampled 196 labels (126 street, 47 ward, 23 province) from 23,669
eligible labels and generated 3,476 probes. It recovered 1,684 source labels,
returned 248 different labels and abstained 1,544 times. There were no unexpected
other-field assignments. These are diagnostic source outcomes, not accuracy on
real addresses.

| Input kind | Probes | Source recovered | Other label | Abstained | Budget exhausted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exact control | 196 | 169 | 27 | 0 | 0 |
| Folded control | 196 | 158 | 24 | 14 | 0 |
| One adjacent transposition | 1,925 | 637 | 168 | 1,120 | 1,173 |
| Two disjoint transpositions | 196 | 74 | 1 | 121 | 73 |
| Compact | 195 | 113 | 0 | 82 | 36 |
| Joined marker | 196 | 170 | 26 | 0 | 0 |
| Joined marker + transposition | 196 | 106 | 2 | 88 | 79 |
| Telex | 188 | 125 | 0 | 63 | 34 |
| VNI | 188 | 132 | 0 | 56 | 0 |

**1,395 probes (40.1%) exhausted a budget:** 1,211 hit the candidate limit and
819 hit the posting limit, with overlap. Of these, 1,310 abstained and 85 returned
a different label. Exhaustion affects 1,387 street and eight ward probes. It
also affects compact and Telex inputs, so the problem extends beyond fuzzy-only
recall. VNI digits skip fuzzy traversal, consistent with its much lower measured
mean latency (0.26 ms) and zero exhaustion here.

The synthetic dictionary contains deliberate canonical aliases. Of the 248
different-label outcomes, 95 have the same folded catalog body as the source
(for example, `Nguyễn Thu An` versus `Đường Nguyễn Thu An`). Collision flags are
incomplete across marker types and alternative prefix spellings; even unflagged
cases must not be treated as independently unambiguous ground truth.

However, exhausted searches also leave incomplete names selected. For example,
`Đường pho nguyen hung huy anm`, derived from `Phố Nguyễn Hùng Huy Nam`, returns
`Phố Nguyễn Hùng Huy` without retrieving the longer target. None of the 85
different-label results under exhaustion has the same folded catalog body as
its source. This warrants a focused review of suspicious-prefix abstention and
embedded-marker span extraction, rather than assuming exhaustion always returns
null safely.

An additional diagnostic selected the first exhausted probe without a known
collision in each field/input-kind group: seven probes total. With posting,
candidate and verification limits increased to 120,000, 4,096 and 32,768,
respectively, all seven stopped exhausting; six recovered their source label
and one returned a different street spelling/prefix. This supports budget
pressure as a cause without establishing that larger defaults are the right
fix. The selected cases, configuration and results are retained in
`reports/recovery-sweep/scale/budget-review.json`.

| Warm identify timing | Public sweep | Scale sample |
| --- | ---: | ---: |
| Measured calls | 20,172 | 10,428 |
| Mean | 0.859 ms | 52.604 ms |
| Median | 0.685 ms | 21.665 ms |
| p95 | 2.021 ms | 148.046 ms |
| p99 | 3.060 ms | 159.802 ms |
| Maximum observed | 18.390 ms | 478.885 ms |
| Construction, measured separately once | 6.828 ms | 475.131 ms |

Environment: CPython 3.14.4, Linux x86_64. These are observed local timings on
different corpora, not a controlled estimate of scaling for identical addresses
or a guaranteed latency bound. Scale names of lengths 23–31 averaged roughly
101–116 ms per call. The seven fixed anchor probes therefore do not establish
general scale recall or latency.

## Revised implementation order

1. Close the false-positive gaps: province initials consuming lowercase fragments
   and incomplete exact prefixes surviving exhausted recovery. Preserve valid
   initials and independently supported fields with paired positive/negative tests.
2. Improve dense-dictionary recovery with safe candidate pruning and reusable
   form data. Preserve hard budgets and ambiguity semantics; measure compact and
   typing paths as well as fuzzy paths. Raising budgets alone is not a solution.
3. Make marker interpretation aware of names and component boundaries, including
   embedded marker words and the `P` + `Hương` collision. Then expand punctuation,
   alley/building prefixes and marker formats.
4. Address tone equivalence, short typing forms and mixed literal/typing words;
   follow with richer abbreviations and markerless multi-field segmentation.

## Reproduction and validation

Run timing commands sequentially to avoid competing benchmark workloads:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/public --repetitions 3
python3 -m benchmarks.generate --output-dir reports/recovery-sweep/scale-data --seed 42
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/scale --per-bucket 5 --repetitions 3
python3 -m unittest discover -s tests -q
python3 -m tools.evaluate_teacher_v2 --output reports/recovery-sweep/teacher-baseline.json
```

Validation: 187 tests pass, including six harness tests covering independent
typing encodings, mutation coverage, deterministic sampling, collision flags,
outcome/budget accounting and report provenance. The original teacher addresses
remain 600/600 fields with zero exceptions. The matcher and generated submission
were not changed for this diagnostic work.
