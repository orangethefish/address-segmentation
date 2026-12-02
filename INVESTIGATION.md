# Codebase & Test-Coverage Investigation

Sections are newest first. The original audit and its “Not Yet Implemented”
recommendations at the end are historical; subsequent follow-ups completed many
of those items. Use the newest remaining-priority list for current work.

## Exact canonical street-label precedence — 2026-12-02

A shared street body exposed a label error: with both `Đường Hòa Bình` and
`Phố Hòa Bình` in the dictionary, the exact input `Phố Hòa Bình` returned
`Đường Hòa Bình`. The latter's marker-plus-body score (115) exceeded the
former's literal full-label score (100). Selection now suppresses that
same-span, same-field body interpretation when an exact full canonical spelling
is present. It preserves joined-marker ambiguity, where `PBình` can still mean
the literal label or `P` + `Bình`.

All **205 tests pass**. Both recovery sweeps have identical predictions to the
candidate-budget baseline: **6,462/6,724** public and **2,186/3,476** scale
source recoveries, with no prior source recoveries lost. Reports are under
`reports/recovery-sweep/alias-precedence/`. General `Đường`/`Phố` alias policy
for bare or misspelled bodies remains unresolved; indexing every `Phố` label as
a generic prefix caused multiple scale regressions and was not retained.

## Shared candidate-budget allocation — 2026-12-02

The partition-selection snapshot was revalidated (204 tests) and committed as
`c0f2793` before this follow-up. The newest scale report's 29 candidate-limit
hits were dense fuzzy spans: 28 had 33–56 admissible forms, while the matcher
reserved half of the 64-candidate budget for typing recovery. Fuzzy recovery
now receives seven eighths of the configured cap (56 by default), leaving eight
slots for compact, Telex and VNI hypotheses. Explicit smaller budgets remain
bounded. The standalone submission and notebook were rebuilt.

- All **204 tests pass**; teacher evaluation remains **600/600 fields**, zero
  exceptions. Targeted scale regressions cover three new source recoveries and
  formerly truncated dense spans.
- The **public sweep is unchanged** across 6,724 probes: 6,462 source
  recoveries, zero other-label returns and zero exhausted searches.
- The **scale sweep** preserves all 2,176 previous source recoveries and gains
  10, reaching **2,186/3,476**. Candidate-limit hits fall **29 → 1**; the four
  posting-limit hits remain. Exhausted searches fall **33 → 5**. Mean posting
  visits stay at 1,193.2, while mean verifications rise **2.81 → 2.83**.
- Eleven scale predictions change, all from abstention: ten recover the source
  label, and one returns the same body under a `Đường` label rather than the
  source's `Phố` label. This is a source-recovery diagnostic, not labelled
  accuracy. There are no unexpected other-field assignments. The remaining
  candidate-limit hit has 72 admissible forms, more than the configured cap.
- Each of the four posting-limit probes has two plausible nested street spans.
  Evaluated separately, both spans finish under the posting cap; together they
  need 12,408–13,568 visits. The `Phố ...` and marker-stripped body interpretations
  have tied best scores (two probes also tie between `Thanh` and `Thành`). A
  larger posting budget would still leave these probes ambiguous under the
  current scoring policy.
- The sole remaining candidate-limit probe (`Đường nguyen thanh taun bac`)
  was also rerun with 128 and 256 candidate slots. It no longer exhausted the
  budget, but two labels (`Nguyễn Thanh Tuấn Bắc` and `Nguyễn Thành Tuấn Bắc`)
  tied at the best score, so selection still abstained. All five remaining
  limit hits therefore reflect unresolved interpretations rather than hidden
  recoveries in this sampled corpus.

Reports are under `reports/recovery-sweep/candidate-budget/`. Remaining work is
the **one candidate-limit hit**, **four posting-limit hits**, general embedded
marker interpretation and canonical `Đường`/`Phố` alias policy. Raising fixed
budgets alone does not resolve label ambiguity or define the alias policy.

## Length-aware partition selection — 2026-12-02

The preceding character-count-aware footprint work was reviewed, revalidated
(202 tests and 600/600 teacher fields), and committed as `266107a` before this
follow-up.

The next fix addresses posting pressure. Retrieval previously visited all
`2r+1` partition blocks, even when a length difference forced edits that could
not damage two blocks.

- Let `d = abs(query_length - target_length)`. At least `d` edits must be
  insertions/deletions, each damaging at most one target block. Other OSA edits
  damage at most two, so at most `2r-d` blocks can be damaged. Any `2r-d+1`
  blocks therefore contain an intact block. Retrieval chooses that many blocks
  with the fewest postings **per field**, including empty blocks in the choice,
  and retains all affordable shifts of every selected block.
- The length-bucket fallback is chosen after block selection. Every visited
  posting, including duplicates, still counts. Selection reads posting lengths
  without materializing prepared forms or entries. Existing index data remains
  compatible (`ASIDX003`); generated standalone source and notebook were rebuilt.
- Four deterministic fixtures each contain 256 decoys and a source differing
  by one or two insertions/deletions. Previously all four exhausted a ten-visit
  budget and abstained; now they recover with 2–4 posting visits. Tests preserve
  genuine ambiguity, dictionary-order invariance and all hard operation limits.
- Exhaustive repeated-character and mixed-edit oracle checks now also validate
  the selected traversal. Multi-field, empty-block and lazy prepared-index checks
  cover the selection details. Full OSA verification, scoring, tone checks,
  candidate limits and exhaustion abstention remain unchanged.
- Two scale tests that previously expected default-budget exhaustion now recover
  the full names `Phố Nguyễn Hùng Huy Nam` and `Phố Nguyễn Ngọc Đạt Bắc`.
  Their incomplete-prefix abstention checks remain under an explicit 100-posting
  budget. Two additional regressions cover joined markers and a longer name.

### Validation and measured outcomes

- **204 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  An additional **110 scale probes**, including all 78 new source recoveries,
  have identical predictions in the exported submission and identical full
  traces across source, prepared and bundled prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**, with **6,462 source
  recoveries**, zero other-label returns, zero unexpected fields and no exhaustion.
  Mean posting visits fall **21.0 → 11.3**.
- **Scale sweep:** all **2,098 previous source recoveries are preserved**, with
  **78 additional recoveries**, for **2,176/3,476**. Posting-limit hits fall
  **171 → 4**; exhausted searches fall **192 → 33**. Candidate-limit hits remain
  **29**. Mean posting visits fall **2,875.9 → 1,193.2**, with no probe visiting
  more postings in either corpus. Mean verifications rise **2.73 → 2.81** as
  previously truncated searches can finish.
- Exactly **126 scale predictions change**, all from abstention: 78 become source
  recoveries and 48 become alternative-label returns. Twenty-nine alternatives
  share the folded catalog body; nineteen differ only by `Đường` / `Phố` aliases
  after folding. No alternative-label returns occur under exhaustion, and there
  are no unexpected other-field assignments. These are source-recovery
  diagnostics, not independently labelled accuracy; canonical alias policy
  remains unresolved.
- Warm identify mean/p95 were **18.5/57.0 ms** on scale and **0.370/0.654 ms** on
  public, each with one timing repetition. These are separate local observations,
  not a controlled latency improvement claim (preceding scale: **21.3/63.9 ms**).

Artifacts, matching probe hashes and case-level comparisons are under
`reports/recovery-sweep/partition-selection/`. Reproduce with:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/partition-selection/public --repetitions 1
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/partition-selection/scale --per-bucket 5 --repetitions 1
```

Remaining priorities are **29 candidate-limit hits**, **4 posting-limit hits**,
general embedded-marker interpretation and canonical alias policy.

## Character-count-aware edit footprints — 2026-12-02

The preceding gram-displacement work was reviewed, revalidated (200 tests and
600/600 teacher fields), and committed as `5e90a92` before this follow-up.

The next fix further reduces dense-shortlist pressure. The positional filter
previously gave every edit not required by the length difference a swap-sized
damage region, even when character counts required substitutions or indels.

- Let `c = max(query_length, target_length) - common_character_count`, with
  common characters counted by multiplicity. At least `c` edits must change
  character counts, so at most `radius - c` edits can be swaps. After allocating
  the length-required indels, the filter gives the remaining required changes
  substitution-sized footprints, instead of the larger swap footprints.
- For gram size `s`, substitutions/deletions affect at most `s` consecutive
  starts, insertions `s-1`, and swaps `s+1`. Balanced insertion/deletion pairs
  remain covered: neither footprint exceeds a substitution's. Both footprint
  orders are checked for the supported radius of at most two. The same rule
  applies to characters and trigrams; it is a necessary condition only.
- In a deterministic regression with 232 three-edit decoys, the old filter
  admitted 104 decoys and exhausted the shortlist after 32 verifications.
  The new filter admits 14 decoys, which full OSA rejects, and recovers the
  one-edit source in 15 verifications. Both versions visit 233 postings.
- Tests cover every two-edit operation combination in both directions,
  exhaustive repeated-character pairs, mixed-edit oracle comparisons, genuine
  ambiguity, dictionary ordering and all hard operation limits. Four new scale
  regression cases cover ordinary/joined markers and longer names. Full OSA,
  scoring, tone checks, ambiguity rules and budgets are unchanged. Index data
  remains `ASIDX003`; the standalone source and notebook were regenerated.

### Validation and measured outcomes

- **202 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  An additional **77 scale probes**, including all 40 new source recoveries,
  have identical predictions in the exported submission and identical full
  traces across source, prepared and bundled prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**, with **6,462 source
  recoveries**, zero other-label returns, zero unexpected fields and no exhaustion.
- **Scale sweep:** all **2,058 previous source recoveries are preserved**, with
  **40 additional recoveries**, for **2,098/3,476**. Candidate-limit hits fall
  **183 → 29**; exhausted searches fall **315 → 192**. Posting-limit hits remain
  **171**, and posting visits are identical for every probe. Mean verifications
  fall **4.24 → 2.73**.
- Exactly **85 scale predictions change**, all from abstention: 40 become source
  recoveries and 45 become alternative-label returns. Twenty-five alternatives
  share the folded catalog body; twenty differ only by `Đường` / `Phố` aliases
  after folding. No alternative-label returns occur under exhaustion, and there
  are no unexpected other-field assignments. These remain source-recovery
  diagnostics, not independently labelled accuracy; canonical alias policy is
  unresolved.
- Warm identify mean/p95 were **21.3/63.9 ms** on scale and **0.362/0.644 ms** on
  public, each with one timing repetition. These are separate local observations,
  not evidence of a latency improvement (preceding scale run: **21.9/64.2 ms**).

Artifacts, matching probe hashes and case-level comparisons are under
`reports/recovery-sweep/edit-footprints/`. Reproduce with:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/edit-footprints/public --repetitions 1
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/edit-footprints/scale --per-bucket 5 --repetitions 1
```

