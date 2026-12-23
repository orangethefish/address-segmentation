"""Closest-name recovery, and the regressions fixed together with it, on the teacher's lists."""

from pathlib import Path
import unittest

from Group_01.Group_01 import Solution
from tools.evaluate_teacher_v2 import load_teacher_v2

CASES = {
    # damaged, reordered, shortened or glued names
    "12 Âu Cơ, Cao Xajnh, Lào Cai": ("Âu Cơ", "Cao Xanh", "Lào Cai"),
    "42 U V Khiêm, Phường Bồ Đề, Hà Nội": ("Ung Văn Khiêm", "Bồ Đề", "Hà Nội"),
    "12 Âu Cơ, Phường Bồ Đề, Đ. Nai": ("Âu Cơ", "Bồ Đề", "Đồng Nai"),
    "345 12, Bồ Đề, Hà Nội": ("12", "Bồ Đề", "Hà Nội"),
    "12 đường nvc, Phường Bồ Đề, Hà Nội": ("Nguyễn Văn Cừ", "Bồ Đề", "Hà Nội"),
    "12 đường BT Ngô, P. qnb, tp hcm": ("Bùi Thiện Ngô", "Quy Nhơn Bắc", "Hồ Chí Minh"),
    "Số 10, Khu ĐT Mới, Phường Bồ Đề": (None, "Bồ Đề", None),
    "12 Dinh Cong Trang, Phuong Bo De, Ha Noi": ("Đinh Công Tráng", "Bồ Đề", "Hà Nội"),
    "12 Hùng Vương, Lào Cai": ("Hùng Vương", None, "Lào Cai"),
    # a stray s/f/r/x/j is not a tone; a longer name with a wrong accent is not its shorter part
    "12 Chu Văn An, Phường Bìnsh Lư, Tỉnh Gia Lai": ("Chu Văn An", "Bình Lư", "Gia Lai"),
    "445 Lê Lai, Phường Tay Nha Trang, Khánh Hòa": ("Lê Lai", "Tây Nha Trang", "Khánh Hòa"),
    "177 đường Hồ Sĩ Tân Tỉnh Lào Cai": ("Hồ Sĩ Tân", None, "Lào Cai"),
    # names outside the lists stay empty
    "12 Lê Duẩn, Phường Đa Kao, Hà Nội": ("Lê Duẩn", None, "Hà Nội"),
    "12 Âu Cơ, Quận Ba Đình, Hà Nội": ("Âu Cơ", None, "Hà Nội"),
    "123 Đường Lê Lai, Phường Hà Giang, Tỉnh Tuyên Quang": ("Lê Lai", None, "Tuyên Quang"),
    "12 Âu Cơ, Phường Bồ Đề, TT. Huế": ("Âu Cơ", "Bồ Đề", "Huế"),
    "": (None, None, None),
    None: (None, None, None),
}

SHORT_PROVINCES = {
    "Hồ Chí Minh": ("hcm", "tphcm", "tp hcm", "Tp.HCM", "TP. H.C.M", "T.P HCM", "HCMC", "SG", "sài gòn", "tp hcm, vn"),
    "Hà Nội": ("hn", "Hn", "tphn", "tp. hn", "H.N", "thủ đô Hà Nội", "thu do hn", "hn, việt nam"),
    "Đà Nẵng": ("đn", "DN", "tp dn", "TPĐN", "ĐNẵng"),
    "Huế": ("TTH", "tth", "TT. Huế", "Thừa Thiên Huế"),
    "Hải Phòng": ("hp", "tp.hp"), "Cần Thơ": ("ct", "tpct"),
    "Đồng Nai": ("tỉnh đn", "T.ĐN"), "Cà Mau": ("cm", "tỉnh cm"), "Thanh Hóa": ("T.TH", "tỉnh th"),
    None: ("", "P. T", "nan", "Tỉnh", "TP."),
}


class GuessTests(unittest.TestCase):
    def test_guess_and_missing_fields(self):
        root = Path(__file__).resolve().parents[1]
        labels, _, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        solution = Solution(labels["province"], labels["ward"], labels["street"])
        for address, expected in CASES.items():
            with self.subTest(address=address):
                result = solution.process(address)
                self.assertEqual((result["street"], result["ward"], result["province"]), expected)

    def test_short_provinces_at_the_end(self):
        root = Path(__file__).resolve().parents[1]
        labels, _, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        solution = Solution(labels["province"], labels["ward"], labels["street"])
        for province, forms in SHORT_PROVINCES.items():
            for form in forms:
                for address in (f"12 Âu Cơ, Phường Bồ Đề, {form}", f"12 Âu Cơ P. Bồ Đề {form}"):
                    with self.subTest(address=address):
                        self.assertEqual(solution.process(address),
                                         {"street": "Âu Cơ", "ward": "Bồ Đề", "province": province})
        without = Solution(["Cà Mau"], labels["ward"], labels["street"])  # only provinces in the given list
        self.assertIsNone(without.process("12 Âu Cơ, Phường Bồ Đề, tp hcm")["province"])


if __name__ == "__main__":
    unittest.main()
