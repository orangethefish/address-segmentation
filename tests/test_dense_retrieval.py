"""Lossless pruning checks against an independent, unbounded OSA oracle."""

from collections import Counter
import random
import unittest

from address_segmentation import AddressMatcher
from address_segmentation.approximate import (
    ApproximateIndex, CandidateSpan, partition_keys, passes_edit_bounds,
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