Remaining priorities are **171 posting-limit hits**, **29 candidate-limit hits**
(overlapping), general embedded-marker interpretation and canonical alias policy.

## Length-aware gram displacement follow-up — 2026-12-02

The preceding partition-displacement work was validated again (199 tests and
600/600 teacher fields) and committed as `68b1830` before this follow-up.

The next fix applies the same necessary displacement condition to the positional
character/trigram filter. Previously, that filter searched every gram within
`±radius` even when the prefix and suffix could not both fit the edit budget.
An impossible occurrence could therefore conceal a damaged region and allow a
three-edit name to occupy the bounded shortlist.

- An untouched gram must now occur at shift `d` satisfying
  `abs(d) + abs(delta - d) <= radius`, where `delta` is query length minus target
  length. Other grams count as missing and must fit the existing edit-footprint
  bound. This applies to characters and trigrams, including repeated occurrences.
- A regression with 242 three-edit decoys previously admitted 142 of them and
  exhausted the shortlist. The default matcher abstained after 32 verifications.
  It now rejects all decoys and recovers the one-edit source with one verification;
  both versions visit the same 243 postings. Ordering, genuine ambiguity and
  posting/verification/candidate exhaustion controls remain covered.
- Existing exhaustive repeated-character and mixed-edit oracle tests still pass.
  Full OSA verification, scoring, ambiguity rules, tone checks and all hard
  operation budgets are unchanged. No index data changes are needed (`ASIDX003`).
  The standalone source and notebook were regenerated.


### Validation and measured outcomes

- **200 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  Four new scale regression probes cover ordinary and joined markers, a two-swap
  input, and a longer name. An additional **67 scale probes**, including all
  27 new source recoveries, have identical predictions in the exported submission
  and identical full traces across source, prepared and bundled prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**, with **6,462 source
  recoveries**, zero other-label returns, zero unexpected fields and no exhaustion.
- **Scale sweep:** all **2,031 previous source recoveries are preserved**, with
  **27 additional recoveries**, for **2,058/3,476**. Candidate-limit hits fall
  **268 → 183**; exhausted searches fall **388 → 315**. Posting-limit hits remain
  **171**, and posting visits are identical for every probe. Mean verifications
  fall **4.68 → 4.24**.
- Exactly **63 scale predictions change**, all from abstention: 27 become source
  recoveries and 36 become alternative-label returns. Thirty alternatives share
  the folded catalog body; six differ only by `Đường` / `Phố` aliases after
  folding. There are no other-label returns under exhaustion and no unexpected
  other-field assignments. These are source-recovery diagnostics, not independently
  labelled accuracy; canonical alias selection remains unresolved.
- Warm identify mean/p95 were **21.9/64.2 ms** on scale and **0.348/0.616 ms** on
  public, each with one timing repetition. These are separate local observations,
  not evidence of a latency improvement (preceding scale run: **20.2/60.7 ms**).

Artifacts, matching probe hashes and case-level comparisons are under
`reports/recovery-sweep/gram-displacement/`. Reproduce with:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/gram-displacement/public --repetitions 1
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/gram-displacement/scale --per-bucket 5 --repetitions 1
```

Remaining priorities are the **183 candidate-limit hits**, **171 posting-limit
hits**, general embedded-marker interpretation and canonical alias policy.

## Length-aware partition displacement follow-up — 2026-12-01

Implemented the next posting-pressure fix after the positional-bound work below.
Partition retrieval previously searched every intact block within `±radius` of
its original position, including shifts that could not fit the total edit budget.

- Retrieval now uses the necessary condition `abs(d) + abs(delta - d) <= radius`,
  where `d` is a block's displacement and `delta` is query length minus target
  length. The prefix and suffix require those respective numbers of indels.
  For equal-length strings, one edit allows only shift zero; two edits allow
  shifts -1, 0 and 1. Substitutions and swaps do not change either length.
- The intact-block guarantee remains: at most two blocks per OSA edit can be
  damaged, so at least one of `2k+1` blocks remains searchable. Posting visits
  still count individually; verification, scoring, ambiguity rules and all hard
  budgets are unchanged. Prepared index schema remains `ASIDX003`.
- A 256-decoy regression previously exhausted a 10-posting budget and abstained;
  it now recovers the source in two visits. Tests retain ambiguity, ordering and
  one-posting exhaustion controls, check partition recall against the unbounded
  OSA oracle for repeated characters and mixed edits, and add two scale probes
  with joined markers. The standalone source and notebook were regenerated.

### Validation and measured outcomes

- **199 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  An additional **53 scale probes**, including all 13 new source recoveries,
  have identical predictions in the exported submission and identical full
  traces across source, prepared and bundled prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**, with **6,462 source
  recoveries**, zero other-label returns, zero unexpected fields and no exhaustion.
  Mean posting visits fall **27.0 → 21.0**.
- **Scale sweep:** all **2,018 previous source recoveries are preserved**, with
  **13 additional recoveries**, for **2,031/3,476**. Posting-limit hits fall
  **194 → 171**; exhausted searches fall **406 → 388**. Mean posting visits fall
  **3,052.0 → 2,875.9**. Candidate-limit hits rise **266 → 268** because two
  already posting-exhausted searches now reach enough forms to also hit that cap;
  both still abstain.
- Exactly **17 scale predictions change**, all from abstention: 13 become source
  recoveries and four become alternative-label returns. Two alternatives have
  the same folded catalog body and two differ only by `Đường` / `Phố` aliases
  after folding. No alternative-label returns occur under exhaustion, and there
  are no unexpected other-field assignments. These remain source-recovery
  diagnostics, not independently labelled accuracy; alias policy is unresolved.
- Warm identify mean/p95 were **20.2/60.7 ms** on scale and **0.369/0.670 ms** on
  public, each with one timing repetition. These are local observations from
  separate runs, not a controlled latency improvement claim.

Artifacts, matching probe hashes and case-level comparisons are under
`reports/recovery-sweep/displacement-bounds/`. Reproduce with:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/displacement-bounds/public --repetitions 1
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/displacement-bounds/scale --per-bucket 5 --repetitions 1
```

Remaining priorities are the **268 candidate-limit hits**, **171 posting-limit
hits**, general embedded-marker interpretation and canonical alias policy.

## Positional-bound recovery follow-up — 2026-12-01

Implemented the next dense-shortlist fix after the partition-retrieval work below.
The previous pruning counted missing trigrams without considering how far apart
they occurred. Several separated damaged regions could pass that bound even when
they required more than two edits, filling the shortlist with impossible names.

- Retrieval now checks whether missing target trigrams and characters can fit
  inside the regions affected by the supported one or two OSA edits. A swap can
  disrupt at most four consecutive trigram starts, a deletion three, and an
  insertion two. Required insertions/deletions from the length difference further
  constrain those regions. The analogous character bound catches displaced
  letters that the trigram bound alone cannot reject.
- These are necessary conditions only. Full OSA verification, scoring, ambiguity
  handling, tone checks and all operation limits remain unchanged. Every posting
  visit is still counted, and exhausted searches still abstain. The bounds reuse
  existing form metadata; the prepared index schema remains `ASIDX003`.
- Regression tests cover formerly admissible three-edit neighbours, exhaustive
  repeated-character pairs at both radii, mixed edit operations, a dense fixture
  with more than 64 impossible neighbours, genuine ambiguity, ordering, and hard
  budgets. Five new scale recovery cases cover ordinary, joined and embedded
  marker inputs. The standalone source and notebook were regenerated.

### Validation and measured outcomes

- **198 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  An additional **117 scale probes**, including all 77 new recoveries, have
  identical predictions across the package and exported submission, and identical
  full traces across source, prepared and bundled prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**: **6,462 source
  recoveries**, zero other-label returns, zero unexpected fields and zero
  exhausted searches.
- **Scale sweep:** all **1,941 previous source recoveries are preserved**, with
  **77 additional recoveries**, for **2,018/3,476**. Exhausted searches fall
  **658 → 406**. Candidate-limit hits fall **548 → 266**; posting-limit hits
  remain **194**, with overlap between the flags. Posting counts are unchanged.
- Exactly **206 scale predictions change**, all from abstention: 77 become source
  recoveries and 129 become alternative-label returns. Those alternatives have
  either the same folded catalog body (90) or the same spelling after removing
  `Đường` / `Phố` street aliases (39). There are zero alternative-label returns
  under exhaustion and zero unexpected other-field assignments. Canonical alias
  selection remains unresolved; these are source-recovery diagnostics, not
  independently labelled accuracy.
- The additional pruning has a CPU cost. Warm identify mean/p95 were
  **23.4/72.3 ms** on the scale corpus and **0.389/0.768 ms** on the public corpus
  with one timing repetition. The preceding runs recorded **21.4/64.3 ms** and
  **0.327/0.599 ms**, respectively, over three repetitions. These are separate
  local observations; this follow-up makes no latency improvement claim.

Artifacts, matching probe hashes and case-level comparisons are under
`reports/recovery-sweep/positional-bounds/`. Reproduce the sweeps with:

```sh
python3 -m tools.sweep_recovery --teacher-dir teacher-info/v2_2_level_address --output-dir reports/recovery-sweep/positional-bounds/public --repetitions 1
python3 -m tools.sweep_recovery --dictionary reports/recovery-sweep/scale-data/dictionary.json --output-dir reports/recovery-sweep/positional-bounds/scale --per-bucket 5 --repetitions 1
```

