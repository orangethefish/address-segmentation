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
        self.assertEqual(self.solution.process(address), {k: v or "" for k, v in expected.items()}, address)
        for key, limit in trace["budgets"]["limits"].items():
            self.assertLessEqual(trace["budgets"]["counts"][key], limit)
        return trace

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
