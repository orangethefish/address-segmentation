"""Input-only regressions with the unmodified teacher v2 inventories."""

from pathlib import Path
import unicodedata
import unittest

from address_segmentation import AddressMatcher
from address_segmentation.model import MatcherConfig
from Group_01.Group_01 import Solution
from tools.evaluate_teacher_v2 import load_teacher_v2


class InputRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        inventories, _, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        cls.labels = {field + "s": labels for field, labels in inventories.items()}
        cls.matcher = AddressMatcher(**cls.labels)
        cls.solution = Solution(inventories["province"], inventories["ward"], inventories["street"])

    def check(self, address, street=None, ward=None, province=None):
        expected = dict(street=street, ward=ward, province=province)
        result, trace = self.matcher.identify_with_trace(address)
        self.assertEqual(result, expected, address)
        # The submission also guesses, but only in fields the strict matcher leaves empty.
        final = self.solution.process(address)
        self.assertEqual({k: final[k] for k, v in expected.items() if v}, {k: v for k, v in expected.items() if v}, address)
        for key, limit in trace["budgets"]["limits"].items():
            self.assertLessEqual(trace["budgets"]["counts"][key], limit)
        return trace

    def test_long_unclosed_note_and_repeated_exact_matches(self):
        note = "Lê Duẩn, Bồ Đề, Hà Nội (gần" + " " * 16000 + "X"
        for address in (note, note + ")"):
            self.check(address, "Lê Duẩn", "Bồ Đề", "Hà Nội")
        repeated = "".join(f"Lê Duẩn {i}, " for i in range(1000))
        self.check(repeated, "Lê Duẩn")

    def test_oversized_input_keeps_both_ends_and_source_offsets(self):
        head = "Đường Lê Duẩn, "
        tail = ", Phường Bồ Đề, Tỉnh Hưng Yên"
        for noise in ("a" * 1_000_000, "x/2" * 5000, "a" + "\u0315" * 8000 + "\u0300" * 8000,
                      " ".join(f"z{i}" for i in range(5000))):
            text = head + noise + tail
            trace = self.check(text, "Lê Duẩn", "Bồ Đề", "Hưng Yên")
            self.assertTrue(trace["budgets"]["exhaustion_flags"]["input_chars"])
            for stage in ("retrieved", "verified", "retained"):
                for candidate in trace[stage]:
                    self.assertIn(candidate["label"], text[slice(*candidate["span"])])
        self.check(head.rstrip() + "a" * 1500 + ",Bồ Đề,Hà Nội", "Lê Duẩn", "Bồ Đề", "Hà Nội")
        trace = self.check("a" * 500 + tail, None, "Bồ Đề", "Hưng Yên")
        self.assertTrue(trace["budgets"]["exhaustion_flags"]["token_chars"])
        # Never stitch together a name across discarded text.
        for size in (80, 5000):
            pad = " ".join(f"z{i}" for i in range(29))
            text = pad + " Lê " + " ".join(map(str, range(size))) + " Duẩn " + pad
            self.assertIsNone(self.solution.process(text)["street"])

    def test_glued_markers_do_not_hide_longer_names_or_codes(self):
        for address, street, ward, province in (
            ("123 Đường Võ Văn TruyệnPhường Quy Nhơn TâyTỉnh Hà Nội", "Võ Văn Truyện", "Quy Nhơn Tây", "Hà Nội"),
            ("123 Đường D3-5EPhường Tô HiệuTỉnh Ninh Bình", "D3-5E", "Tô Hiệu", "Ninh Bình"),
            ("123 Đường Quốc Lộ 4DPhuong Cao XanhTinh Thái Nguyên", "Quốc Lộ 4D", "Cao Xanh", "Thái Nguyên"),
            ("123 Đường Song HàoP. Quy Nhơn ĐôngTP. Bắc Ninh", "Song Hào", "Quy Nhơn Đông", "Bắc Ninh"),
            ("123 Đường Châu Văn ĐặngP. Hà Giang 1TP. Thanh Hóa", "Châu Văn Đặng", "Hà Giang 1", "Thanh Hóa"),
        ):
            self.check(address, street, ward, province)
        literal = AddressMatcher(streets=["AnPhường", "An"])
        self.assertEqual(literal.identify("Đường AnPhường")["street"], "AnPhường")

    def test_decomposed_glued_markers_retain_offsets(self):
        for text, street, ward, province in (
            ("123 Đường Thụy KhuêPhường Bồ ĐềTỉnh Tuyên Quang", "Thụy Khuê", "Bồ Đề", "Tuyên Quang"),
            ("Đường 3 Tháng 2Xã Lào CaiTỉnh Lào Cai", "3 Tháng 2", "Lào Cai", "Lào Cai"),
            ("123 Đường Số 4CPhường Phong DinhThành phố Đà Nẵng", "Số 4C", "Phong Dinh", "Đà Nẵng"),
        ):
            address = unicodedata.normalize("NFD", text)
            trace = self.check(address, street, ward, province)
            for c in trace["retained"]:
                self.assertIn(c["label"], unicodedata.normalize("NFC", address[slice(*c["span"])]))

    def test_landmark_does_not_hide_an_explicit_ward_or_move_its_span(self):
        text = "12 Lê Duẩn, gần trường ABC Phường Bồ Đề, Hà Nội"
        trace = self.check(text, "Lê Duẩn", "Bồ Đề", "Hà Nội")
        ward = next(c for c in trace["retained"] if c["field"] == "ward")
        self.assertEqual(text[slice(*ward["span"])], "Phường Bồ Đề")
        self.check("12 Lê Duẩn, đối diện Nguyễn Trãi, Hà Nội", "Lê Duẩn", None, "Hà Nội")

    def test_mixed_script_initials_respect_dictionary_literals(self):
        self.check("12 Lê Duẩn, Phường Bồ Đề, ТР. НСМ", "Lê Duẩn", "Bồ Đề", "Hồ Chí Minh")
        self.assertEqual(AddressMatcher(streets=["НСМ", "HCM"]).identify("Đường НСМ")["street"], "НСМ")

    def test_marked_known_words_are_not_rewritten_as_another_ward(self):
        for name, expected in (("Tân Định", None), ("Hà Đông", None),
                               ("Tân Nihn", "Tân Ninh"), ("Hạ Logn", "Hạ Long")):
            text = f"Đường Âu Cơ, Phường {name}, Tỉnh Hưng Yên"
            self.assertEqual(self.solution.process(text),
                             dict(street="Âu Cơ", ward=expected, province="Hưng Yên"))

    def test_retry_cannot_reuse_street_suffix_as_ward(self):
        for middle, ward in (("", None), (", Phường Bình Dương", "Bình Dương")):
            text = f"461 ại lộ Bình Dương{middle}, TPHồ Chí Minh"
            self.assertEqual(self.solution.process(text),
                             dict(street="Đại lộ Bình Dương", ward=ward, province="Hồ Chí Minh"))

    def test_missing_separators_and_edit_types(self):
        for address in (
            "123 Phạm Viết Cháhn Cẩm ệL Đà Nẵgn",
            "Đà Nẵng Cẩm Lệ Phạm Viết Cháhn",
            "123 Phạm Viết Chán Cẩm Lệ Đà Nẵng",
            "123 Phạm Viết Cháhnh Cẩm Lệ Đà Nẵng",
            "123 Phạm Viết Chánx Cẩm Lệ Đà Nẵng",
            "Hẻm 74/59 Phạm Viết Cháhn, Phường Cẩm Lệ, Đà Nẵng",
        ):
            self.check(address, "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        self.check("123 Chu Văn An Bình Dương Hồ Chí Minh", "Chu Văn An", "Bình Dương", "Hồ Chí Minh")
        self.check("12A Nguyễn Trãi, P. Bồ Đềe Hà Nội", "Nguyễn Trãi", "Bồ Đề", "Hà Nội")
        self.check("Hà Nội Hồng Hà Hồng Hà", "Hồng Hà", "Hồng Hà", "Hà Nội")

    def test_house_suffix_and_numeric_evidence(self):
        self.check("74/59 B 3 Thágn 2, Hải Châu, Thành phố Đà Nẵng", "3 Tháng 2", "Hải Châu", "Đà Nẵng")
        self.check("123 C 10, Phường Mường Lay, Tỉnh Điện Biên", "ĐC 10", "Mường Lay", "Điện Biên")
        self.check("Hẻm 12A ắc Lập 3, Thủy Xuân, Huế", "Đắc Lập 3", "Thủy Xuân", "Huế")
        self.check("Đường 3/2", "3 Tháng 2")
        self.check("Đ. CMT8", "Cách Mạng Tháng 8")
        self.check("123 ồng Bài 30, Hòa Khánh, Đà Nẵng", None, "Hòa Khánh", "Đà Nẵng")
        for address in ("53/2", "3/2", "Đường 3/2 3", "Đường 3 Tháng 3", "Đường ĐCD 6", "Đường Số 1 2", "Tổ 12"):
            self.check(address)

    def test_unpadded_street_codes(self):
        self.check("Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên", "ĐCD 05", "Mường Lay", "Điện Biên")
        for address in ("ĐCD 05", "Đường ĐCD 5", "DCD 5"):
            self.check(address, "ĐCD 05")
        for address in ("ĐX - 049", "ĐX - 49", "ĐX 49"):
            self.check(address, "ĐX - 049")
        for address in ("ĐCD 005", "ĐCD 50", "ĐCD 5/2", "ĐCD 5 2", "ĐCD 5-2", "ĐCD 5.2",
                        "Phường ĐCD 5", "ĐCD, 5", "Số 461 5"):
            self.check(address)

    def test_independent_places(self):
        self.check("ĐCD 5, Phường Cẩm Lệ, TP Hà Nội", "ĐCD 05", "Cẩm Lệ", "Hà Nội")
        self.check("ĐX - 49, Phường Mường Lay, TP Hồ Chí Minh", "ĐX - 049", "Mường Lay", "Hồ Chí Minh")
        self.check("Lê Duẩn, Phường Cẩm Lệ, Tỉnh Điện Biên", "Lê Duẩn", "Cẩm Lệ", "Điện Biên")

    def test_only_expand_verified_abbreviations_and_detached_codes(self):
        self.check("Ngõ Số 177 Đ. Quang Trung, Phường Quang Trung, Tỉnh Thanh Hóa",
                   "Ngõ Số 177 Đường Quang Trung", "Quang Trung", "Thanh Hóa")
        self.check("Ngõ Số 178 Đ. Quang Trung", "Quang Trung")
        self.check("76 Pham V Chanh, PC L, TPD N", "Phạm Viết Chánh")
        self.check("123 Đường 3 Tháng 2 700000, Phường Hải Châu, Thành phố Đà Nẵng",
                   "3 Tháng 2", "Hải Châu", "Đà Nẵng")
        self.check("Đường 3 Tháng 2 12, Hải Châu, Đà Nẵng", None, "Hải Châu", "Đà Nẵng")

    def test_markers_and_typing(self):
        for address in (
            "74/59Phạm Viết Chánh, Phường Cẩm Lệ, ThànhphốĐà Nẵng",
            "74/59 Phạm Viết Chánh/Phường Cẩm Lệ/T.P. Đà Nẵng",
            "Phạm Viết Cháhn - Cẩm Lệ - Đà Nẵng",
            "dduwowngf phamj vieets chanhs, phuwowngf caamr leej, thanhf phoos ddaf nawngx",
            "12 Phạm Viết Chánh, Phường Cẩm Lệ, TP Đà Nẵng (gần đường Quang Trung)",
        ):
            self.check(address, "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        self.check("P.Phố Hinế, Hưng Yên", ward="Phố Hiến", province="Hưng Yên")
        self.check("Hếu")
        self.check("TP Hếu", province="Huế")
        self.check("TP Hues", province="Huế")
        self.check("Phường Móng Ciá 1", ward="Móng Cái 1")
        self.check("123 inh Công Tráng", "Đinh Công Tráng")
        self.check("123 inh Cõng Tráng", "Đinh Cõng Tráng")
        self.check("123 inh cong trang")

    def test_mixed_typing_and_literal_words(self):
        self.check("12 Lê Duẩn, PhuongfCamLe, TP Hue61", "Lê Duẩn", "Cẩm Lệ", "Huế")
        self.check("123 Nguye4n Trãi, Phường muwowngf toong, Tỉnh Điện Biên",
                   "Nguyễn Trãi", "Mường Toong", "Điện Biên")
        self.check("12 UNIS Roads, Phường Tây Hồ, Thành phố Hà Nội", "UNIS Road", "Tây Hồ", "Hà Nội")

    def test_repetition_and_short_noise(self):
        self.check("12 Lê Duẩn, Phường Bồ Đề, " + ", ".join(["Hà Nội"] * 9),
                   "Lê Duẩn", "Bồ Đề", "Hà Nội")
        trace = self.check("a," * 128 + "123 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội",
                           "Lê Duẩn", "Bồ Đề", "Hà Nội")
        self.assertFalse(trace["budgets"]["exhausted"])

    def test_source_offsets_survive_segmentation(self):
        address = unicodedata.normalize("NFD", "123 Phạm Viết Cháhn Cẩm ệL Đà Nẵgn")
        trace = self.check(address, "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        spans = {c["field"]: unicodedata.normalize("NFC", address[slice(*c["span"])])
                 for c in trace["retained"] if c["path"] == "fuzzy"}
        self.assertEqual(spans, dict(street="Phạm Viết Cháhn", ward="Cẩm ệL", province="Đà Nẵgn"))

    def test_recovery_respects_disabled_features_and_limits(self):
        disabled = AddressMatcher(**self.labels, config=MatcherConfig(
            enable_fuzzy=False, enable_compact=False, enable_typing=False))
        self.assertIsNone(disabled.identify("123 ắc Lập 3")["street"])
        limited = AddressMatcher(**self.labels, config=MatcherConfig(max_fuzzy_spans=1))
        result, trace = limited.identify_with_trace("123 Phạm Viết Cháhn Cẩm ệL Đà Nẵng")
        self.assertTrue(trace["budgets"]["exhausted"])
        self.assertEqual(result, dict(street=None, ward=None, province="Đà Nẵng"))

    def test_one_separator_constrains_the_split(self):
        for text in (
            "123 Phạm Viết Chánh Cẩm ệL, Đà Nẵng",
            "123 Phạm Viết Chánh, Cẩm ệL Đà Nẵng",
            "123 Phạm Viết Cháhn Cẩm Lệ; Đà Nẵng",
            "123 Phạm Viết Chánh\nCẩm Lệ Đà Nẵgn",
            "Đà Nẵng, Cẩm ệL Phạm Viết Chánh",
        ):
            with self.subTest(text=text):
                self.check(text, "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        self.check("123 Phúc Xá Hồng àH, Hà Nội", "Phúc Xá", "Hồng Hà", "Hà Nội")
        self.check("123 Lê Duẩn, Thành phố Lào Cai", "Lê Duẩn", None, "Lào Cai")
        self.check("Đường Lê Duẩn, Thành phố Hà Nội", "Lê Duẩn", None, "Hà Nội")
        self.check("Phạm Viết, Chánh Cẩm Lệ Đà Nẵng", None, "Cẩm Lệ", "Đà Nẵng")

    def test_compact_names_still_require_verification(self):
        text = "123 PhạmViếtChánh CẩmLệ ĐàNẵng"
        trace = self.check(text, "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        self.assertEqual({c["path"] for c in trace["retained"]}, {"compact"})
        self.check("123 D3-5E BếnCát HồChíMinh", "D3-5E", "Bến Cát", "Hồ Chí Minh")
        self.check("PhạmViếtChánh CấmLệ ĐàNẵng", "Phạm Viết Chánh", None, "Đà Nẵng")
        for enabled in (False, True):
            matcher = AddressMatcher(**self.labels, config=MatcherConfig(
                enable_compact=enabled, enable_fuzzy=False, enable_typing=False))
            self.assertEqual(matcher.identify(text)["ward"], "Cẩm Lệ" if enabled else None)
        limited = AddressMatcher(**self.labels, config=MatcherConfig(max_fuzzy_spans=1))
        result, trace = limited.identify_with_trace(text)
        self.assertTrue(trace["budgets"]["exhausted"])
        self.assertFalse(any(result.values()))

    def test_slashes_hyphens_and_attached_numbers(self):
        for text in ("Nguyễn Thị Minh Khai/Phường Quy Nhơn Nam, Tỉnh Gia Lai",
                     "Nguyễn Thị Minh Khai, Phường Quy Nhơn Nam/Tỉnh Gia Lai"):
            self.check(text, "Nguyễn Thị Minh Khai", "Quy Nhơn Nam", "Gia Lai")
        self.check("Hẻm 50Quang Trung, Phường Ninh Kiều, Thành phố Cần Thơ",
                   "Quang Trung", "Ninh Kiều", "Cần Thơ")
        self.check("Hẻm 103/4/2ALý Sơn, Phường Bồ Đề/Thành phố Hà Nội",
                   "Lý Sơn", "Bồ Đề", "Hà Nội")
        self.check("Số 74/59Nam Đặng Dung, Phường Long Xuyên, Tỉnh An Giang",
                   "Nam Đặng Dung", "Long Xuyên", "An Giang")
        self.check("ĐườngCầu Dứa - Phú Nông", "Cầu Dứa - Phú Nông")
        self.check("Số 74/59Cầu Dứa - Phú Nông", "Cầu Dứa - Phú Nông")
        self.check("Lô B5Lê Duẩn", "Lê Duẩn")
        self.check("Đường 12A/5")
        self.check("Đường 3/2-3")
        self.check("Đường3/2", "3 Tháng 2")
        self.check("Đường2/9", "2 Tháng 9")
        self.check("Đường\n12")
        self.check("Đường 12\n123", "12")
        for text in ("Đường ĐCD 05-2", "Đường ĐCD 05.2", "ĐườngĐCD 05-2", "Đường3/2 3"):
            self.check(text)

    def test_house_and_lot_codes_do_not_win_as_streets(self):
        for text in ("Số 4A Đường le duan", "Số 4A Lê Duẩn", "Số 4C Đường Lê Duẩnn", "Lô B5 Lê Duẩn"):
            self.check(text, "Lê Duẩn")
        for text in ("Đường Số 4A", "21 Số 4A", "12ASố 4A"):
            self.check(text, "Số 4A")
        self.check("Đường B5", "B5")

    def test_initials_ties_and_literal_priority(self):
        trace = self.check("76 Pham V Chanh, PC L, TPD N", "Phạm Viết Chánh")
        self.assertEqual(trace["selection"]["ambiguous_fields"], ["province", "ward"])
        self.check("76 Pham V Chanh, PCam L, TPDa N", "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng")
        self.check("PHU AN", ward="Phú An")
        self.check("hem3 85 le6 hu7u4 trac1", "Lê Hữu Trác")
        self.check("duong le duan va pham viet chanh")
        self.check("Đường Lê Duẩn và Nguyễn Trãi")
        self.check("Đường Lê Duẩn & Phạm Viết Chánh")

    def test_long_inputs_retain_offsets_and_independent_names(self):
        tail = "Đường Lê Duẩn, Phường Cẩm Lệ, Thành phố Đà Nẵng"
        for prefix in ("tầng che khu tạm; " * 1024, " ".join(f"z{i}" for i in range(300)) + ", "):
            address = prefix + tail
            trace = self.check(address, "Lê Duẩn", "Cẩm Lệ", "Đà Nẵng")
            street = next(c for c in trace["retained"] if c["field"] == "street")
            self.assertEqual(address[slice(*street["span"])], "Đường Lê Duẩn")
        self.assertTrue(trace["budgets"]["exhaustion_flags"]["input_tokens"])