Remaining priorities are the **266 candidate-limit hits**, **194 posting-limit
hits**, general embedded-marker interpretation and canonical alias policy.
Broader format and typing extensions from the original audit remain open.

## Dense-dictionary recovery follow-up — 2026-11-30

Implemented the next priority after the false-positive follow-up: reduce dense
retrieval work without increasing operation budgets or relaxing ambiguity rules.

- Each folded target form now has reusable character counts and indexed blocks
  for the supported one- and two-edit radii. Splitting a target into `2k+1`
  blocks guarantees that at least one remains intact after `k` OSA edits, even
  when a transposition crosses a block boundary. Retrieval searches each block
  within its possible displacement instead of sampling arbitrary trigrams.
- For each target length, retrieval chooses the smaller complete traversal:
  matching block postings or the original length bucket. This avoids regressions
  when common blocks repeatedly retrieve the same forms. Every posting visit,
  including duplicate form IDs, still counts against the existing budget.
- Character-count and positional-trigram lower bounds safely reject impossible
  forms before the candidate cap. Full thresholded OSA verification, scoring,
  tone checks, candidate limits and exhaustion abstention remain in place.
- A narrow span correction retains the literal spelling of an incomplete known
  name beginning with a marker word, such as `Phố Nguyễn Hùng Huy`. Otherwise,
  faster pruning could finish a marker-stripped search and leave that shorter
  name selected. This does not resolve general embedded-marker interpretation.
- Prepared dictionaries store the same blocks and counts. Sized lazy posting
  lists allow traversal selection without materializing forms or entries.
  The index format is now `ASIDX003`; existing prepared bundles must be rebuilt.

Regression tests compare retrieval and pruning with the unbounded OSA reference
across edit operations, boundary-crossing swaps, repeated characters, short-name
limits and mixed edits. They also cover source/prepared/standalone parity, lazy
posting sizes, old-index rejection, ambiguity, dictionary ordering, hard budgets,
and the six broad-sweep probes that previously needed increased limits.

### Validation and measured outcomes

- **195 tests pass**; teacher data remains **600/600 fields**, zero exceptions.
  The generated standalone source and notebook were rebuilt. An additional
  **18 scale probes** have identical predictions across the package and exported
  submission, and identical full traces across source, prepared and bundled
  prepared runtimes.
- **Public sweep:** all **6,724 predictions are unchanged**, including **6,462
  source recoveries**, zero other-label returns, zero unexpected fields and zero
  exhausted searches.
- **Scale sweep:** all **1,684 previous source recoveries are preserved**; **257
  additional sources recover**, bringing the total to **1,941/3,476**. Exhausted
  searches fall **1,395 → 658**, with zero other-label returns under exhaustion
  and zero unexpected other-field assignments.
- There are **587 changed scale predictions**: 241 abstentions become source
  recoveries, 16 alternative labels become source recoveries, and 330 abstentions
  become alternative-label returns. All 330 new alternatives have either the
  same folded catalog body (110) or the same spelling after removing `Đường` /
  `Phố` street aliases (220). Overall alternative-label returns rise **163 → 477**.
  These are source-recovery diagnostics, not independently labelled accuracy;
  canonical alias selection remains unresolved.
- Warm identify mean/p95 are **21.4/64.3 ms** on the scale corpus and
  **0.327/0.599 ms** on the public corpus, measured over three shuffled repetitions.
  The preceding false-positive-fix runs recorded **50.7/139.3 ms** and
  **0.793/1.818 ms**, respectively, with one repetition. These are separate local
  observations, not a controlled latency guarantee. The additional index has a
  construction cost: the scale build took **837 ms**, versus **509 ms** previously
  (each measured once).

Artifacts and case-level comparisons are under
`reports/recovery-sweep/dense-retrieval/`. The comparison preserves the exact probe
hashes and separates source outcomes, alias categories, budget flags and timings.
Reproduce with the existing sweep commands, substituting this output directory.

Remaining priorities are dense ambiguous shortlists (**548 candidate-limit hits**)
and posting pressure (**194 hits**, overlapping), general embedded-marker span
interpretation, and canonical alias policy. Broader input formats and typing
extensions from the original audit remain open. Operation budgets were not raised.

## False-positive recovery follow-up — 2026-11-30

Implemented the first priority from the broad sweep below:

- Province-initial retrieval now requires uppercase text without vowel accents,
  matching the existing body-initial policy. `na`, `Na`, and `NÁ` no longer stand
  for `Nghệ An`; `NA`, `HN`, `TPHN`, `TP. HCM`, and `ĐN` remain supported.
  This intentionally also rejects lowercase initials after explicit markers
  (`tp. hn`). Literal dictionary names remain case-insensitive.
- Suspicious-name detection now checks overlapping incomplete occurrences, not
  only candidates sharing a recovery span's start. This catches the exact prefix
  in `Đường pho nguyen hung huy anm` even though the embedded `pho` moves the
  recovery span forward. It also catches suffixes such as `Minh Khai` inside
  `Đường Nguyne Thi Minh Khai` when recovery exhausts its budget.
- Independent complete occurrences and fields remain eligible. Regression tests
  cover separated/joined markers, comma/semicolon/newline and marker-only
  boundaries, each operation limit, typing-only span exhaustion, initials
  collisions, and complete occurrences of the same label elsewhere.

Validation: **190 tests pass**, and teacher data remains **600/600 fields with
zero exceptions**. The standalone source and notebook were regenerated.
The repeated public sweep has **6,462/6,724 source recoveries**, **zero other-label
returns**, **zero unexpected fields**, and **zero exhausted searches**. One
previously recovered source (`gnhe na`) had relied on the rejected lowercase
initials; one previously ambiguous source (`na giang`) now recovers. These are
source-recovery diagnostics, not independently labelled accuracy.

The repeated **3,476-probe scale sweep** preserves all **1,684 source recoveries**.
Exactly **85 predictions change**, all from different-label returns under
exhaustion to abstentions. Exhausted different-label returns fall **85 → 0**;
overall different-label returns fall **248 → 163**. The **1,395 exhausted
searches** remain unchanged, confirming that this fixes unsafe partial-name
selection without resolving the underlying retrieval capacity problem.

Artifacts are under `reports/recovery-sweep/false-positive-fix/`. The new sweeps
use one timing repetition for behavioral comparison; no latency improvement is
claimed. Dense-bucket retrieval, embedded-marker interpretation, and broader
input formats remain follow-up work; operation budgets were not raised.

## Broad recovery sweep follow-up — 2026-11-30

The next validation priority is implemented in `tools/sweep_recovery.py`; see
[the recovery sweep review](docs/recovery-sweep.md) for methodology, reproduction,
per-format results and revised implementation priorities. Matcher behavior was
not changed by this follow-up.

- **Public dictionary:** 6,724 generated probes across all 467 eligible alphabetic
  labels; 6,462 source labels recovered, one different source-field label, 261
  abstentions, and four unexpected province assignments. No budget exhaustion.
  All 465 compact probes pass; 2,944/3,025 single-transposition probes recover.
- **Scale dictionary:** 3,476 probes across 196 labels sampled by field/name
  length from the 23,800-street dictionary. **1,395 probes exhaust budgets**,
  including compact and Telex cases. Warm identify mean/p95 are **52.6/148.0 ms**
  over three repetitions. The seven fixed probes did not expose this breadth.
- **Interpretation:** these are source-recovery diagnostics, not labelled accuracy.
  Generated typos and synthetic canonical aliases can be ambiguous. Reports retain
  collision flags, alternative returned labels, abstentions, stage diagnostics,
  operation counts and per-case timings separately.
- **New priority:** fix lowercase province-initial fragments and incomplete-name
  survivors under exhaustion; then improve dense-bucket retrieval and marker-aware
  spans before expanding less common formats. Larger budgets recovered six of
  seven selected diagnostic failures but do not constitute a default-config fix.
- **Validation:** 187 tests pass; teacher data remains 600/600 fields, zero
  exceptions. Full local artifacts are under `reports/recovery-sweep/`.

## Follow-up implementation review — 2026-11-30

The audit below describes the **pre-fix snapshot**, not the current implementation.
Its central retrieval, selection, compact-name, and scale-recovery findings stood on
review. The original 170 tests passed before changes, demonstrating that those tests
were insufficient to establish the broader input coverage claimed by the baseline.
This follow-up implements and tests a concrete subset; it does **not** mark every
format listed below as supported.

### Implemented and verified

| Finding | Current behavior / evidence |
| --- | --- |
| Cross-field marker leakage, including initials and abbreviations | Exact/folded/body/initial and abbreviation retrieval reject a conflicting immediately preceding field marker. District markers `Quận`/`Q`, `Huyện`/`H`, `TX`, `Thị xã` suppress following bare field candidates. |
| Joined initials and phantom marker-word splits | `TPHCM`, `TPHN`, `PBT` work. Recognized marker words cannot seed joined splits or name abbreviations. Joined abbreviated words require a capitalized suffix. |
| Noise words interpreted as body initials | Body initials require uppercase text without vowel accents; `Mặt tiền` and `Phường Hà Giang` no longer generate the reported false ward initials. Bare province initials score 30, below marked body initials (45). |
| Street prefixes, marker delimiters, house suffixes | Added separated `Phố`, `Đg`, `ĐL`, `QL`, `KDC` marker evidence, colon/hyphen marker delimiters, and stripping of leading house numbers such as `12A` and `103/4/2A` during recovery. `Thành phố` retains province meaning. These aliases do not yet rewrite full canonical names such as `Quốc Lộ 13`. |
| Joined marker casing | Recovery accepts a capitalized suffix after a lowercase marker and all-uppercase joins, e.g. `pMinh Ahn` and `ĐLE LOJ`. Fully lowercase joined recovery remains conservative. |
| Numeric street / house-number collisions | Bare numeric candidates no longer compete with following named streets. Explicit street markers still support numeric streets. A numbered street after a separate house number at a component boundary (`467 Số 1`) remains supported. |
| Incomplete suspicious-prefix abstention | All same-start suspicious prefixes are collected, including different fields; the `max_postings=1` cross-field regression abstains. |
| Contained-name supersession | Verified recovery and name abbreviations can supersede contained prefixes or suffixes across fields while retaining independently marked cross-field competitors. Regression cases include `Nguyne Thi Minh Khai` and `Phường An Phú Đ.`. |
| Top-K noise | A uniquely strongest candidate with no cross-field overlaps survives weaker excess candidates. Other overflow cases still conservatively abstain. |
| Weak abbreviation fast path | Abbreviation/body-initial coverage cannot trigger the full exact fast path. |
| Four-letter compact names | The compact gate now agrees with the index's four-letter minimum; `BồĐề`, `AnXá`, `CôTô`, `VỹDạ` recover. |
| Three-trigram recall and scale candidate exhaustion | Replaced the incomplete three-gram sample with bounded length-bucket traversal and a safe character-count edit-distance lower bound. Only the body recovery span is needed after an explicit marker. The three reported 23,800-street probes now recover `Nguyễn Trãi`, each with 241 form visits, 1–2 distance verifications, and no exhaustion. Hard posting, verification, and candidate limits still apply. |
| Scale benchmark blind spot | `benchmarks.generate` now also writes `recovery-cases.jsonl`, with seven fixed typo, Telex, VNI, compact, and joined-marker probes when their dictionary anchors exist. Its count and hash are recorded in the manifest. Historical `cases.jsonl` timing mixtures are unchanged. |

