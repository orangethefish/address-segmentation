"""Check diagnostic validity without asserting that every mutation is recoverable."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from address_segmentation import AddressMatcher
from address_segmentation.model import MatcherConfig
from tools.sweep_recovery import encode_typing, generate_probes, main, run_sweep


class RecoverySweepTests(unittest.TestCase):
    def test_encoders_preserve_shape_and_tone(self):
        for word, telex, vni in [("Lợi", "lowij", "lo7i5"), ("Đường", "dduwowngf", "d9u7o7ng2"),
                                 ("Huế", "huees", "hue61"), ("Hòa", "hoaf", "hoa2")]:
            self.assertEqual(encode_typing(word, "telex"), telex)
            self.assertEqual(encode_typing(word, "vni"), vni)

    def test_every_distinct_adjacent_swap_and_input_order_invariance(self):
        data = dict(streets=["Lê Lợi", "Số 1", "An Bình"], wards=[], provinces=[])
        probes, coverage = generate_probes(data)
        swapped = {p["address"] for p in probes if p["label"] == "Lê Lợi" and p["kind"] == "transposition"}
        self.assertEqual(swapped, {"Đường el loi", "Đường le oli", "Đường le lio"})
        self.assertEqual(coverage["excluded_labels_by_field"], {"street": 1})
        reversed_data = {key: list(reversed(values)) for key, values in data.items()}
        self.assertEqual(generate_probes(data, 1, 17), generate_probes(reversed_data, 1, 17))

    def test_collisions_are_flagged_without_using_predictions(self):
        data = dict(streets=["An Bình", "An Binh", "An Bihn"], wards=["Xã An Bình"], provinces=[])
        probes, _ = generate_probes(data)
        probe = next(p for p in probes if p["label"] == "An Bình" and p["address"] == "Đường an bihn")
        self.assertTrue(probe["source_body_collision"])
        self.assertEqual(probe["literal_alternatives"], ["An Bihn"])
        self.assertTrue(probe["multiple_generated_origins"])
        ward_controls = [p["address"] for p in probes if p["field"] == "ward" and p["kind"] == "exact-control"]
        self.assertEqual(ward_controls, ["Xã an bình"])

    def test_sampling_preserves_collisions_with_unselected_labels(self):
        data = dict(streets=["An Binh", "An Bình", "An Bính"], wards=["Bến Thành"], provinces=[])
        probes, coverage = generate_probes(data, per_bucket=1, seed=42)
        self.assertEqual(coverage["eligible_labels"], 4)
        self.assertEqual(coverage["selected_labels"], 2)
        streets = [p for p in probes if p["field"] == "street"]
        self.assertEqual(len({p["label"] for p in streets}), 1)
        self.assertTrue(all(p["source_body_collision"] for p in streets))
        self.assertEqual(generate_probes(data, 1, 42), generate_probes(
            {key: list(reversed(value)) for key, value in data.items()}, 1, 42))

    def test_outcomes_and_budget_counts_remain_separate_from_latency(self):
        data = dict(streets=["Lê Lợi", "An Bình", "An Bihn"], wards=[], provinces=[])
        probes, _ = generate_probes(data)
        chosen = [next(p for p in probes if p["label"] == label and p["address"] == address)
                  for label, address in [("Lê Lợi", "Đường lê lợi"), ("Lê Lợi", "Đường el loi"),
                                         ("An Bình", "Đường an bihn")]]
        matcher = AddressMatcher(**data, config=MatcherConfig(enable_fuzzy=False, enable_typing=False, enable_compact=False))
        with contextlib.redirect_stdout(io.StringIO()):
            report = run_sweep(matcher, chosen, repetitions=2)
        summary = report["summary"]
        self.assertEqual([summary[key] for key in ("recovered", "abstained", "other_label")], [1, 1, 1])
        self.assertEqual(summary["latency"]["count"], 6)
        self.assertEqual(summary["budget_exhausted"], 0)
        limited = AddressMatcher(**data, config=MatcherConfig(max_postings=1))
        with contextlib.redirect_stdout(io.StringIO()):
            exhausted = run_sweep(limited, chosen[1:2], repetitions=1)
        self.assertEqual(exhausted["summary"]["budget_exhausted"], 1)
        self.assertEqual(exhausted["summary"]["exhaustion_flags"]["postings"], 1)

    def test_cli_report_has_reproducible_inputs_and_measurement_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dictionary = root / "dictionary.json"
            dictionary.write_text(json.dumps(dict(streets=["Lê Lợi"], wards=[], provinces=[])), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--dictionary", str(dictionary), "--output-dir", str(root / "out"),
                                       "--repetitions", "1"]), 0)
            report = json.loads((root / "out/report.json").read_text())
            probes = [json.loads(line) for line in (root / "out/probes.jsonl").read_text().splitlines()]
            self.assertEqual(len(probes), report["summary"]["count"])
            self.assertEqual(report["metadata"]["coverage"]["selected_labels"], 1)
            self.assertEqual(len(report["metadata"]["probes_hash"]), 64)
            self.assertIn("excludes construction", report["metadata"]["timing"])


if __name__ == "__main__":
    unittest.main()
