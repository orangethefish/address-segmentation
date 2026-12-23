"""Exercise the exported matcher on abnormal strings and independently combined fields."""

import argparse
from itertools import combinations
import random
from time import perf_counter_ns
import tracemalloc
import unicodedata

from tools.benchmark_solution import MAX_LIMIT_NS, MEAN_LIMIT_NS, load_solution_class, timing_summary
from tools.evaluate_teacher_v2 import load_teacher_v2, validate_result
from tools.probe_teacher_v2 import recombined_groups


def extreme_inputs():
    head = "Đường Lê Duẩn, "
    tail = ", Phường Bồ Đề, Tỉnh Hưng Yên"
    for noise in (
        "a" * 1_000_000, "Đ" * 100_000, "x/2" * 5000,
        "a" + "\u0315" * 8000 + "\u0300" * 8000,
        " ".join(f"z{i}" for i in range(5000)), "(gần" + " " * 16_000 + "X",
        "".join(f"Lê Duẩn {i}, " for i in range(1500)),
    ):
        yield noise, None
        yield head + noise + tail, dict(street="Lê Duẩn", ward="Bồ Đề", province="Hưng Yên")
    for token in ("P. ", "Hà Nội, ", "nguyen van a, ", "Phường Nguyễn Trãiz, ", "x/2"):
        for n in (10, 39, 60, 160):
            yield token * n, None


def random_inputs(count, seed):
    rng = random.Random(seed)
    parts = ("Lê", "Duẩn", "Đường", "T.P.", "Đường3/2", "đ", "!", "\n", "/", "-", "phố", "Tỉnh",
             "Hà", "Quận", "Bồ", "Đề", "phường", "An", "Âu", "Cơ", "a", "123", "12X", "TP",
             "Phường", "HCM", "ß", "ﬀ", "\u0327", "\u0300", "A", "İ", "Nội", "Đà", "Nẵng", "Huế",
             "P.", "P", "Đ.", "1", "2", "X", "Lào", "Cai", "Cam", "xã", "d", "Tân", "\ud800", "\0")
    for _ in range(count):
        yield "".join(rng.choice(parts) + rng.choice((" ", ",", ", ", "", "/", ";"))
                      for _ in range(rng.randint(1, 18))), None


def joined_inputs(inventories):
    for case in recombined_groups([], inventories)["marked"]:
        for pattern in ("123 Đường {street}Phường {ward}Tỉnh {province}",
                        "123 Đường {street}P. {ward}TP. {province}",
                        "123 Đường {street}Phuong {ward}Tinh {province}"):
            yield pattern.format(**case.expected), case.expected


def repeated_names(labels):
    """Two separate occurrences can name two fields even if the labels coincide."""
    for first, second in combinations(labels, 2):
        for shared in sorted(labels[first] & labels[second]):
            expected = dict(street="Âu Cơ", ward="Bồ Đề", province="Đà Nẵng")
            expected[first] = expected[second] = shared
            for pattern in ("12 {street}, {ward}, {province}", "12 {street} {ward} {province}",
                            "Đường {street} Phường {ward} Tỉnh {province}",
                            "12 {street}P. {ward}TP. {province}", "12 {street}, P. {ward}, TP. {province}"):
                yield pattern.format(**expected), expected


def missing_fields(cases):
    for case in cases:
        parts = dict(zip(("street", "ward", "province"), case.address.split(", "), strict=True))
        for field in parts:
            yield ", ".join(v for k, v in parts.items() if k != field), {**case.expected, field: None}


def measure(name, solution, inputs, labels):
    times = []
    scored = wrong = 0
    for text, expected in inputs:
        start = perf_counter_ns()
        answer = solution.process(text)
        times.append(perf_counter_ns() - start)
        validate_result(answer)
        # process() catches exceptions. Repeat outside the timer to surface
        # internal failures even when an all-null prediction looks reasonable.
        if solution._matcher.identify(text) != answer:
            raise ValueError(f"Inconsistent result on {text[:100]!r}")
        if any(v is not None and v not in labels[k] for k, v in answer.items()):
            raise ValueError(f"Non-canonical output {answer!r}")
        if expected is None:
            continue
        scored += 1
        if answer != expected:
            wrong += 1
            if wrong <= 3:
                print(f"Mismatch on {text[:100]!r}, expected {expected!r}, received {answer!r}")
    stats = timing_summary(times)
    accuracy = f" correct={scored-wrong}/{scored}" if scored else ""
    print(f"{name} n={len(times)}{accuracy} mean={stats['mean_ns']/1e6:.3f} ms "
          f"p99={stats['p99_ns']/1e6:.3f} ms max={stats['maximum_ns']/1e6:.3f} ms", flush=True)
    return not wrong and stats["mean_ns"] <= MEAN_LIMIT_NS and stats["maximum_ns"] <= MAX_LIMIT_NS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", default="Group_01/Group_01.py")
    parser.add_argument("--fuzz", type=int, default=1000)
    args = parser.parse_args()
    inventories, _, _ = load_teacher_v2("teacher-info/v2_2_level_address")
    solution = load_solution_class(args.solution)(*(inventories[k] for k in ("province", "ward", "street")))
    labels = {k: set(v) for k, v in inventories.items()}
    extreme = list(extreme_inputs())
    ok = measure("extreme", solution, extreme * 5, labels)
    ok &= measure("joined", solution, joined_inputs(inventories), labels)
    marked = recombined_groups([], inventories, seed=197)["marked"]
    decomposed = ((unicodedata.normalize("NFD", c.address.replace(", ", "")), c.expected) for c in marked)
    ok &= measure("nfd", solution, decomposed, labels)
    ok &= measure("repeat", solution, repeated_names(labels), labels)
    ok &= measure("missing", solution, missing_fields(marked), labels)
    if args.fuzz > 0:
        ok &= measure("random", solution, random_inputs(args.fuzz, 88), labels)
    # Inputs and indexes already exist. Measure only additional Python allocations.
    tracemalloc.start()
    try:
        for text, _ in extreme:
            solution._matcher.identify(text)
        print(f"Extreme batch peak {tracemalloc.get_traced_memory()[1] / 1024:.1f} KiB")
    finally:
        tracemalloc.stop()
    return not ok


if __name__ == "__main__":
    raise SystemExit(main())