Regression coverage lives in `tests/test_investigation.py`. The submission source and
notebook under `Group_01/` were regenerated from the maintained package.

### Validation

- `python3 -m unittest discover -s tests -q`: **181 tests pass**, including the reviewed 1,000-address dataset, prepared-runtime parity, export checks, and the new regression tests.
- `python3 -m tools.evaluate_teacher_v2 --output /tmp/investigation-teacher.json`: **600/600 fields (200/200 complete addresses), zero exceptions**.
- All seven scale recovery probes pass; the generated standalone solution was also checked against those probes.
- This is targeted recall validation, not a claim of exhaustive typo coverage or improved latency for every dictionary. Length-bucket traversal can visit more forms for common name lengths; budgets deliberately retain conservative abstention.

To run the supplemental scale benchmark after generating the scale dataset:

```sh
python3 -m benchmarks.generate --output-dir reports/scale --seed 42
python3 -m tools.benchmark --dictionary reports/scale/dictionary.json --cases reports/scale/recovery-cases.jsonl --output reports/scale-recovery-timing.json
```

### Still open / not resolved by this patch

- Full legacy three-level interpretation, multi-dot or slash markers, multiword joined markers, full alley/building/floor prefix grammar, embedded-marker street names, attached house numbers (`123Lê`), and additional administrative types.
- Rich alphanumeric/contraction abbreviations (`CMT8`, `QL13`, `NKK Nghĩa`), embedded street abbreviations, numeric spelling equivalences, and general lowercase joined recovery.
- General punctuation component boundaries, markerless multi-field typo segmentation, parenthetical noise, invisible formatting characters, and intersection conjunctions beyond `và`.
- Nonterminal/delayed Telex/VNI keys, very short typing forms, combined compact+typing, loanword tone rejection, and old/new Vietnamese tone-placement equivalence.
- Broad public-dictionary transposition sweeps and comprehensive scale recall/latency measurement remain follow-up work. Bounded retrieval can still abstain on sufficiently dense length buckets.

---


- **Date:** 2026-11-30
- **Scope:** Read-only audit of `address_segmentation/`, `tests/`, `benchmarks/generate.py`, `tools/`, `testcases/1/`, and `teacher-info/v2_2_level_address/`. No matcher code or tests were modified.
- **Question:** Did the codebase and test suite prepare for as many possible user inputs as possible, and what cases might they miss?

## Executive Summary

The implementation cleanly handles canonical addresses, Unicode NFC/NFD composition, accent folding (`đ`/`Đ` → `d`), explicit administrative prefixes (`Đường`, `Đ.`, `Phường`, `P.`, `Xã`, `X.`, `Thị trấn`, `TT.`, `Thành phố`, `TP.`, `Tỉnh`, `T.`), separated and TitleCase joined markers, slash street names vs. numeric house numbers, basic abbreviations/initials, non-overlapping cross-field conflict resolution, and conservative ambiguity abstention. All **170 existing unit tests pass** (`python3 -m unittest discover -s tests -q`), and all **200 cases** in [teacher-info/v2_2_level_address/public.json](teacher-info/v2_2_level_address/public.json) match cleanly.

However, **probes against the codebase's own dictionaries and pipeline trace reveal concrete user-input gaps, scaling blind spots, and internal logic bugs**:

1. **Unrecognized prefixes, 3-level administrative terms, and house/alley formats** (`Phố`, `Hẻm`, `Ngõ`, `Ngách`, `Kiệt`, `Đại lộ`, `Quốc lộ`, `Quận`/`Huyện`/`TX.`, alphanumeric house numbers like `12A` or `103/4/2A`, and attached digits like `123Lê Lợi`) fail recovery whenever typos, compact words, or cross-field homonyms appear.
2. **Cross-field leakage past explicit markers**: Exact/folded bare lookups do not suppress matches that immediately follow an explicit marker belonging to a *different* field (e.g., `"Phường An"` returns `street: "An"` when `"An"` is in `streets`).
3. **`TPHCM`-style joined initials and non-TitleCase joined markers**: Joined markers followed by initials (`TPHCM`, `TPHN`, `TPĐN`, `PBT`) are never checked in `_retrieve_joined`, and lowercase/ALL-CAPS single-letter joined markers (`pMinh Ahn`, `PMINH AHN`, `ĐLE LOJ`, `ĐLÊLỢI`) are blocked from recovery.
4. **Numeric streets colliding with house numbers**: Because bare numeric `street` candidates are permitted without `Đường` while `public_list_street.txt` contains `"1"`, `"12"`, and `"Số 1"`, natural addresses like `"12 Lê Duẩn"` or `"Số 1 Lê Duẩn"` tie at score `100.0` and return `street: None`, while `"12 Phố Huế"` returns a false positive `"12"`.
5. **Scale-dictionary trigram heuristic & budget exhaustion (`23,800` streets)**: The `unique_grams[:3]` heuristic misses valid 2-edit typos (`"Đường Nguyne Tria"`) with zero budget exhaustion, while common Vietnamese surname prefixes trigger `candidates_per_span` (`32` when `enable_typing=True`) or `postings` (`12,000`) exhaustion on single-edit typos (`"Đường Nguyen Tria"`, `"Đường Nguyen Trau"`).
6. **Test suite blind spots**: The scale generator (`benchmarks/generate.py`) creates zero fuzzy, Telex/VNI, compact, or joined-marker cases, so scale recall and budget interactions on typos were never tested.

---

## 1. Baseline Checks Performed

| Check | Command / Method | Result |
| --- | --- | --- |
| Existing unit tests | `python3 -m unittest discover -s tests -q` | Passed: 170 tests in 5.572s |
| Tokenizer fast path vs. loop parity | Python sweep across Unicode `0x0..0x10FFFF` comparing `BASIC_TOKEN_PATTERN` vs. manual loop in `_token_spans` | Passed: 0 single-character discrepancies (plus verified short vs. `>=256`-char padded slices) |
| Teacher v2 public set | Evaluated all 200 addresses in `teacher-info/v2_2_level_address/public.json` with `AddressMatcher` | Passed: 200/200 complete matches |
| User dataset 1 (reviewed) | Evaluated all 1,000 addresses in `reports/user-1/cases.jsonl` with current working-tree `AddressMatcher` | Passed: 1,000/1,000 complete matches |
| Diagnostic probes | Read-only Python probes against `AddressMatcher` using public, `testcases/1`, 23.8k-synthetic, and targeted minimal dictionaries (including 1-swap and 2-edit sweeps across public entries) | Confirmed all misses, recall drops, and bugs detailed in Sections 3–5 |

---

## 2. What Is Well Covered

- **API contracts & dictionary invariants** (`tests/test_foundation.py`, `tests/test_construction.py`, `tests/test_prepared.py`): Rejects non-string inputs, scalar strings passed as label lists, non-alphanumeric/blank labels, and corrupt prepared indexes; deduplicates entries; remains invariant to dictionary ordering; always returns a fresh 3-field result dictionary; maintains parity across `AddressMatcher`, `PreparedMatcher`, and exported `Group_01` standalone runtime.
- **Unicode & diacritic handling** (`address_segmentation/normalize.py`, `tests/test_foundation.py`, `tests/test_construction.py`): Correctly maps `đ`/`Đ` → `d`, handles both NFC and NFD decomposed combining marks in input and dictionaries, preserves character offsets back to raw input, and separates slash-joined numbers (`53/2` does not falsely match `3/2`).
- **Basic markers, abbreviations, and initials** (`address_segmentation/retrieve.py`, `tests/test_teacher_v2.py`, `tests/test_dataset_review.py`): Supports `Đường`/`Đ.`, `Phường`/`P.`, `Xã`/`X.`, `Thị trấn`/`TT.`, `Thành phố`/`TP.`, `Tỉnh`/`T.`; enforces ward/province administrative type compatibility; recognizes dictionary-derived province initials (`HN`, `HCM`, `TP.HCM`) and multi-word prefix abbreviations (`76 Pham V Chanh PCam L TPDa N`, `76 PVC P CL TP DN`).
- **Controlled recovery & ambiguity controls** (`tests/test_recovery.py`, `tests/test_typing.py`, `tests/test_selection.py`, `tests/test_dataset_review.py`): Recovers single-field OSA edits (`max_edits <= 2`), Telex/VNI terminal tone + contiguous shape pairs (`cungx`, `cung4`, `dduowcj`, `du7o7c5`), and whitespace splits/joins (`LeLoi`, `Le Lo i`) while keeping explicit literal and tone evidence intact; abstains on same-field ties, cross-field unmarked overlaps (`Hòa Bình`), and budget exhaustion while preserving independent exact fields.

---

## 3. Input Formats Missed by the Codebase

### 3.1 Markers, Prefixes, and 3-Level Administrative Structures

