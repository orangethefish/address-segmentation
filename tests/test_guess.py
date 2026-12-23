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


class GuessTests(unittest.TestCase):
    def test_guess_and_missing_fields(self):
        root = Path(__file__).resolve().parents[1]
        labels, _, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        solution = Solution(labels["province"], labels["ward"], labels["street"])
        for address, expected in CASES.items():
            with self.subTest(address=address):
                result = solution.process(address)
                self.assertEqual((result["street"], result["ward"], result["province"]), expected)


if __name__ == "__main__":
    unittest.main()
