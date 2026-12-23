"""Lossless pruning checks against an independent, unbounded OSA oracle."""

from collections import Counter
from itertools import combinations, product
import random
import unittest

from address_segmentation import AddressMatcher
from address_segmentation.approximate import (
    ApproximateIndex, CandidateSpan, candidate_groups, partition_keys, passes_edit_bounds,
    recover_fuzzy_candidates,
)
from address_segmentation.catalog import Catalog
from address_segmentation.model import MatcherConfig
from address_segmentation.normalize import tokenize
from address_segmentation.verify import osa_distance_reference


def one_edit(text):
    for pos in range(len(text)):
        yield text[:pos] + text[pos + 1:]
        for char in 'ab ':
            yield text[:pos] + char + text[pos + 1:]
        if pos + 1 < len(text):
            yield text[:pos] + text[pos + 1] + text[pos] + text[pos + 2:]
    for pos in range(len(text) + 1):
        for char in 'ab ':
            yield text[:pos] + char + text[pos:]


class DenseRetrievalTests(unittest.TestCase):
    def test_dense_initials_and_fuzzy_overflow_keep_independent_fields(self):
        labels = ["Nguyễn Thanh Tân" + "".join(s) for s in product("abcdefghij", repeat=3)]
        matcher = AddressMatcher(streets=labels, wards=["Bồ Đề"], provinces=["Hải Dương"],
                                 config=MatcherConfig(enable_guess=True))
        tail = ", Phường Bồ Đề, Tỉnh Hải Dương"
        expected = dict(street=None, ward="Bồ Đề", province="Hải Dương")
        for short in ("Đường NTT", "Đường n t t", "ĐNTT"):
            result, trace = matcher.identify_with_trace(short + tail)
            self.assertEqual(result, expected)
            self.assertFalse(any(c["path"] == "abbreviation" for c in trace["retrieved"]))
        self.assertEqual(matcher.identify(labels[0] + tail), {**expected, "street": labels[0]})
        result, trace = matcher.identify_with_trace("Đường Nguyễn Thanh Tânzaa" + tail)
        self.assertEqual(result, expected)
        self.assertTrue(trace["budgets"]["exhaustion_flags"]["candidates_per_span"])
        self.assertEqual(trace["budgets"]["counts"]["verifications"], 0)

    def test_separated_damage_and_required_indels_are_pruned(self):
        form = ApproximateIndex(Catalog(streets=['abcdefghijklmno']))._forms[0]
        # Each pair passes the old character-count and missing-trigram-count
        # bounds, but the missing occurrences cannot fit into two edit regions.
        # Include both indel directions and a character-position-only rejection.
        for query in ['acbcdefghjkelmno', 'acbdffghijklmo', 'abcdefhiklmon',
                      'abcdhfijklmno', 'ancfdefghijklbmno', 'bacdefkghijklno']:
            with self.subTest(query=query):
                self.assertEqual(osa_distance_reference(query, form.folded_text), 3)
                common = sum(min(Counter(query)[char], count)
                             for char, count in form.character_counts)
                self.assertLessEqual(max(len(query), form.length) - common, 2)
                missing = sum(query.find(gram, max(0, offset - 2), offset + 5) < 0
                              for offset, gram in enumerate(form.trigrams))
                self.assertLessEqual(missing, 8)
                self.assertFalse(passes_edit_bounds(query, Counter(query), form, 2))

    def test_bounds_preserve_exhaustive_repeated_character_pairs(self):
        labels = ['xyzuv' + ''.join(chars) for length in (4, 5, 6)
                  for chars in product('ab', repeat=length)]
        index = ApproximateIndex(Catalog(streets=labels))
        checked = Counter()
        for form in index._forms:
            for query in labels:
                distance = osa_distance_reference(query, form.folded_text)
                for radius in (1, 2):
                    if distance <= radius:
                        self.assertTrue(passes_edit_bounds(query, Counter(query), form, radius),
                                        (query, form.folded_text, radius))
                        found = {candidate.form_id
                                 for key in partition_keys(query, form.length, radius, 'street')
                                 for candidate in index.partitions.get(key, ())}
                        self.assertIn(form.form_id, found, (query, form.folded_text, radius))
                        selected = {candidate.form_id
                                    for group in candidate_groups(index, query, form.length, radius, ('street',))
                                    for candidate in group}
                        self.assertIn(form.form_id, selected, (query, form.folded_text, radius))
                        checked[radius] += 1
        self.assertGreater(checked[1], 500)
        self.assertGreater(checked[2], 4000)

    def test_required_indels_allow_skipping_common_blocks(self):
        query = 'abcdefghijklmno'
        address = 'Đường ' + query + ', Hà Nội'
        for delta in (-2, -1, 1, 2):
            winner = query[:delta] if delta < 0 else query + 'uv'[:delta]
            competitor = query[-delta:] if delta < 0 else query + 'xy'[:delta]
            length = len(winner)
            first_block = query[:length // 5]
            decoys = [first_block + ''.join(chars) + 'z' * (length - len(first_block) - 4)
                      for chars in product('wxyz', repeat=4)]
            labels = decoys + [winner]
            with self.subTest(delta=delta):
                index = ApproximateIndex(Catalog(streets=labels))
                old_visits = sum(len(index.partitions.get(key, ()))
                                 for key in partition_keys(query, length, 2, 'street'))
                self.assertGreater(old_visits, 256)
                groups = candidate_groups(index, query, length, 2, ('street',))
                self.assertLessEqual(sum(map(len, groups)), 4)
                config = MatcherConfig(max_postings=10)
                result, trace = AddressMatcher(streets=labels, provinces=['Hà Nội'], config=config)\
                    .identify_with_trace(address)
                self.assertEqual(result, dict(street=winner, ward=None, province='Hà Nội'))
                self.assertFalse(trace['budgets']['exhausted'])
                self.assertLessEqual(trace['budgets']['counts']['postings'], 4)
                self.assertEqual(AddressMatcher(streets=labels[::-1], provinces=['Hà Nội'], config=config)
                                 .identify_with_trace(address), (result, trace))
                result, trace = AddressMatcher(streets=labels + [competitor], config=config)\
                    .identify_with_trace('Đường ' + query)
                self.assertIsNone(result['street'])
                self.assertFalse(trace['budgets']['exhausted'])
                for limited in (MatcherConfig(max_postings=1), MatcherConfig(max_verifications=1),
                                MatcherConfig(max_candidates_per_span=1)):
                    result, trace = AddressMatcher(streets=labels + [competitor], provinces=['Hà Nội'],
                                                  config=limited).identify_with_trace(address)
                    self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
                    self.assertTrue(trace['budgets']['exhausted'])
                    for name, count in trace['budgets']['counts'].items():
                        self.assertLessEqual(count, trace['budgets']['limits'][name])

    def test_block_selection_preserves_each_field_and_empty_blocks(self):
        labels = ['abcdefghijklmno', 'abcabcabc', 'ababa']
        index = ApproximateIndex(Catalog(streets=labels, wards=labels, provinces=labels))
        fields = ('street', 'ward', 'province')
        for label in labels:
            for query in one_edit(label):
                for radius in (1, 2) if len(label) >= 9 else (1,):
                    groups = candidate_groups(index, query, len(label), radius, fields)
                    found = {form.form_id for group in groups for form in group}
                    expected = {form.form_id for form in index._forms if form.length == len(label)
                                and osa_distance_reference(query, form.folded_text) <= radius}
                    self.assertTrue(expected <= found, (query, label, radius))
                    self.assertLessEqual(sum(map(len, groups)), len(index.length_buckets[len(label)]))
        self.assertEqual(candidate_groups(index, 'zzzzzz', 5, 1, fields), [])
        self.assertEqual(candidate_groups(index, 'zzzzzzzz', 5, 1, fields), ())

    def test_unaffordable_block_shifts_do_not_consume_posting_budget(self):
        # Equal-length one-edit matches cannot shift an intact block: doing so
        # requires both an insertion and a deletion. The old +/-radius lookup
        # visited every decoy's first block ('bc' at query offset 1).
        decoys = ['bc' + ''.join(chars) + 'zz' for chars in product('wxyz', repeat=4)]
        winner = 'abcdefgi'
        labels = decoys + [winner]
        address = 'Đường abcdefgh, Hà Nội'
        config = MatcherConfig(max_postings=10)
        matcher = AddressMatcher(streets=labels, provinces=['Hà Nội'], config=config)
        result, trace = matcher.identify_with_trace(address)
        self.assertEqual(result, dict(street=winner, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        self.assertLess(trace['budgets']['counts']['postings'], 10)
        self.assertEqual(AddressMatcher(streets=labels[::-1], provinces=['Hà Nội'], config=config)
                         .identify_with_trace(address), (result, trace))
        ambiguous = AddressMatcher(streets=labels + ['abcdefgk'], config=config)
        result, trace = ambiguous.identify_with_trace('Đường abcdefgh')
        self.assertIsNone(result['street'])
        self.assertFalse(trace['budgets']['exhausted'])
        limited = AddressMatcher(streets=labels, provinces=['Hà Nội'],
                                 config=MatcherConfig(max_postings=1))
        result, trace = limited.identify_with_trace(address)
        self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
        self.assertTrue(trace['budgets']['exhausted'])
        self.assertEqual(trace['budgets']['counts']['postings'], 1)

    def test_dense_impossible_neighbours_do_not_exhaust_the_shortlist(self):
        query = 'abcdefghijklmno'
        decoys = []
        # Three distant substitutions preserve character counts. They used to
        # fill the shortlist despite being outside the supported edit radius.
        for positions in combinations(range(len(query)), 3):
            if min(positions[1] - positions[0], positions[2] - positions[1]) < 4:
                continue
            chars = [query[i] for i in positions]
            for rotation in (chars[1:] + chars[:1], chars[-1:] + chars[:-1]):
                label = list(query)
                for position, char in zip(positions, rotation):
                    label[position] = char
                decoys.append(''.join(label))
        self.assertGreater(len(decoys), 64)
        winner = 'abcdefghijklmnq'
        labels = decoys + [winner]
        address = 'Đường ' + query + ', Hà Nội'
        matcher = AddressMatcher(streets=labels, provinces=['Hà Nội'])
        result, trace = matcher.identify_with_trace(address)
        self.assertEqual(result, dict(street=winner, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        self.assertEqual(trace['budgets']['counts']['candidates_per_span'], 1)
        self.assertEqual(AddressMatcher(streets=labels[::-1], provinces=['Hà Nội'])
                         .identify_with_trace(address), (result, trace))
        ambiguous = AddressMatcher(streets=labels + ['abcdefghijklmnz'], provinces=['Hà Nội'])
        result, trace = ambiguous.identify_with_trace(address)
        self.assertIsNone(result['street'])
        self.assertFalse(trace['budgets']['exhausted'])
        for config in (MatcherConfig(max_postings=1), MatcherConfig(max_verifications=1),
                       MatcherConfig(max_candidates_per_span=1)):
            limited = AddressMatcher(streets=labels, provinces=['Hà Nội'], config=config)
            result, trace = limited.identify_with_trace(address)
            self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
            self.assertTrue(trace['budgets']['exhausted'])
            for name, count in trace['budgets']['counts'].items():
                self.assertLessEqual(count, trace['budgets']['limits'][name])

    def test_unaffordable_gram_shifts_do_not_fill_the_shortlist(self):
        query = 'abcdefghijklmno'
        decoys = []
        # Rotating three characters with a minimum gap of two needs three
        # edits. The old +/-2 gram search admitted 142 of these 242 names by
        # treating unaffordable shifts as unchanged text. At equal lengths,
        # an intact gram can shift only +/-1 within a two-edit budget.
        for positions in combinations(range(len(query)), 3):
            if min(positions[1] - positions[0], positions[2] - positions[1]) != 2:
                continue
            chars = [query[i] for i in positions]
            for rotation in (chars[1:] + chars[:1], chars[-1:] + chars[:-1]):
                label = list(query)
                for position, char in zip(positions, rotation):
                    label[position] = char
                decoys.append(''.join(label))
        self.assertEqual(len(decoys), 242)
        index = ApproximateIndex(Catalog(streets=decoys))
        for form in index._forms:
            self.assertEqual(osa_distance_reference(query, form.folded_text), 3)
            self.assertFalse(passes_edit_bounds(query, Counter(query), form, 2))

        winner = 'abcdefghijklmnq'
        labels = decoys + [winner]
        address = 'Đường ' + query + ', Hà Nội'
        result, trace = AddressMatcher(streets=labels, provinces=['Hà Nội']).identify_with_trace(address)
        self.assertEqual(result, dict(street=winner, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        self.assertEqual(trace['budgets']['counts']['candidates_per_span'], 1)
        self.assertEqual(AddressMatcher(streets=labels[::-1], provinces=['Hà Nội'])
                         .identify_with_trace(address), (result, trace))
        ambiguous = AddressMatcher(streets=labels + ['abcdefghijklmnz'], provinces=['Hà Nội'])
        result, trace = ambiguous.identify_with_trace(address)
        self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        for config in (MatcherConfig(max_postings=1), MatcherConfig(max_verifications=1),
                       MatcherConfig(max_candidates_per_span=1)):
            # Two real competitors must still respect all hard limits.
            limited = AddressMatcher(streets=labels + ['abcdefghijklmnz'],
                                     provinces=['Hà Nội'], config=config)
            result, trace = limited.identify_with_trace(address)
            self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
            self.assertTrue(trace['budgets']['exhausted'])
            for name, count in trace['budgets']['counts'].items():
                self.assertLessEqual(count, trace['budgets']['limits'][name])

    def test_character_deficits_limit_swap_footprints_in_dense_shortlists(self):
        query = 'abcdefghijklmno'
        decoys = []
        # Two new letters require two character-changing edits. There is no
        # budget left for the additional swap, even though its damaged region
        # can overlap a substitution's. Keep a gap of two to exercise both
        # gram and character footprints without relying on random fixtures.
        for first, second in combinations(range(len(query)), 2):
            for swap in range(len(query) - 1):
                if min(abs(swap - first), abs(swap - second),
                       abs(swap + 1 - first), abs(swap + 1 - second)) != 2:
                    continue
                chars = list(query)
                chars[first], chars[second] = 'x', 'y'
                chars[swap], chars[swap + 1] = chars[swap + 1], chars[swap]
                decoys.append(''.join(chars))
        self.assertEqual(len(decoys), 232)
        index = ApproximateIndex(Catalog(streets=decoys))
        self.assertTrue(all(osa_distance_reference(query, form.folded_text) == 3
                            for form in index._forms))
        # The old swap-sized allowances admitted 104; the tighter necessary
        # bound admits 14, which full OSA verification must still reject.
        self.assertEqual(sum(passes_edit_bounds(query, Counter(query), form, 2)
                             for form in index._forms), 14)
        winner = 'abcdefghijklmnq'
        labels = decoys + [winner]
        address = 'Đường ' + query + ', Hà Nội'
        result, trace = AddressMatcher(streets=labels, provinces=['Hà Nội']).identify_with_trace(address)
        self.assertEqual(result, dict(street=winner, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        self.assertEqual(trace['budgets']['counts']['verifications'], 15)
        self.assertEqual(AddressMatcher(streets=labels[::-1], provinces=['Hà Nội'])
                         .identify_with_trace(address), (result, trace))
        labels.append('abcdefghijklmnz')
        result, trace = AddressMatcher(streets=labels, provinces=['Hà Nội']).identify_with_trace(address)
        self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
        self.assertFalse(trace['budgets']['exhausted'])
        for config in (MatcherConfig(max_postings=1), MatcherConfig(max_verifications=1),
                       MatcherConfig(max_candidates_per_span=1)):
            result, trace = AddressMatcher(streets=labels, provinces=['Hà Nội'],
                                          config=config).identify_with_trace(address)
            self.assertEqual(result, dict(street=None, ward=None, province='Hà Nội'))
            self.assertTrue(trace['budgets']['exhausted'])
            for name, count in trace['budgets']['counts'].items():
                self.assertLessEqual(count, trace['budgets']['limits'][name])

    def test_count_aware_footprints_keep_every_two_edit_combination(self):
        source = 'abcdefghijklmno'
        # Balanced indels may preserve counts or resemble one substitution;
        # neither may be mistaken for requiring an actual substitution.
        queries = [
            'bcdefghijklmnoa',  # deletion + insertion, unchanged counts
            'bcdefghijklmnoz',  # deletion + insertion, changed counts
            'bacdefghijlkmno',  # two swaps
            'abzdefghijlkmno',  # substitution + swap
            'abzdefghijklmny',  # two substitutions
            'abzcdefghijlkmno',  # insertion + swap
            'abzcdefghijklmny',  # insertion + substitution
            'abdefghijlkmno',  # deletion + swap
            'abdefghijklmny',  # deletion + substitution
            'abzcdefghijklmnoy',  # two insertions
            'abdefghijlmno',  # two deletions
        ]
        source_form = ApproximateIndex(Catalog(streets=[source]))._forms[0]
        for query in queries:
            with self.subTest(query=query):
                self.assertEqual(osa_distance_reference(query, source), 2)
                self.assertTrue(passes_edit_bounds(query, Counter(query), source_form, 2))
                reverse_form = ApproximateIndex(Catalog(streets=[query]))._forms[0]
                self.assertTrue(passes_edit_bounds(source, Counter(source), reverse_form, 2))

    def test_partitions_and_bounds_preserve_all_supported_edit_operations(self):
        labels = ['ababa', 'abcabc', 'abcdabc', 'abcabcab', 'abcabcabc',
                  'abcdefghij', 'abc def ghi', 'nguyen thi minh khai']
        index = ApproximateIndex(Catalog(streets=labels))
        rng = random.Random(42)
        checked = Counter()
        for form in index._forms:
            text = form.folded_text
            queries = set(one_edit(text)) | {text}
            if len(text) >= 9:
                # Include swaps crossing every partition boundary, plus mixed
                # edits and repeated characters that defeat set-only bounds.
                for first in sorted(queries):
                    variants = list(one_edit(first))
                    queries.update(rng.sample(variants, min(12, len(variants))))
            for query in sorted(queries):
                radius = 1 if min(len(query), len(text)) < 9 else 2
                distance = osa_distance_reference(query, text)
                if len(query) < 5 or distance > radius:
                    continue
                checked[distance] += 1
                found = {candidate.form_id
                         for key in partition_keys(query, len(text), radius, 'street')
                         for candidate in index.partitions.get(key, ())}
                self.assertIn(form.form_id, found, (query, text, distance))
                selected = {candidate.form_id
                            for group in candidate_groups(index, query, len(text), radius, ('street',))
                            for candidate in group}
                self.assertIn(form.form_id, selected, (query, text, distance))
                self.assertTrue(passes_edit_bounds(query, Counter(query), form, radius),
                                (query, text, distance))
        self.assertGreater(checked[1], 100)
        self.assertGreater(checked[2], 1000)

    def test_verified_candidates_equal_brute_force_with_no_budget_truncation(self):
        rng = random.Random(108)
        labels = sorted({''.join(rng.choices('abcdef', k=rng.randrange(5, 15)))
                         for _ in range(180)})
        index = ApproximateIndex(Catalog(streets=labels))
        for max_edits in (1, 2, 3):
            config = MatcherConfig(max_edits=max_edits, max_postings=100000,
                                   max_candidates_per_span=1000, max_verifications=1000)
            for label in labels[::5]:
                query = rng.choice(list(one_edit(label))).strip()
                if len(query) < 5:
                    continue
                words = tuple(tokenize(query))
                query = ' '.join(word.folded for word in words)
                span = CandidateSpan(0, words[-1].end, words, query, True, 'street', None)
                _, verified, budget, _, _ = recover_fuzzy_candidates(([span], False, []), config, index)
                expected = {form.entry.canonical_label for form in index._forms
                            if 0 < osa_distance_reference(query, form.folded_text)
                            <= min(max_edits, 1 if min(len(query), form.length) < 9 else 2)}
                self.assertFalse(budget['exhausted'])
                self.assertEqual({candidate.label for candidate in verified}, expected)

    def test_literal_marker_prefix_keeps_longer_name_available(self):
        matcher = AddressMatcher(streets=['Phố Nguyễn Hùng Huy', 'Phố Nguyễn Hùng Huy Nam'])
        result, trace = matcher.identify_with_trace('Đường pho nguyen hung huy anm')
        self.assertEqual(result['street'], 'Phố Nguyễn Hùng Huy Nam')
        self.assertFalse(trace['budgets']['exhausted'])

    def test_ambiguity_and_order_invariance_after_pruning(self):
        labels = ['Nguyễn Thị Minh Khai', 'Nguyễn Thị Minh Khải', 'Minh Khai']
        address = 'Đường Nguyne Thi Minh Khai, Hà Nội'
        first = AddressMatcher(streets=labels, provinces=['Hà Nội']).identify_with_trace(address)
        second = AddressMatcher(streets=list(reversed(labels)), provinces=['Hà Nội']).identify_with_trace(address)
        self.assertEqual(first, second)
        self.assertEqual(first[0], dict(street=None, ward=None, province='Hà Nội'))
        self.assertFalse(first[1]['budgets']['exhausted'])