- **Unrecognized street and sub-unit prefixes (`Phố`, `Đại lộ`, `Quốc lộ`, `Ngõ`, `Hẻm`, `Ngách`, `Kiệt`, `Số nhà`, `Lô`, `Tầng`)**:
  - `STREET_PREFIX_PATTERNS` (`address_segmentation/catalog.py#L52-L57`) and `MARKER_ENDINGS["street"]` (`address_segmentation/retrieve.py#L43`) only include `đường`/`duong`/`đ`/`d`. Yet `public.json` and `public_list_street.txt` frequently use `Phố`, `Hẻm`, `Ngõ`, `Ngách`, `Kiệt`, `Đại lộ`, and `Quốc Lộ`.
  - When a user includes a typo, compact spacing, numeric body, or cross-field homonym after these prefixes without an additional `Đường` token, identification fails or becomes ambiguous:
    - `AddressMatcher(streets=["Lê Lợi"]).identify("Phố Le Loj")` → `street: None`
    - `AddressMatcher(streets=["Đường Số 8"]).identify("Phố Số 8")` → `street: None` (body `số 8` requires a recognized street marker per `retrieve.py#L403-L404`)
    - `AddressMatcher(streets=["Hòa Bình"], provinces=["Hòa Bình"]).identify("Phố Hòa Bình")` → `{'street': None, 'ward': None, 'province': None}`
    - `AddressMatcher(streets=["Yên Phụ"]).identify("PhốYên Phụ")` → `street: None`
    - `AddressMatcher(streets=public_streets, wards=public_wards, provinces=public_provinces).identify("Phố Ngco Khánh, P. Giảng Võ, TP Hà Nội")` → `street: None`
    - `"Kiệt 74 Vo Van Keit, Phường An Hải, Thành phố Đà Nẵng"` (against public dictionary) → `street: None`
    - `"Số nhà 56 Le Loj, Phường Bến Thành"`, `"Lô A Le Loj, Phường Bến Thành"`, `"Tầng 2 số 56 Le Loj, Phường Bến Thành"` → `street: None`
  - **Additional unrecognized street/ward markers (`Đg.`, `ĐL`, `KDC`, `Đặc khu` / `ĐK`) & `ĐL` cross-field swap**:
    - `"Đg."`/`"Đg"` (`Đường`), `"KDC"` (`Khu Dân Cư`), and `"Đặc khu"`/`"ĐK"` (2-level ward-equivalent administrative unit) are absent from `catalog.py#L31-L63` and `retrieve.py#L33-L58`.
    - Against the public dictionary (`"Bình Dương"` is in `public_list_ward.txt`, `"Phú Lợi"` is in both `public_list_ward.txt` and `public_list_street.txt`), `"123 ĐL Bình Dương, Phường Phú Lợi, TP. HCM"` swaps the street and ward to **`street: "Phú Lợi", ward: "Bình Dương"`**.
    - Multi-token street labels embedding `"Đường"` in `public_list_street.txt` fail when `"Số"` is omitted or `"Đường"` is abbreviated: `"Ngõ Nam Trung Đ. Trần Hưng Đạo"` → `street: "Trần Hưng Đạo"`, `"Ngõ Số 177 Đ. Quang Trung"` → `street: "Quang Trung"`, `"Hẻm 60 Đường Cách Mạng Tháng 8"` → `street: "Cách Mạng Tháng 8"`.
- **Multi-dot abbreviations (`T.P.`, `T.T.`, `Ph.`, `Phg`), colon/hyphen marker delimiters, multiword joined markers, and slash-joined markers (`P/1`, `Đ/Lê Lợi`, `TP/HCM`)**:
  - `_token_spans` splits at `.`, turning `"T.P."` into `("t", "p")` and `"T.T."` into `("t", "t")`. `find_preceding_marker` (`retrieve.py#L213-L270`) only inspects 2-token markers `("thành", "phố")` and `("thị", "trấn")`, so `"T.P."` falls back to 1-token `"p"` (a **ward** marker) and `"T.T."` falls back to 1-token `"t"` (a **province** marker). Thus `"T.P. Hồ Chí Mnh"` returns `province: None`, and `"Ph. Hải Tân"` / `"Phg Hải Tân"` fail to carry ward evidence (`None`). Against the public dictionary, `"T.P."`'s trailing `"p"` triggers false ward matches/ties via ward `body_initials`: **`"T.P. Lào Cai"`** → **`ward: "Lào Cai", province: None`**, while **`"T.P. CT"`**, **`"T.P. HN"`**, **`"T.P. LC"`**, **`"T.P. QT"`**, and **`"T.P. ĐN"`** all return **`None`**.
  - `is_valid_marker_delimiter` (`retrieve.py#L208-L210`) accepts only whitespace and `.`, so colon/hyphen delimiters (`"Phường: Bến Thành"`, `"P-Bến Thành"`) lose marker evidence.
  - Multi-word markers joined internally without spaces (`"ThànhphốĐàNẵng"`, `"ThànhphốCầnThơ"`, `"ThịtrấnCửaTùng"`) fail whenever the canonical entry has `has_prefix=False` (like all 32 provinces in `public_list_province.txt`), because `JOINED_MARKER_PATTERNS` requires `head` (`"thành"`, `"thị"`) to be a separate preceding token.
  - `_token_spans` (`normalize.py#L55-L88`) retains `/` between alphanumerics, making `"TP/HCM"`, `"T/P Lào Cai"`, `"P/1"`, and `"Đ/Lê Lợi"` indivisible tokens that return all `None` (and `"P/Bến Thành"` only works if bare `"Bến Thành"` is unambiguous without a marker).
- **Cross-field leakage past explicit markers**:
  - `retrieve_candidates` (`retrieve.py#L337-L440`) calls `find_preceding_marker(tokens, i, entry.field, address)` only for `entry.field`. If the preceding token is an explicit marker for a *different* field, `find_preceding_marker` returns `None`, so the bare entry is still retrieved with score `100.0`:
    - `AddressMatcher(provinces=["An Phú"]).identify("duong an phu")` → `province: "An Phú"`
    - `AddressMatcher(provinces=["Huế"], wards=["Phường Mỹ"], streets=["Hòa", "An"]).identify("Phường An")` → `street: "An"`
    - `AddressMatcher(streets=["Lê Lợi", "An"], wards=["Phường Bến Thành"], provinces=["Hà Nội"]).identify("Lê Lợi, Phường An, Hà Nội")` → `street: None` (bare `"An"` at `100.0` ties `"Lê Lợi"` at `100.0`, destroying the valid street)
    - `AddressMatcher(streets=["Lê Lợi"], wards=["Phường Hòa Bình"], provinces=["Hà Nội"]).identify("Lê Lợi, Đường Hòa Bình, Hà Nội")` → `ward: "Phường Hòa Bình"`
- **Legacy 3-level addresses containing `Quận` / `Huyện` / `Thị xã` / `Thành phố` districts**:
  - Many new 2-level wards in `teacher-info/v2_2_level_address/public_list_ward.txt` share names with former districts/cities (`Hoàn Kiếm`, `Ba Đình`, `Tây Hồ`, `Hải Châu`, `Sơn Trà`, `Nha Trang`, `Quy Nhơn`, `Long Xuyên`, `Thủ Dầu Một`, `Lào Cai`). Because district markers are ignored and cross-field markers do not suppress bare ward matches:
    - `AddressMatcher(wards=["Hoàn Kiếm"], provinces=["Hà Nội"]).identify("Quận Hoàn Kiếm, Thành phố Hà Nội")` → `ward: "Hoàn Kiếm"`
    - `AddressMatcher(wards=["Nha Trang"], provinces=["Khánh Hòa"]).identify("Thành phố Nha Trang, Tỉnh Khánh Hòa")` → `ward: "Nha Trang"`
- **Street or ward names beginning with marker words**:
  - Real names such as `"Xã Đàn"` (in `testcases/1/list_street.txt#L139`) or `"Xã Đường Lâm"` contain `Xã` or `Đường`. `extract_spans` (`approximate.py#L223-L233`) cuts unconditionally at `MARKER_FIELD_BY_ENDING` tokens within a segment, assigning the tail to the embedded token's field:
    - `AddressMatcher(streets=["Xã Đàn"], provinces=["Hà Nội"]).identify("123 Xa Dna, Hà Nội")` → `street: None`
    - `"123 Đường Xa Dna, Hà Nội"` → `street: None`
    - `AddressMatcher(wards=["Xã Đường Lâm"], provinces=["Hà Nội"]).identify("Xã Đường Lma, Hà Nội")` → `ward: None`

### 3.2 Joined Markers, Casing, Abbreviations, and Initials

- **`TPHCM`, `TPHN`, `TPĐN`, `PBT`, `PQT`, `ĐLTK`, and joined markers followed by an abbreviated first word**:
  - `_retrieve_joined` (`retrieve.py#L139-L194`) resolves joined markers against `lookup_body_folded` and `lookup_abbreviation_starts` (`retrieve.py#L515-L537`), **never** calling `lookup_province_initials` or `lookup_body_initials`.
  - Moreover, `joined_markers(..., catalog=catalog)` (`retrieve.py#L81`) rejects any split whose suffix is absent from `catalog.window_lengths(...)` (which stores only full first words and `province_initials`, not shortened word prefixes or `body_initials`).
  - While `"TP.HCM"` and `"TP HCM"` succeed, `"TPHCM"`, `"TPHN"`, `"TPĐN"`, `"PBT"`, `"PQT"`, `"ĐLTK"`, `"76 Pham V Chanh, P Ben T, TPHCM"`, and joined-marker + first-word abbreviations (`"PB. Thành"`, `"TPH. C. Minh"`, `"ĐNg. Trãi"`, `"ĐL. Lợi"`, `"76 Pham V Chanh, PC L, TPD N"`) all return `None` for the joined-marker field.
