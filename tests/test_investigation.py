"""Behavioral regressions from INVESTIGATION.md's November 2026 audit."""
import random
import unittest

from address_segmentation import AddressMatcher
from address_segmentation.model import MatcherConfig
from benchmarks.generate import generate_recovery_cases, generate_synthetic_dictionaries


class InvestigationRegressions(unittest.TestCase):
    def test_explicit_markers_do_not_leak_to_other_fields(self):
        m = AddressMatcher(streets=['Lê Lợi', 'An', 'Hải Đông'],
                           wards=['Phường Hòa Bình'], provinces=['An Phú', 'Hà Nội'])
        for address, expected in [
            ('Phường An', dict(street=None, ward=None, province=None)),
            ('duong an phu', dict(street='An', ward=None, province=None)),
            ('Lê Lợi, Phường An, Hà Nội', dict(street='Lê Lợi', ward=None, province='Hà Nội')),
            ('Lê Lợi, Đường Hòa Bình, Hà Nội', dict(street='Lê Lợi', ward=None, province='Hà Nội')),
            ('Phường Hà Đông', dict(street=None, ward=None, province=None)),
        ]:
            with self.subTest(address=address):
                self.assertEqual(m.identify(address), expected)

    def test_joined_initials_and_typed_initials(self):
        m = AddressMatcher(streets=['Hồ Chí Minh'], wards=['Bến Thành', 'Cẩm Thanh'],
                           provinces=['Hồ Chí Minh', 'Cần Thơ', 'Hà Nội'])
        for address, field, label in [('TPHCM', 'province', 'Hồ Chí Minh'),
                                      ('TPHN', 'province', 'Hà Nội'),
                                      ('PBT', 'ward', 'Bến Thành'),
                                      ('P. CT', 'ward', 'Cẩm Thanh'),
                                      ('Đường HCM', 'street', 'Hồ Chí Minh')]:
            with self.subTest(address=address):
                self.assertEqual(m.identify(address), {f: label if f == field else None
                                                      for f in ('street', 'ward', 'province')})

    def test_noise_words_are_not_initials_or_joined_abbreviations(self):
        m = AddressMatcher(wards=['Phường Mỹ An Tây', 'Hương An', 'An Hải'],
                           provinces=['Đà Nẵng'])
        self.assertIsNone(m.identify('Mặt tiền')['ward'])
        self.assertIsNone(m.identify('Phường Hà Giang')['ward'])
        self.assertEqual(m.identify('Phường An Hia, Thành phố Đà Nẵng')['ward'], 'An Hải')

    def test_house_numbers_do_not_compete_with_streets(self):
        m = AddressMatcher(streets=['1', '12', 'Số 1', 'Lê Duẩn'])
        for address in ['12 Lê Duẩn', 'Số 1 Lê Duẩn', 'Ngõ 12 Lê Duẩn']:
            self.assertEqual(m.identify(address)['street'], 'Lê Duẩn')
        self.assertIsNone(m.identify('12 Phố Huế')['street'])
        self.assertEqual(m.identify('Đường 12')['street'], '12')
        self.assertEqual(m.identify('467 Số 1')['street'], 'Số 1')

    def test_complete_recovery_supersedes_contained_names(self):
        for streets, wards, address, field, expected in [
            (['Nguyễn Thị Minh Khai', 'Minh Khai'], [], 'Nguyne Thi Minh Khai', 'street', 'Nguyễn Thị Minh Khai'),
            (['Nguyễn Thị Minh Khai', 'Minh Khai'], [], 'Đường Nguyễn T. Minh Khai', 'street', 'Nguyễn Thị Minh Khai'),
            (['An Phú'], ['Phường An Phú Đông'], 'An Phú Dnog', 'ward', 'Phường An Phú Đông'),
            ([], ['Phường An Phú', 'Phường An Phú Đông'], 'Phường An Phú Đ.', 'ward', 'Phường An Phú Đông'),
        ]:
            with self.subTest(address=address):
                self.assertEqual(AddressMatcher(streets=streets, wards=wards).identify(address)[field], expected)

    def test_all_suspicious_prefixes_abstain_when_budget_exhausted(self):
        m = AddressMatcher(streets=['An Phú', 'An Phú Đông'], wards=['An Phú'],
                           config=MatcherConfig(max_postings=1))
        self.assertEqual(m.identify('An Phú Dnog'), dict(street=None, ward=None, province=None))

    def test_province_initials_require_uppercase_unaccented_evidence(self):
        m = AddressMatcher(provinces=['Nghệ An', 'An Giang', 'Hà Nội', 'Đà Nẵng', 'Hồ Chí Minh'])
        for address in ['Thành phố na giagn', 'Phường hpu na', 'Phường atn na',
                        'Phường uhong na', 'Phường rtung na', 'na', 'Na', 'NÁ', 'tp. hn']:
            with self.subTest(address=address):
                self.assertIsNone(m.identify(address)['province'])
        for address, label in [('NA', 'Nghệ An'), ('Tỉnh NA', 'Nghệ An'),
                               ('HN', 'Hà Nội'), ('tp. HN', 'Hà Nội'),
                               ('TPHN', 'Hà Nội'), ('TP. HCM', 'Hồ Chí Minh'),
                               ('ĐN', 'Đà Nẵng')]:
            with self.subTest(address=address):
                self.assertEqual(m.identify(address)['province'], label)
        # Casing restrictions apply to initials, not literal dictionary names.
        self.assertEqual(AddressMatcher(provinces=['Na']).identify('na')['province'], 'Na')
        self.assertIsNone(AddressMatcher(provinces=['Nghệ An', 'Nam Anh']).identify('NA')['province'])

    def test_embedded_marker_prefix_abstains_under_exhaustion(self):
        dictionaries = dict(streets=['Phố Nguyễn Hùng Huy', 'Phố Nguyễn Hùng Huy Nam', 'Lê Lợi'],
                            wards=['Phường Bến Thành'], provinces=['Hà Nội'])
        for config, damaged in [
            (MatcherConfig(max_postings=1), 'Đường pho nguyen hung huy anm'),
            (MatcherConfig(max_fuzzy_spans=1), 'Le Loj, Đường pho nguyen hung huy anm'),
            (MatcherConfig(enable_fuzzy=False, max_fuzzy_spans=1),
             'Le Loj, Đường pho nguyen hung huy anm'),
        ]:
            m = AddressMatcher(**dictionaries, config=config)
            for separator in [', ', '; ', '\n', ' ']:
                address = damaged + separator + 'Phường Bến Thành, Hà Nội'
                with self.subTest(config=config, address=address):
                    result, trace = m.identify_with_trace(address)
                    self.assertTrue(trace['budgets']['exhausted'])
                    self.assertEqual(result, dict(street=None, ward='Phường Bến Thành', province='Hà Nội'))
                    self.assertEqual(trace['selection']['rejection_reasons']['street'], 'budget_exhausted')
            # A separate complete occurrence of the same label still counts.
            address = damaged + ', Đường Phố Nguyễn Hùng Huy, Phường Bến Thành, Hà Nội'
            self.assertEqual(m.identify(address)['street'], 'Phố Nguyễn Hùng Huy')

    def test_incomplete_suffix_abstains_for_each_exhausted_budget(self):
        dictionaries = dict(streets=['Nguyễn Thị Minh Khai', 'Nguyễn Thị Minh Khải', 'Minh Khai', 'Lê Lợi'],
                            wards=['Phường Bến Thành'], provinces=['Hà Nội'])
        for config in [MatcherConfig(max_postings=1), MatcherConfig(max_verifications=1),
                       MatcherConfig(max_candidates_per_span=1), MatcherConfig(max_fuzzy_spans=1)]:
            m = AddressMatcher(**dictionaries, config=config)
            for damaged in ['Đường Nguyne Thi Minh Khai', 'ĐNguyne Thi Minh Khai']:
                address = 'Le Loj, ' + damaged + ', Phường Bến Thành, Hà Nội'
                with self.subTest(config=config, address=address):
                    result, trace = m.identify_with_trace(address)
                    self.assertTrue(trace['budgets']['exhausted'])
                    self.assertEqual(result, dict(street=None, ward='Phường Bến Thành', province='Hà Nội'))
                    for name, count in trace['budgets']['counts'].items():
                        self.assertLessEqual(count, trace['budgets']['limits'][name])
        m = AddressMatcher(**dictionaries, config=MatcherConfig(max_postings=1))
        # An independently marked name in the same comma-delimited component survives.
        self.assertEqual(m.identify('Le Loj Đường Minh Khai, Hà Nội')['street'], 'Minh Khai')

    def test_four_letter_compact_names(self):
        for label in ['Bồ Đề', 'An Xá', 'Cô Tô', 'Vỹ Dạ']:
            m = AddressMatcher(wards=[label])
            for address in [label.replace(' ', ''), 'Phường' + label.replace(' ', '')]:
                self.assertEqual(m.identify(address)['ward'], label)

    def test_street_markers_house_suffixes_and_districts(self):
        m = AddressMatcher(streets=['Lê Lợi', 'Hòa Bình'], wards=['Hoàn Kiếm'],
                           provinces=['Hòa Bình', 'Hà Nội'])
        for address in ['Phố Le Loj', 'Đg. Le Loj', '12A Le Loj', '103/4/2A Le Loj', 'ĐLE LOJ']:
            with self.subTest(address=address):
                self.assertEqual(m.identify(address)['street'], 'Lê Lợi')
        self.assertEqual(m.identify('Phố Hòa Bình')['street'], 'Hòa Bình')
        self.assertIsNone(m.identify('Quận Hoàn Kiếm, Thành phố Hà Nội')['ward'])
        self.assertEqual(m.identify('Thành phố Hà Nội')['province'], 'Hà Nội')

    def test_strong_uncontested_match_survives_top_k_noise(self):
        m = AddressMatcher(streets=['Lê Lợi', 'An Bình Cư', 'Bình An Nam'],
                           config=MatcherConfig(top_k=1))
        self.assertEqual(m.identify('ABC BAN, Đường Lê Lợi')['street'], 'Lê Lợi')
        self.assertIsNone(m.identify('An Bình Cư, Bình An Nam')['street'])

    def test_literal_street_alias_beats_marker_body_interpretation(self):
        m = AddressMatcher(streets=['Đường Hòa Bình', 'Phố Hòa Bình'])
        self.assertEqual(m.identify('Phố Hòa Bình')['street'], 'Phố Hòa Bình')
        self.assertEqual(m.identify('Đường Hòa Bình')['street'], 'Đường Hòa Bình')

    def test_public_dataset_still_matches_all_expected_labels(self):
        from pathlib import Path
        from tools.evaluate_teacher_v2 import load_teacher_v2
        source = Path(__file__).resolve().parents[1] / 'teacher-info/v2_2_level_address'
        dictionaries, cases, _ = load_teacher_v2(source)
        m = AddressMatcher(streets=dictionaries['street'], wards=dictionaries['ward'],
                           provinces=dictionaries['province'])
        for case in cases:
            with self.subTest(address=case.address):
                self.assertEqual(m.identify(case.address), case.expected)

    def test_scale_fuzzy_recovery(self):
        dictionaries = generate_synthetic_dictionaries(23800, 340, 34, random.Random(42))
        m = AddressMatcher(**dictionaries)
        cases = generate_recovery_cases(dictionaries)
        self.assertEqual(len(cases), 7)
        for case in cases:
            with self.subTest(address=case['address']):
                self.assertEqual(m.identify(case['address']), case['expected'])
        # Six broad-sweep diagnostics formerly needed increased budgets.
        # Repeated common partitions must also not regress earlier recoveries.
        for address, field, label in [
            ('Đường phốnguyễnngọclongtây', 'street', 'Phố Nguyễn Ngọc Long Tây'),
            ('ĐPho Nguyen Tan Sno', 'street', 'Phố Nguyễn Tấn Sơn'),
            ('Đường phoos nguyeenx taans sown', 'street', 'Phố Nguyễn Tấn Sơn'),
            ('Đường hpo nguyen quang hipe', 'street', 'Phố Nguyễn Quang Hiệp'),
            ('TTHiep Binh Phuco', 'ward', 'Thị trấn Hiệp Bình Phước'),
            ('Thị trấn hieepj binhf phuwowcs', 'ward', 'Thị trấn Hiệp Bình Phước'),
            ('Đường nguyen udy son nam', 'street', 'Nguyễn Duy Sơn Nam'),
            ('Đường nguyen hong nguyne', 'street', 'Nguyễn Hồng Nguyên'),
            # Positional bounds reject impossible neighbours before the cap.
            ('Đường gnuyen thu an', 'street', 'Nguyễn Thu An'),
            ('Đường gnuyen cong dta', 'street', 'Nguyễn Công Đạt'),
            ('ĐNguyen Trong Tma', 'street', 'Nguyễn Trọng Tâm'),
            ('Đường nguyen ngoc linh bca', 'street', 'Nguyễn Ngọc Linh Bắc'),
            ('Đường pho nguyen quoc tung noi dia', 'street', 'Phố Nguyễn Quốc Tùng Nối Dài'),
            # Length-aware block shifts leave enough postings for joined spans.
            ('ĐPho Nguyen Quang Hipe', 'street', 'Phố Nguyễn Quang Hiệp'),
            ('ĐPho Nguyen Dinh Nguyen Dogn', 'street', 'Phố Nguyễn Đình Nguyên Đông'),
            # Gram displacement bounds keep impossible forms out of the shortlist.
            ('Đường nguyen tuh an', 'street', 'Nguyễn Thu An'),
            ('ĐNguyen Hai Uv', 'street', 'Nguyễn Hải Vũ'),
            ('Đường gnuyen hong tona', 'street', 'Nguyễn Hồng Toàn'),
            ('Đường nguyen ngoc lihn bac', 'street', 'Nguyễn Ngọc Linh Bắc'),
            # Character deficits leave fewer swap-sized damage regions.
            ('Đường nguyen cnog dat', 'street', 'Nguyễn Công Đạt'),
            ('ĐNguyen Hong Uv', 'street', 'Nguyễn Hồng Vũ'),
            ('Đường nguyen huu linh abc', 'street', 'Nguyễn Hữu Linh Bắc'),
            ('Đường nguyen uhng truong nam', 'street', 'Nguyễn Hùng Trường Nam'),
            # Required indels let retrieval skip common partition blocks.
            ('Đường pho nguyen hung huy anm', 'street', 'Phố Nguyễn Hùng Huy Nam'),
            ('Đường pho nguyen ngoc dat abc', 'street', 'Phố Nguyễn Ngọc Đạt Bắc'),
            ('ĐNguyen Hai Son Nma', 'street', 'Nguyễn Hải Sơn Nam'),
            ('ĐPho Nguyen Duy Hoa Noi Dia', 'street', 'Phố Nguyễn Duy Hòa Nối Dài'),
            # A larger share of the shared candidate budget resolves dense spans.
            ('Đường nguyen vihn hoa', 'street', 'Nguyễn Vĩnh Hòa'),
            ('Đường nguyen cong dta', 'street', 'Nguyễn Công Đạt'),
            ('Đường nguyen hong taon', 'street', 'Nguyễn Hồng Toàn'),
        ]:
            with self.subTest(address=address):
                result, trace = m.identify_with_trace(address)
                self.assertEqual(result[field], label)
                self.assertFalse(trace['budgets']['exhausted'])
                for name, count in trace['budgets']['counts'].items():
                    self.assertLessEqual(count, trace['budgets']['limits'][name])
        # These now recover at default budgets; incomplete prefixes must still
        # abstain when an explicitly smaller posting budget truncates the search.
        limited = AddressMatcher(**dictionaries, config=MatcherConfig(max_postings=100))
        for address in ['Đường pho nguyen hung huy anm', 'Đường pho nguyen ngoc dat abc']:
            with self.subTest(address=address):
                result, trace = limited.identify_with_trace(address)
                self.assertTrue(trace['budgets']['exhausted'])
                self.assertIsNone(result['street'])
        # The fuzzy shortlist can use most of the shared 64-candidate budget
        # while leaving room for Telex/VNI and compact hypotheses.
        for address in ['Đường nguyen huu ahu', 'Đường nguyen vinh hao']:
            with self.subTest(address=address):
                _, trace = m.identify_with_trace(address)
                self.assertFalse(trace['budgets']['exhaustion_flags']['candidates_per_span'])
                self.assertLessEqual(trace['budgets']['counts']['candidates_per_span'], 64)
