"""Checks on the probe generator, independent of matcher accuracy."""

from copy import deepcopy
from pathlib import Path
import unittest

from tools.evaluate_teacher_v2 import load_teacher_v2, score_teacher_v2
from tools.probe_teacher_v2 import (
    boundary_groups, build_groups, compare_groups, input_hash, recombined_groups, telex, transpose,
)


class TeacherProbeTests(unittest.TestCase):
    def test_recombined_covers_each_inventory_and_skips_ambiguous_forms(self):
        root = Path(__file__).resolve().parents[1]
        labels, cases, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        original = deepcopy(labels)
        groups = recombined_groups(cases, labels)
        self.assertEqual(groups, recombined_groups(cases, labels))
        self.assertEqual(labels, original)
        self.assertEqual(groups["public"], cases)
        for field, inventory in labels.items():
            self.assertEqual({case.expected[field] for case in groups["bare"]}, set(inventory))
        source = {c.id: c.expected for c in groups["bare"]}
        for name, group in groups.items():
            if name != "public":
                for case in group:
                    self.assertEqual(case.expected, source[case.id])
        small = dict(street=["Trần", "Trân", "Âu Cơ"], ward=["Bồ Đề"],
                     province=["Đà Nẵng", "Đồng Nai", "Huế", "Hồ Chí Minh"])
        filtered = recombined_groups([], small)
        self.assertEqual({c.expected["street"] for c in filtered["folded"]}, {"Âu Cơ"})
        self.assertEqual({c.expected["province"] for c in filtered["province_initials"]}, {"Hồ Chí Minh"})

    def test_boundary_scenarios_keep_the_source_labels(self):
        root = Path(__file__).resolve().parents[1]
        labels, cases, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        original = deepcopy(cases)
        groups = boundary_groups(cases, labels)
        self.assertEqual(original, cases)
        self.assertEqual(groups["public"], original)
        for label, case in zip(labels["street"], groups["joined_street"], strict=True):
            self.assertEqual(case.address, "Đường" + label)
            self.assertEqual(case.expected, dict(street=label, ward="", province=""))
        for name, group in groups.items():
            self.assertEqual(len(group), len({c.id for c in group}))
            if name != "joined_street":
                for case in group:
                    self.assertEqual(case.expected, original[int(case.id)-1].expected)
        self.assertEqual(groups["slash_second"][0].address,
                         "Đường Phạm Viết Chánh, Phường Cẩm Lệ/Thành phố Đà Nẵng")
        self.assertEqual(groups["comma_before_ward"][0].address, "123 Phạm Viết Chánh, Cẩm ệL Đà Nẵng")
        self.assertEqual(groups["attached_alley"][0].address,
                         "Hẻm 50Quang Trung, Phường Ninh Kiều, Thành phố Cần Thơ")
        self.assertNotIn("Nguyễn Du", [case.expected["street"] for case in groups["house_4A"]])

    def test_same_score_can_hide_a_regression(self):
        root = Path(__file__).resolve().parents[1]
        _, cases, source = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        group = cases[:1]
        case = group[0]

        def report(missing):
            predictions = {case.id: {**case.expected, missing: ""}}
            return {"source": source, "groups": {"public": {
                "input_sha256": input_hash(group),
                "metrics": score_teacher_v2(group, predictions, {})}}}

        before, after = report("street"), report("ward")
        diff = compare_groups({"public": group}, after, before)["public"]
        self.assertEqual(diff["gains"][0]["fields"], ["street"])
        self.assertEqual(diff["regressions"][0]["fields"], ["ward"])
        before["groups"]["public"]["input_sha256"] = input_hash(cases[1:2])
        with self.assertRaisesRegex(ValueError, "inputs differ"):
            compare_groups({"public": group}, after, before)

    def test_boundaries(self):
        self.assertEqual(transpose("Đồng Bài 3"), "Đồng Bià 3")
        self.assertEqual(transpose("ĐC 10"), "CĐ 10")
        self.assertEqual(transpose("B5"), "B5")
        self.assertEqual(telex("Chánh, 74/59"), "chanhs, 74/59")

    def test_public_sources_and_controls(self):
        root = Path(__file__).resolve().parents[1]
        _, cases, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        original = deepcopy(cases)
        groups = build_groups(cases)
        self.assertEqual(cases, original)
        self.assertEqual(groups["public"], original)
        sources = {case.id: case for case in original}
        for name, group in groups.items():
            self.assertEqual(len({case.id for case in group}), len(group))
            for i, case in enumerate(group):
                expected = sources[case.id].expected.copy()
                if name == "without_ward":
                    expected["ward"] = ""
                if name == "mixed_fields":
                    ward, province = original[(i + 1) % len(original)], original[i - 1]
                    expected.update(ward=ward.expected["ward"], province=province.expected["province"])
                    self.assertEqual(case.address.split(","), [original[i].address.split(",")[0],
                                                               ward.address.split(",")[1],
                                                               province.address.split(",")[2]])
                self.assertEqual(case.expected, expected)
        self.assertEqual(len(groups["mixed_fields"]), len(original))
        for control, variant in (("house_control", "attached_house"),
                                 ("initial_control", "lost_initial"),
                                 ("number_typo", "alley_typo")):
            self.assertEqual([c.id for c in groups[control]], [c.id for c in groups[variant]])
        # Removing the middle component must retain homonyms in both other slots.
        removed = {case.id: case.address for case in groups["without_ward"]}
        self.assertEqual(removed["10"], "Phố Lê Khôi, Tỉnh Lào Cai")
        self.assertEqual(removed["94"], "Ngõ 573 Đường Hồng Hà, Thành phố Hà Nội")

    def test_combined_inputs_keep_the_same_edits_and_house_number(self):
        root = Path(__file__).resolve().parents[1]
        _, cases, _ = load_teacher_v2(root / "teacher-info/v2_2_level_address")
        groups = build_groups(cases[:1])
        addresses = {name: group[0].address for name, group in groups.items()}
        self.assertEqual(addresses["house_slash_fields"], addresses["house_control"].replace(", ", "/"))
        self.assertTrue(addresses["house_slash_fields"].startswith("74/59 "))
        for name in ("typos_folded", "three_typos"):
            paired = "typos_folded_no_comma" if name == "typos_folded" else "typos_no_comma"
            self.assertEqual(addresses[paired], addresses[name].replace(",", ""))
        self.assertEqual(addresses["typos_folded"], "123 pham viet chahn, cam el, da nagn")
        self.assertEqual(addresses["bare_street_typo"], "123 Phạm Viết Cháhn Cẩm Lệ Đà Nẵng")
        self.assertEqual(addresses["bare_ward_typo"], "123 Phạm Viết Chánh Cẩm ệL Đà Nẵng")
        self.assertEqual(addresses["bare_province_typo"], "123 Phạm Viết Chánh Cẩm Lệ Đà Nẵgn")