- **Single-letter joined markers with non-TitleCase casing during recovery**:
  - `joined_markers` (`retrieve.py#L83, L112-L115`) requires `prefix.isupper() and suffix[0].isupper() and any(c.islower() for c in suffix[1:])` whenever `catalog is None` (used during `extract_spans`).
  - Consequently, lowercase or ALL-CAPS single-letter joined markers fail fuzzy/compact/typing recovery:
    - `"pMinh Ahn"`, `"PMINH AHN"`, `"ĐLE LOJ"`, `"Đle Loj"`, `"ĐLÊLỢI"`, `"Đlêlợi"` → all `None` (exact `"TPĐÀNẴNG"` passes via `compact` because `"tp"` has length 2).
- **Abbreviation limitations and false-positive noise matches**:
  - `Catalog.__init__` (`catalog.py#L220-L230`) restricts `abbreviation_starts` and `body_initials` to entries where `all(word.isalpha() for word in entry.body_folded_tokens)`. Thus alphanumeric abbreviations common in Vietnam (`"QL 13"`, `"QL13"`, `"Đường Q.L. 13"` for `"Quốc Lộ 13"`; `"CMT8"`, `"Đường Cách Mạng T8"` for `"Cách Mạng Tháng 8"`) fail (`None`).
  - Multi-word abbreviations require exact token count (`"Đường Nguyễn Minh Khai"` omitting `"Thị"` from `"Nguyễn Thị Minh Khai"` returns `None`), so mixed collapsed-initial + full-word forms (`"NKK Nghĩa"`, `"NTM Khai"`), province contractions (`"QNg"` for `Quảng Ngãi`, `"ĐNẵng"`, `"HNội"`), and 2-letter dot-separated province initials without `TP.` (`"H.N"`, `"Đ.N"` when `"HN"` and `"ĐN"` succeed) all return `None`.
  - Trailing 1-letter non-marker tokens block valid abbreviations (`retrieve.py#L472-L475`): `"76 Pham V Chanh Q 1, P Cam L, TP Da N"` loses `street` (`None`) because `"q"` (`Quận`) is a 1-letter token outside `MARKER_KINDS`.
  - Conversely, `lookup_body_initials` (`retrieve.py#L500-L512`) triggers on *any* alphabetic `token.folded` regardless of lowercase or accents (`len >= 3` bare, or `len >= 2` after a marker). On the 23,800-street synthetic dictionary (`benchmarks/generate.py`), ordinary words like `"nha"` (`"Nhà"`) matched 8 street entries (`Nguyễn Hùng An`, `Nguyễn Hải An`, etc.); on real dictionaries with unique matches, ordinary words and person/unlisted names produce concrete false positives:
    - `"Bán mặt tiền, Đường Phạm Viết Chánh, TP Đà Nẵng"` / `"Mặt tiền đường Phạm Viết Chánh, TP Đà Nẵng"` (with `"Phường Mỹ An Tây"` in `wards`) → **`ward: "Phường Mỹ An Tây"`** (`"mặt"` folds to `"mat"`).
    - `"Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng"` (with `"Nguyễn Văn Bé"` in `public_list_street.txt`) → **`street: "Nguyễn Văn Bé"`**.
    - `"123 Đường Lê Lợi, Phường Hà Giang, Tỉnh Tuyên Quang"` (against `public` dictionary, where `"Hà Giang"` is unlisted and only `"Hà Giang 1"`/`"Hà Giang 2"` exist) → **`ward: "Hương An"`** (from `"Phường"` + `"Hà"`/`"ha"`).

### 3.3 House Numbers, Numeric Streets, and Numeric Formatting

- **Attached house numbers (`"123Lê Lợi"`, `"56/33Nam Kỳ Khởi Nghĩa"`)**:
  - `_token_spans` merges adjacent digits and letters into single tokens (`"123lê"`, `"56/33nam"`), preventing exact, compact, and fuzzy matching (`None`).
- **Alphanumeric house numbers without `Đường` before street typos (`"12A Le Loj"`)**:
  - `extract_spans` (`approximate.py#L238-L242`) only skips tokens matching `token.folded.replace("/", "").isdigit()` or `"so"` followed by digits. `"12A Le Loj"` keeps `"12a"` inside the span, and `recover_fuzzy_candidates` (`approximate.py#L334`) aborts any span containing digits (`street: None`).
- **Bare numeric street names colliding with house numbers or district numbers**:
  - `public_list_street.txt` includes bare numeric entries `"1"` (L2), `"12"` (L3), and `"Số 1"`..`"Số 99"` (L266–284). Because `retrieve.py#L343-L344, L374` exempts `field == "street"` from requiring a marker on numeric names, bare house/district numbers tie with or override actual street names when testing against the public dictionary:
    - `"12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None` (`"12"` ties `"Lê Duẩn"` at `100.0`)
    - `"Số 1 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None` (`"Số 1"` ties `"Lê Duẩn"`)
    - `"Ngõ 12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội"` → `street: None`
    - `"123 Lê Duẩn, Quận 1, Thành phố Hồ Chí Minh"` → `street: None` (`"1"` in `"Quận 1"` ties `"Lê Duẩn"`)
    - `"12 Phố Huế, Phường Bồ Đề, Thành phố Hà Nội"` → `street: "12"` (false positive)
    - `"Số 1 Đường Le Loj, Phường Bồ Đề, Thành phố Hà Nội"` → `street: "Số 1"` (exact `100.0` house number beats fuzzy `60.0` street)
- **Numeric formatting variations & dropped `'Đ'` on alphanumeric names**:
  - Hyphen vs. slash (`"Đường 3-2"` for `"3/2"`), leading zero differences (`"Đường 03/02"`, `"P01"`, `"Phường 01"`, `"Số 461 ĐCD 5"` for `"ĐCD 05"`), number-word equivalence (`"Đường 3 Tháng 2"` vs. `"3/2"`), and trailing digits merged without space (`"ĐườngSố8"`, `"PhườngHàGiang1"`) all return `None`.
  - A numeric ward/street followed immediately by a space and another number without a comma triggers the lookahead guard at `retrieve.py#L324-L327`: `"Phường Hà Giang 1 23"` suppresses `"Hà Giang 1"` (and against `public` falls back to `ward: "Hương An"` via `"Phường Hà"`).
  - Dropping the leading `'Đ'` on alphanumeric streets from `public_list_street.txt` (`ĐC 10`, `ĐCD 05`, `ĐX - 049`, mirroring `public.json`'s `"210 ặng Dung"` pattern) fails recovery because digits exclude them from `ApproximateIndex`: `"123 C 10, Phường Mường Lay, Tỉnh Điện Biên"`, `"123 CD 05..."`, and `"123 X - 049..."` all return `street: None`.

### 3.4 Separators, Punctuation, Comma-Less Multi-Field Inputs, and Noise

- **Non-comma delimiters (`-`, `/`, `|`, `.`, full-width `，`)**:
  - `COMPONENT_SEPARATOR` (`approximate.py#L39`) and exact window guards (`retrieve.py#L305`) only split on `,`, `;`, `\n`.
  - When combined with typos or compact names without explicit markers, recovery spans cross delimiters and fail:
    - `"56/33 Nam Ky Khoi Ngiha - Ben Thnah - Ho Chi Minh"` → `street: None, ward: None`
    - `"56/33 Nam Ky Khoi Ngiha | Ben Thnah | Ho Chi Minh"` → `street: None, ward: None`
    - `"56/33 Nam Ky Khoi Ngiha / Ben Thnah / Ho Chi Minh"` → `street: None, ward: None`
    - `"123 Le Loj. Ben Thanh. Da Nang"` → `street: None`
  - **Cross-delimiter false exact matches and unspaced slash components**:
    - `"Phuong Vinh Nguyen - Hue"` and `"Phuong Vinh Nguyen / Hue"` (using the `test_dataset_review.py#L67` dictionary) match `"Nguyen - Hue"` / `"Nguyen / Hue"` as street `"Nguyễn Huệ"`, dropping valid `province: "Huế"` (`None`); `"Vinh Nguyen - Hue"` and `"Vinh Nguyen. Hue"` drop **both** `ward` and `province` (all `None`).
    - Unspaced slash delimiters (`"123 Lê Lợi/Bến Thành/Hồ Chí Minh"`) make `_token_spans` fuse `"Lợi/Bến"` and `"Thành/Hồ"`, returning `None` for all three fields even with exact spelling.
- **Comma-less, marker-less segments with typos or noise**:
  - `extract_spans` (`approximate.py#L245-L288`) only splits at `MARKER_FIELD_BY_ENDING` markers (and splits joined markers only among themselves), never cutting before exact bare matches, joined markers (`words = tokens[offset:right]`), or trailing parenthetical noise:
    - `"nguyen tria ben thanh ha noi"` (`wards=["Bến Thành"]` or with `"Phường Bến Thành"`) → `street: None`
    - `"phuong ben thanh ha noj"` → `province: None`
    - `"123 le loj ho chi minh"` → `street: None`
    - `"123 Le Loj PAn Phú"` → `street: None, ward: "Phường An Phú"`
    - `"56/33 Nam Ky Khoi Ngiha (gan cho), Ben Thanh"` → `street: None`
- **Invisible Unicode formatting characters inside words**:
  - Zero-width space (`\u200b`) is neither `isalnum()` nor combining mark (`M`), splitting tokens. By code inspection, placing `\u200b` inside a word (e.g., `Bến\u200bThành`) causes `recover_typing` (`typing.py#L162`) to reject the `compact` span because `\u200b` is neither `isalpha()`, `isspace()`, nor category `M`.

### 3.5 Telex, VNI, Loanwords, and Vietnamese Tone Placement

- **Non-final Telex/VNI keystrokes and short syllables**:
  - `decode_token` (`typing.py#L35-L48`) only peels a tone character from `text[-1]` and checks contiguous pairs in `SHAPES`. Typing variations supported by standard IMEs (Unikey/IBus) fail when they exceed fuzzy thresholds or hit short-name limits:
    - Probed failures: `"Đường Truongwf Sown"`, `"Đường D9u7o7ng2 Truowngf Son"`, `"Đường D9o46 Quyeen"`, `"Đường Le64 Loi5"`, `"Đường Lee Vanw Luowng"`, `"dduocwj"`, `"nguoiwf"` → `None`
    - By code inspection, standalone Telex `w` → `ư` (e.g., `hwng`, `tw`) is not in `SHAPES["telex"]`.
  - `TypingIndex.__init__` (`typing.py#L99`) skips entries with `len(key) < 4` or non-alphabetic tokens, leaving short words and alphanumeric bodies uncovered by typing recovery:
    - Probed failures: `"TP. Hues"`, `"Huếs"`, `"Đường Hoaf"` (bare `"Hòa"`), `"Đường D9ao2"`, and `"Đường Ddaof"` (on `streets=["Đào", "Dào"]`) → `None`
  - Separately, `recover_typing` (`typing.py#L128`) enforces **`5 <= len(compact)`**, dropping all **4-character** dictionary names from compact whitespace recovery even though `TypingIndex` indexed `len >= 4`: `"PhườngBồĐề"`, `"BồĐề"`, `"AnXá"`, `"CôTô"`, and `"VỹDạ"` all return `None` against the public dictionary.
  - `recover_typing` (`typing.py#L159-L169`) separates `compact` and `typing` into mutually exclusive branches, so by code inspection combined compact+typing (e.g., `"Le6Lo7i5"`, `"PhuongfBenThanh"`) is not decoded in a single pass.
- **English/loanword plural-`s` or double-letter typos blocked by `contradicts_tone`**:
  - `public_list_street.txt` includes foreign/English entries (`"UNIS Road"`, `"Export"`), and Vietnamese street dictionaries commonly contain `"Pasteur"`, `"Yersin"`, `"Calmette"`.
  - `contradicts_tone` (`typing.py#L180-L205`) rejects fuzzy candidates whenever a trailing `s`/`f`/`r`/`x`/`j` matches a different Telex tone than the canonical syllable's tone set (empty):
    - `"UNIS Roads"` → `None`
    - `"Pasteurr"` → `None`
    - `"Exports"` → `None`
- **Old vs. new Vietnamese tone placement (`Hòa`/`Hoà`, `Thủy`/`Thuỷ`) & `folded` vs. `compact` accent asymmetry**:
  - `public_list_ward.txt` mixes new-style (`"Thủy Xuân"`, `"Hòa Bình"`) and old-style (`"Phú Thuỷ"`), and `public_list_street.txt` mixes `"Hòa Liên 9"` and `"Hoà Mỹ 6"`, `"Đặng Thuỳ Trâm"`.
  - Under a tone collision (`streets=["Hòa Bình", "Hóa Bình"]`), input `"Hoà Bình"` (explicit grave accent on `a`) fails `lookup_exact` (`"hoà" != "hòa"`), ties via `lookup_folded` (`"hoa binh"`), and abstains (`None`).
  - Verified under default settings (`enable_fuzzy=True`) against the public dictionary: compact variants **`"PhườngPhúThủy"`**, **`"PhúThủy"`**, **`"HoàBình"`**, and **`"PhườngHoàBình"`** all return **`None`** (rejected by `preserves_compact_accents` at `typing.py#L68-L84`, then dropped by `short_name_forms` hitting the 32-candidate cap in fuzzy recovery).
  - Conversely, `retrieve.py`'s `folded` path discards `đ` (`đ` → `d`) and explicit tones: `"Đường Đao"` ties `"Đào"` vs `"Dào"` (`None`), and `"Đông Hoa"` still matches `"Dông Hoa"` via `folded` (even though `enable_fuzzy=False` blocks `"ĐôngHoa"` in `compact`).

---

## 4. Bugs & Algorithmic Edge Cases Found in the Implementation

1. **Scale trigram `[:3]` miss and `candidates_per_span` / `postings` exhaustion on 23,800 streets** (`address_segmentation/approximate.py#L339-L396`, `address_segmentation/matcher.py#L180-L185`):
   - Using `dicts = generate_synthetic_dictionaries(23800, 340, 34, random.Random(42))`:
     - **`"Đường Nguyne Tria"`** (2 edits from `"Nguyễn Trãi"`): `unique_grams[:3]` selects three noisy trigrams that exist in other dictionary entries (`exhausted: False`, `retrieved count: 2`), completely missing `"Nguyễn Trãi"` → `street: None`.
     - **`"Đường Nguyen Tria"`** (1-edit transposition): `"Nguyễn Trãi"` is retrieved and verified, **but** because `enable_typing=True` halves `max_candidates_per_span` to `32`, 32+ length-compatible `Nguyễn ...` entries saturate the span cap (`candidates_per_span_exhausted: True`), forcing `street: None`.
     - **`"Đường Nguyen Trau"`** (1-edit substitution): saturates `postings` (`12,000`) and `candidates_per_span` (`32`), forcing `street: None`.
2. **Incomplete `suspicious` prefix abstention** (`address_segmentation/approximate.py#L251-L254`):
   - `prefix = next((c for c in candidates_by_start.get(start, ()) if c.end < end ...), None)` only adds the *first* exact match at `start` to `suspicious`.
   - Verified probe: `AddressMatcher(streets=["An Phú", "An Phú Đông"], wards=["An Phú"], provinces=["Hà Nội"], config=MatcherConfig(max_postings=1)).identify("An Phú Dnog")` returns **`{'street': None, 'ward': 'An Phú', 'province': None}`** — `"An Phú"` in `wards` survives budget exhaustion because only `streets`' `"An Phú"` was recorded as suspicious.
3. **Cross-field & non-prefix-aligned fuzzy supersession gap** (`address_segmentation/select.py#L64-L82`):
   - `supersede_contained_prefixes` only allows recovered (`fuzzy`/`compact`/`telex`/`vni`) candidates to supersede strictly contained exact matches when `short.field == longer.field and short.start == longer.start`:
     - Typos in the *first* word when the suffix is also an entry (`AddressMatcher(streets=["Nguyễn Thị Minh Khai", "Minh Khai"]).identify("Nguyne Thi Minh Khai")`) return **`"Minh Khai"`** (`100.0`) instead of `"Nguyễn Thị Minh Khai"` (`60.0`).
     - Cross-field prefixes (`AddressMatcher(streets=["An Phú"], wards=["Phường An Phú Đông"]).identify("An Phú Dnog")`) return **`street: "An Phú"`** (`100.0`) instead of `ward: "Phường An Phú Đông"` (`55.0`).
     - Against the public dictionary (`"Bình Dương"` is in `public_list_ward.txt`), **`"461 ại lộ Bình Dương, Thành phố Hồ Chí Minh"`** returns **`ward: "Bình Dương"`** (`100.0`) instead of `street: "Đại lộ Bình Dương"` (`40.0`).
4. **Over-conservative `top_k` field nulling** (`address_segmentation/select.py#L120-L127`):
   - When `len(sorted_f) > config.top_k` (default `8`), `select_candidates` zeroes the entire field (`pruned_fields`) even when the top candidate scores `120.0` (exact + marker) and candidates #2–#9 are weak `30.0` `body_initials` noise hits. Verified probe: `"ABC BAN CAD DAD EAG GAH HAK KAL LAM, Đường Lê Lợi, Hà Nội"` returns `street: None` with `pruned_fields: ["street"]`.
5. **Conjunction ambiguity outside `và`** (`address_segmentation/retrieve.py#L542-L570`):
   - Marker propagation checks `conj_tok.nfc in ("và", "va")`, so intersections written with `&`, `-`, or `,` (`"Góc đường Lê Lợi & Trần Hưng Đạo, Phường 1"`, `"Ngã tư đường Lê Lợi - Trần Hưng Đạo, Phường 1"`, `"Đường Lê Lợi, Trần Hưng Đạo, Phường 1"`) score `120.0` vs `100.0` and return `"Lê Lợi"` instead of abstaining.
6. **Public-dictionary short-name `candidates_per_span=32` exhaustion and `[:3]` trigram recall misses** (`address_segmentation/approximate.py#L339-L396`, `address_segmentation/matcher.py#L182`):
   - Even on the 566-entry public dictionary (`teacher-info/v2_2_level_address/`), `short_name_forms` (`len` 5–7) filters by `config.max_edits` (`2`) even though verification limits `len < 9` to `allowed_edits = 1`. Combined with `max_candidates_per_span` halved to `32`, a single adjacent transposition fails **48/55 (87%)** length-7 entries even with explicit field markers (e.g., `"D. Le Duna"` → `street: None`, `"candidates_per_span": True`) and **11/55** length-8 entries.
   - Raising budgets to `max_candidates_per_span=10000` still misses **13/286** length `>= 8` 1-swap typos (`"dien iben phu"` for `Điện Biên Phủ`, `"dang uv hy"` for `Đặng Vũ Hỷ`, `"thoi na dong"` for `Thới An Đông`) and **37/117** length `>= 9` 2-edit typos solely due to `unique_grams[:3]` (even mis-matching `"thnh tnh"` (`Thanh Tịnh`) as `"Trần Nguyên Hãn"` via `body_initials("tnh")`).
7. **Phantom `joined_markers` + `name_abbreviation` word splits** (`address_segmentation/retrieve.py#L515-L537`):
   - Runs `joined_markers` on *every* word starting with `P`/`T`/`X`/`Đ` (including markers themselves: `"Phường"` → `P` + `hường`, `"phố"` → `P` + `hố`).
   - Against the public dictionary, `"Thành phố Hà Nội"` generates a phantom `ward: "Hồng Hà"` (`55.0`) candidate inside `"phố Hà"`, and **`"Phường An Hia, Thành phố Đà Nẵng"`** (1-edit typo of `"An Hải"`) ties fuzzy `"An Hải"` (`55.0`) against `"Phường An"` → `ward: "Hương An"` (`55.0`), returning **`ward: None`**.
8. **Cross-field `name_abbreviation` marker capture & missing cross-field marker guard** (`address_segmentation/retrieve.py#L461-L498`):
   - Allows an explicit marker of one field to act as the first initial of another field's name, and retrieves bare abbreviations immediately after a different field's marker.
   - Verified on the public dictionary: `"Đ. Ha Bogn"` returns **`ward: "Duy Hà"`** (`"Đ."` + `"Ha"`), and `"123 Đường An Lạc, Phường Hà Đông, Thành phố Hà Nội"` matches `"Hà Đông"` inside `"Phường Hà Đông"` as **`street: "Hải Đông"`** (`40.0`).
9. **Score tie between unmarked `province_initials` (`45.0`) and marked `body_initials` (`45.0`)** (`address_segmentation/retrieve.py#L321` vs. `#L510`):
   - Bare `province_initials` scores `45.0` — identical to `body_initials` *with* an explicit marker (`45.0`).
   - Verified on the public dictionary: `"123 Lê Duẩn, P. CT"`, `"123 Lê Duẩn, P. QT"`, `"123 Lê Duẩn, P. HN"`, and `"123 Lê Duẩn, P. LC"` all tie against bare province initials (`Cần Thơ`, `Quảng Trị`, `Hà Nội`, `Lào Cai`) and return **`ward: None`** despite explicit `"P."` ward markers; similarly `"Đường HCM"` ties `street: "Hồ Chí Minh"` vs. `province: "Thành phố Hồ Chí Minh"` (`None`).
10. **`abbreviation` omitted from `supersede_contained_prefixes`** (`address_segmentation/select.py#L64-L82`):
    - Because `abbreviation` is excluded from both supersession branches, shorter exact/abbreviation fragments inside the same span override or tie longer abbreviated names:
      - `"76 Đường Nguyễn T. Minh Khai, Phường An Phú Đông, TP. HCM"` → returns wrong **`street: "Minh Khai"`** (`100.0 > 55.0`).
      - `"Phường An P. Đông"` and `"Phường An P. Đ."` → tie `"Phường An Phú"` at `55.0` (**`ward: None`**).
      - `"Phường An Phú Đ."` → `"Phường An Phú"` (`115.0`) beats `"Phường An Phú Đông"` (`55.0`), returning wrong **`ward: "Phường An Phú"`**.
11. **`_is_full_exact_fast_path` trusts weak `abbreviation`/`body_initials` coverage & `contradicts_tone` bypass on delayed `w`**:
    - `_is_full_exact_fast_path` (`matcher.py#L73-L91`) inspects only token intervals, not `path` or score, so weak `30.0–45.0` `abbreviation`/`body_initials` matches bypass fuzzy/typing recovery (`"123 Ban, Phường Bến Thành"` with `"Bình An Nam"` in `streets` exits at `verifications: 0, postings: 0` instead of checking `"Bàn Cờ"`).
    - `contradicts_tone` (`typing.py#L201`) checks `fold_accents(h.text) == fold_accents(canonical)`, so delayed `w` leaves `"truongw"` unequal to `"truong"`: `"Đường Truongwf Định"` bypasses tone rejection and falsely matches `"Trương Định"` via fuzzy recovery.

---

## 5. Gaps in the Existing Test Cases

| Test Area | What Is Tested | What Is Missing |
| --- | --- | --- |
| Scale recovery (`benchmarks/generate.py`, `tests/test_recovery.py`) | Small 14-case recovery fixture (`tests/fixtures/recovery-cases.jsonl`) and scale exact/accentless/collision/repeated/long-noise cases | **Zero** typos, Telex/VNI, compact words, or joined markers exist in the 23,800-street scale generator (`benchmarks/generate.py#L410-L643`), leaving the `[:3]` trigram miss and `candidates_per_span=32` exhaustion untested |
| Real-world street prefixes (`tests/test_teacher_v2.py`) | Unperturbed `public.json` (where `Phố`/`Hẻm`/`Ngõ`/`Kiệt` entries happen to be exact and damaged-letter streets happen to have `Đường` or unambiguous bodies) | Perturbed `Phố`/`Hẻm`/`Ngõ`/`Kiệt`/`Đại lộ`/`Quốc lộ` + typo/compact/shared name (`"Phố Hòa Bình"`, `"Phố Số 8"`, `"Kiệt 74 Vo Van Keit"`, `"12A Le Loj"`) |
| Abbreviations & initials (`tests/test_teacher_v2.py`, `tests/test_dataset_review.py`) | `"TP.HCM"`, `"HCM"`, `"HN"`, `"TPDa N"`, `"PCam L"`, `"76 PVC P CL TP DN"` | `"TPHCM"`, `"TPHN"`, `"PBT"`, `"PB. Thành"`, `"T.P. Hồ Chí Minh"`, `"T.P. Lào Cai"`, `"P/1"`, `"QL 13"`, `"CMT8"`, `"NKK Nghĩa"`, `"QNg"`, `"Q 1"` trailing token, `"Phường An Hia"` / `"Đ. Ha Bogn"` / `"P. CT"` collisions, `abbreviation` supersession, and negative noise-word controls against `body_initials` |
| Joined marker casing (`tests/test_teacher_v2.py`) | Exact lowercase `"pAn Phú"` and TitleCase recovery `"PMinh Ahn"` | Lowercase and ALL-CAPS recovery (`"pMinh Ahn"`, `"PMINH AHN"`, `"ĐLE LOJ"`, `"ĐLÊLỢI"`) |
| Numeric streets (`tests/test_recovery_review.py`, `tests/test_dataset_review.py`) | `"1 Lê Lợi"` vs `Phường 1`; `"Số 123"` vs `Đường số 123`; `"Phường 1 2"` | Numeric streets (`"1"`, `"12"`, `"Số 1"`) in `streets` colliding with house numbers (`"12 Lê Duẩn"`, `"Số 1 Lê Duẩn"`, `"Quận 1"`), `"3-2"`, `"03/02"`, `"Phường 01"`, `"Phường Hà Giang 1 23"`, dropped `'Đ'` on `"ĐC 10"`/`"ĐCD 05"` |
| Separators & structure (`tests/test_dataset_review.py`, `tests/test_recovery_review.py`) | `,`, `;`, `\n` boundaries; no-comma with explicit `"phuong"` marker | `-`, `/`, `\|`, `.`, `，` separators with typos and cross-delimiter false exact matches (`"Phuong Vinh Nguyen - Hue"`, `"123 Lê Lợi/Bến Thành/Hồ Chí Minh"`); comma-less marker-less strings (`"nguyen tria ben thanh ha noi"`); attached house numbers (`"123Lê Lợi"`); cross-field marker leakage (`"Phường An"`) |
| Supersession & budgets (`tests/test_selection.py`, `tests/test_recovery.py`) | Same-field exact/fuzzy prefix (`An Phú` vs `An Phú Đông`); 1-entry `max_postings=1` | Public-dictionary 7/8-char 1-swap recall (`48/55` failures on `D. Le Duna` etc.) and `[:3]` trigram recall, cross-field fuzzy supersession, first-word typo with suffix match (`"Nguyne Thi Minh Khai"`), multi-candidate `suspicious` prefix exhaustion |
| Typing & tone rules (`tests/test_typing.py`) | Canonical Telex/VNI (`cungx`, `cung4`, `dduowcj`, `du7o7c5`), compact accents | Unikey-style tone-before-consonant / trailing shape keys (`huongwf`, `Truongwf`, `dduocwj`, `d9o46`), short `<4`-char words (`TP. Hues`, `D9ao2`), `4`-char compact names (`PhườngBồĐề`), old vs. new tone placement collisions & compact (`Hoà` vs `Hòa`/`Hóa`, `PhườngPhúThủy`), English loanword plural-`s` (`UNIS Roads`) |
| Teacher v2 constructor robustness (`tests/test_teacher_v2.py`) | Reordered lists, empty lists `([], [], [])`, mutated return dicts | Unstripped blank lines in input dictionary lists (`public_list_street.txt` starts with a leading blank newline `\n`, relying on the notebook cell's `.strip()`) |

---

## 6. Recommended Priority Next Steps (Not Yet Implemented)

1. **High-impact retrieval/selection fixes**:
   - Support initials lookup (`lookup_province_initials` / `lookup_body_initials`) inside `_retrieve_joined` so `"TPHCM"`, `"TPHN"`, `"PBT"` match, and restrict `joined_markers` + `name_abbreviation` so ordinary/marker words (`"Phường"`, `"phố"`) are not split into false abbreviations (`"Phường An Hia"`, `"phố Hà"`).
   - Guard bare exact/folded/abbreviated candidates in `retrieve_candidates` when immediately preceded by an explicit marker of a *different* field (or district marker when handling 3-level inputs), prevent marker tokens from seeding cross-field `name_abbreviation`, restrict `body_initials` on lowercase/accented words, and score bare `province_initials` (`30.0`) strictly below marker-supported `body_initials` (`45.0`).
   - Fix `extract_spans` (`approximate.py#L251`) to collect *all* overlapping suspicious exact prefixes at `start`, and extend `supersede_contained_prefixes` (`select.py#L64-L82`) to include `abbreviation` as well as non-prefix-aligned and cross-field verified longer matches.
   - Recognize `Phố`/`ĐL`/`QL`/`KDC`/`Đg.`/`Đặc khu` and multi-dot `T.P.`/`T.T.` (and optionally strip leading `Hẻm`/`Ngõ`/`Ngách`/`Kiệt`/`Lô`/`Số nhà` + alphanumeric house numbers like `12A`, `103/4/2A`) in span extraction for recovery, and treat ` - `, ` / `, ` | ` as component split boundaries in both exact retrieval and `extract_spans`.
2. **Scale fuzzy & compact reliability**:
   - Benchmark increasing/adaptive trigram coverage beyond `unique_grams[:3]`, filter `short_name_forms` by `allowed_edits` (`1` for `< 9` chars) instead of `config.max_edits` (`2`), and avoid aborting recovery when `max_candidates_per_span` trims low-overlap postings while a verified edit-distance-1 candidate was found (or pre-filter by length before counting postings).
   - Lower `recover_typing`'s compact gate (`typing.py#L128`) from `5` to `4` characters (`BồĐề`, `CôTô`, `VỹDạ`) and normalize Vietnamese old/new tone-placement equivalents (`òa`/`oà`, `úy`/`uý`) consistently across retrieval and `compact`.
3. **Regression tests**:
   - Add targeted unit cases in `tests/test_teacher_v2.py`, `tests/test_recovery.py`, and `tests/test_typing.py`, and add typo/Telex/compact/joined-marker cases to `benchmarks/generate.py` so scale runs test recovery recall as well as exact latency.
