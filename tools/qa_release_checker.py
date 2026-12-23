"""Pre-release QA checker, corner-case fuzzer, runtime profiler, and histogram visualizer.

Run:
    python3 -m tools.qa_release_checker --output-dir reports/qa-release
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import asdict, dataclass
import json
from math import ceil
from pathlib import Path
import random
import re
import subprocess
import sys
from time import perf_counter_ns
import unicodedata
from typing import Any

from address_segmentation import AddressMatcher
from benchmarks.generate import generate_synthetic_cases, generate_synthetic_dictionaries
from tools.benchmark_solution import load_solution_class, stress_workload
from tools.evaluate_teacher_v2 import load_teacher_v2

ROOT = Path(__file__).resolve().parent.parent
TEACHER_DIR = ROOT / "teacher-info" / "v2_2_level_address"
TEMPLATE_NB = ROOT / "teacher-info" / "GettingStarted_v2.ipynb"
GROUP_PY = ROOT / "Group_01" / "Group_01.py"
GROUP_NB = ROOT / "Group_01" / "Group_01.ipynb"

MEAN_LIMIT_MS = 10.0
MAX_LIMIT_MS = 100.0


@dataclass(frozen=True)
class CornerCase:
    case_id: str
    category: str
    severity: str  # P0, P1, P2
    kind: str      # BUG, SUSPECT, AMBIGUOUS
    dict_key: str
    address: str
    expected: dict[str, str | None]
    note: str
    root_cause: str


def load_public_inventories() -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    provinces = (TEACHER_DIR / "public_list_province.txt").read_text(encoding="utf-8").strip().splitlines()
    wards = (TEACHER_DIR / "public_list_ward.txt").read_text(encoding="utf-8").strip().splitlines()
    streets = (TEACHER_DIR / "public_list_street.txt").read_text(encoding="utf-8").strip().splitlines()
    public_rows = json.loads((TEACHER_DIR / "public.json").read_text(encoding="utf-8"))
    return {"province": provinces, "ward": wards, "street": streets}, public_rows


def build_custom_dictionaries(public_inv: dict[str, list[str]]) -> dict[str, dict[str, list[str]]]:
    return {
        "public": public_inv,
        "ethnic": {
            "province": ["Lâm Đồng", "Đắk Lắk", "Gia Lai", "Bà Rịa - Vũng Tàu"],
            "ward": ["Thị trấn D'Ran", "Xã Ea H'leo", "Xã Đắk R'Lấp", "Xã K'Bang"],
            "street": ["Lê Lợi", "3/2", "30/4"],
        },
        "ethnic_no_apos": {
            "province": ["Đắk Lắk", "Gia Lai", "Lâm Đồng"],
            "ward": ["Xã Ea Hleo", "Xã KBang", "Xã Đắk Rlấp"],
            "street": ["Lê Lợi"],
        },
        "dac_khu": {
            "province": ["Thành phố Hồ Chí Minh", "An Giang"],
            "ward": ["Đặc khu Côn Đảo", "Đặc khu Phú Quốc", "Phường Sài Gòn"],
            "street": ["Lê Lợi", "Nguyễn Huệ"],
        },
        "hue_alt": {
            "province": ["Thành phố Huế", "Khánh Hòa"],
            "ward": ["Phường Thuận Hóa", "Phường Nha Trang"],
            "street": ["Lê Lợi", "Trần Hưng Đạo"],
        },
        "xadan": {
            "province": ["Hà Nội"],
            "ward": ["Phường Bến Thành"],
            "street": ["Xã Đàn", "Lê Lợi"],
        },
        "tone_tie": {
            "province": ["Hà Nội", "Khánh Hòa"],
            "ward": ["Phường An Hòa", "Phường An Hóa", "Phường An Bình", "Phường An Bình Đồng"],
            "street": ["Lê Lợi", "Trần Hưng Đạo"],
        },
        "roman_an": {
            "province": ["Thành phố Hồ Chí Minh"],
            "ward": ["Phường An", "Phường Bến Thành"],
            "street": ["Nguyễn Trãi"],
        },
        "cross_theft": {
            "province": ["Hà Nội"],
            "ward": ["Phường Nguyễn Trãi"],
            "street": ["Trần Hưng Đạo", "Nguyễn Trãi"],
        },
        "fastpath_so": {
            "province": ["Hà Nội"],
            "ward": ["Phường An", "Phường An Sơn"],
            "street": ["Lê Lợi"],
        },
        "fastpath_cross": {
            "province": ["Hà Nội"],
            "ward": ["Phường An", "Phường Hà", "Phường Bến Thành"],
            "street": ["An Hòa"],
        },
        "loanword_yersin": {
            "province": ["Hà Nội"],
            "ward": ["Phường Bến Thành"],
            "street": ["Lê Lợi", "Yersin"],
        },
        "short_len2": {
            "province": ["Hà Nội"],
            "ward": ["Phường Ỷ La"],
            "street": ["Ý Yên"],
        },
        "telex_ooo": {
            "province": ["Lạng Sơn"],
            "ward": ["Xã Boòng"],
            "street": ["Lê Lợi"],
        },
        "minh_khai": {
            "province": ["Thành phố Hồ Chí Minh"],
            "ward": ["Phường Bến Thành"],
            "street": ["Nguyễn Thị Minh Khai", "Minh Khai"],
        },
        "missing_ward_collision": {
            "province": ["Thành phố Đà Nẵng", "Hà Nội"],
            "ward": ["Quang Trung", "Bồ Đề"],
            "street": ["Quang Trung", "Lê Duẩn"],
        },
        "lang_conj": {
            "province": ["Hà Nội"],
            "ward": ["Phường Bến Thành"],
            "street": ["Đường Láng", "Trần Hưng Đạo"],
        },
        "vinh_nguyen": {
            "province": ["Huế"],
            "ward": ["Phường Vĩnh Nguyên"],
            "street": ["Lê Trọng Tấn", "Nguyễn Huệ"],
        },
        "ap_kp": {
            "province": ["Cần Thơ", "Thành phố Hồ Chí Minh"],
            "ward": ["Xã Hòa Phú", "Phường Bến Thành"],
            "street": [],
        },
        "legacy_3tier": {
            "province": ["Hà Nội", "Khánh Hòa", "Thành phố Hồ Chí Minh"],
            "ward": ["Hoàn Kiếm", "Nha Trang", "Phường Bến Thành"],
            "street": ["Lý Thường Kiệt", "Trần Phú", "Nguyễn Đình Chiểu"],
        },
        "initials_trap": {
            "province": ["Hà Nội", "Đồng Tháp", "Đắk Lắk"],
            "ward": ["Phường Dịch Vọng", "Phường Bến Thành"],
            "street": ["Lê Lợi"],
        },
    }


def build_corner_cases() -> list[CornerCase]:
    cases: list[CornerCase] = []

    def add(cid: str, cat: str, sev: str, kind: str, dkey: str, addr: str,
            street: str, ward: str, prov: str, note: str, cause: str) -> None:
        cases.append(CornerCase(
            case_id=cid, category=cat, severity=sev, kind=kind, dict_key=dkey,
            address=addr, expected={"street": street or None, "ward": ward or None, "province": prov or None},
            note=note, root_cause=cause,
        ))

    # --- Cat 1: Missing-field traps (khuyết trường) ---
    add("MF01_unlisted_ward_tan_dinh", "Cat1_MissingField_Traps", "P0", "BUG", "public",
        "12 inh Công Tráng, Phường Tân Định, Thành phố Hồ Chí Minh",
        "Đinh Công Tráng", "", "Hồ Chí Minh",
        "Unlisted ward 'Phường Tân Định' hallucinates 'Tân Ninh' via Stage D + dropped-Đ street fails",
        "approximate.py:549-566 & typing.py:180-205")
    add("MF02_unlisted_ward_ben_thanh", "Cat1_MissingField_Traps", "P1", "SUSPECT", "public",
        "12 Lê Duẩn, Phường Bến Thành, Thành phố Hồ Chí Minh",
        "Lê Duẩn", "", "Hồ Chí Minh",
        "Check if unlisted ward 'Phường Bến Thành' hallucinates any ward in public_list_ward",
        "approximate.py:549-566")
    add("MF03_unlisted_ward_da_kao", "Cat1_MissingField_Traps", "P1", "SUSPECT", "public",
        "12 Lê Duẩn, Phường Đa Kao, Thành phố Hồ Chí Minh",
        "Lê Duẩn", "", "Hồ Chí Minh",
        "Check if unlisted ward 'Phường Đa Kao' hallucinates any ward in public_list_ward",
        "approximate.py:549-566")
    add("MF04_unlisted_ward_hang_dao", "Cat1_MissingField_Traps", "P1", "SUSPECT", "public",
        "12 Lê Duẩn, Phường Hàng Đào, Thành phố Hà Nội",
        "Lê Duẩn", "", "Hà Nội",
        "Check if unlisted ward 'Phường Hàng Đào' hallucinates any ward",
        "approximate.py:549-566")
    add("MF05_unlisted_ward_roman_IV", "Cat1_MissingField_Traps", "P1", "BUG", "roman_an",
        "123 Nguyễn Trãi, Phường IV, Thành phố Hồ Chí Minh",
        "Nguyễn Trãi", "", "Thành phố Hồ Chí Minh",
        "Roman numeral 'Phường IV' (len=9) hallucinates 'Phường An' (cost=2, score=55.0)",
        "approximate.py:549-566")
    add("MF06_unlisted_ward_roman_IX", "Cat1_MissingField_Traps", "P1", "BUG", "roman_an",
        "123 Nguyễn Trãi, Phường IX, Thành phố Hồ Chí Minh",
        "Nguyễn Trãi", "", "Thành phố Hồ Chí Minh",
        "Roman numeral 'Phường IX' (len=9) hallucinates 'Phường An' (cost=2, score=55.0)",
        "approximate.py:549-566")
    add("MF07_unlisted_ward_ha_giang", "Cat1_MissingField_Traps", "P1", "BUG", "public",
        "123 Đường Lê Lai, Phường Hà Giang, Tỉnh Tuyên Quang",
        "Lê Lai", "", "Tuyên Quang",
        "Unlisted 'Phường Hà Giang' triggers 'Phường' + 'ha' body_initials -> hallucinates 'Hương An'",
        "retrieve.py:553-568")
    add("MF08_unlisted_street_ha_dong_cross", "Cat1_MissingField_Traps", "P1", "BUG", "public",
        "123 Đường An Lạc, Phường Hà Đông, Thành phố Hà Nội",
        "", "", "Hà Nội",
        "Unlisted street 'An Lạc' + unlisted 'Phường Hà Đông' -> 'Hà Đông' leaks into street 'Hải Đông'",
        "retrieve.py:512-551")
    add("MF09_missing_ward_street_only_quang_trung", "Cat1_MissingField_Traps", "P1", "BUG", "missing_ward_collision",
        "50 Quang Trung, Thành phố Đà Nẵng",
        "Quang Trung", "", "Thành phố Đà Nẵng",
        "Missing ward when 'Quang Trung' is in both streets and wards (ambiguity drops street to '')",
        "select.py:148-218")
    add("MF10_missing_ward_second_street_steals", "Cat1_MissingField_Traps", "P1", "BUG", "cross_theft",
        "123 Trần Hưng Đạo, gần Nguyễn Trãi, Hà Nội",
        "Trần Hưng Đạo", "", "Hà Nội",
        "Missing ward is stolen by second street 'Nguyễn Trãi' -> hallucinates ward 'Phường Nguyễn Trãi'",
        "select.py:148-175")
    add("MF11_missing_province_khu_dt_hallucinates", "Cat1_MissingField_Traps", "P1", "BUG", "initials_trap",
        "Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng",
        "", "Phường Dịch Vọng", "",
        "Missing province: 'ĐT' (Khu đô thị) matches province_initials -> hallucinates 'Đồng Tháp'",
        "retrieve.py:334-350")
    add("MF12_missing_province_dt_phone_hallucinates", "Cat1_MissingField_Traps", "P1", "BUG", "initials_trap",
        "123 Lê Lợi, Phường Bến Thành, ĐT 0901234567",
        "Lê Lợi", "Phường Bến Thành", "",
        "Missing province: 'ĐT' before phone number hallucinates 'Đồng Tháp'",
        "retrieve.py:334-350")
    add("MF13_khu_dt_ties_real_hn", "Cat1_MissingField_Traps", "P1", "BUG", "initials_trap",
        "Số 10, Khu ĐT Dịch Vọng, Phường Dịch Vọng, HN",
        "", "Phường Dịch Vọng", "Hà Nội",
        "'ĐT' (30.0) ties real 'HN' (30.0) -> drops valid province 'Hà Nội' to ''",
        "retrieve.py:334-350 & select.py:194-218")
    add("MF14_noise_mat_tien_hallucinates_ward", "Cat1_MissingField_Traps", "P1", "SUSPECT", "public",
        "Bán mặt tiền, Đường Phạm Viết Chánh, TP Đà Nẵng",
        "Phạm Viết Chánh", "", "Đà Nẵng",
        "Check if ordinary word 'mặt' triggers body_initials hallucination on ward",
        "retrieve.py:553-568")
    add("MF15_noise_nha_anh_hallucinates_street", "Cat1_MissingField_Traps", "P1", "SUSPECT", "public",
        "Nhà anh Nguyễn Văn B, Phường Cẩm Lệ, TP Đà Nẵng",
        "", "Cẩm Lệ", "Đà Nẵng",
        "Check if 'Nguyễn Văn B' falsely matches 'Nguyễn Văn Bé' in public_list_street",
        "retrieve.py:512-551")
    add("MF16_missing_all_delivery_noise", "Cat1_MissingField_Traps", "P2", "SUSPECT", "public",
        "Giao giờ hành chính, gọi trước 0901234567",
        "", "", "",
        "Pure delivery instruction with no address components should return all empty",
        "approximate.py & retrieve.py")
    add("MF17_missing_street_alley_only", "Cat1_MissingField_Traps", "P2", "SUSPECT", "public",
        "Hẻm 50, Phường Bồ Đề, Thành phố Hà Nội",
        "", "Bồ Đề", "Hà Nội",
        "Missing street with bare 'Hẻm 50' should not hallucinate a street",
        "retrieve.py")
    add("MF18_missing_ward_and_street_city_only", "Cat1_MissingField_Traps", "P1", "BUG", "public",
        "123 Lê Duẩn, Thành phố Lào Cai",
        "Lê Duẩn", "", "Lào Cai",
        "'Thành phố Lào Cai' when ward is missing: 'Lào Cai' exists in both ward & province; TP. marks province",
        "retrieve.py & select.py")

    # --- Cat 2: Teacher v2 generator patterns (dropped-Đ, spaced house suffix, attached house num) ---
    dropped_d_cases = [
        ("TV01_dropped_d_dac_lap_3", "210 ắc Lập 3, Phường Thủy Xuân, Thành phố Huế", "Đắc Lập 3", "Thủy Xuân", "Huế"),
        ("TV02_dropped_d_dong_thanh_1", "15 ông Thạnh 1, Phường Cẩm Lệ, Thành phố Đà Nẵng", "Đông Thạnh 1", "Cẩm Lệ", "Đà Nẵng"),
        ("TV03_dropped_d_dong_tra_1", "15 ông Trà 1, Phường Cẩm Lệ, Thành phố Đà Nẵng", "Đông Trà 1", "Cẩm Lệ", "Đà Nẵng"),
        ("TV04_dropped_d_dam_sen_22", "15 ầm Sen 22, Phường Cẩm Lệ, Thành phố Đà Nẵng", "Đầm Sen 22", "Cẩm Lệ", "Đà Nẵng"),
        ("TV05_dropped_d_dong_bai_3", "15 ồng Bài 3, Phường Cẩm Lệ, Thành phố Đà Nẵng", "Đồng Bài 3", "Cẩm Lệ", "Đà Nẵng"),
        ("TV06_dropped_d_dong_tri_2", "15 ồng Trí 2, Phường Cẩm Lệ, Thành phố Đà Nẵng", "Đồng Trí 2", "Cẩm Lệ", "Đà Nẵng"),
        ("TV07_dropped_d_dc_10", "15 C 10, Phường Mường Lay, Tỉnh Điện Biên", "ĐC 10", "Mường Lay", "Điện Biên"),
        ("TV08_dropped_d_dcd_05", "15 CD 05, Phường Mường Lay, Tỉnh Điện Biên", "ĐCD 05", "Mường Lay", "Điện Biên"),
        ("TV09_dropped_d_dx_049", "15 X - 049, Phường Mường Lay, Tỉnh Điện Biên", "ĐX - 049", "Mường Lay", "Điện Biên"),
        ("TV10_dropped_d_dinh_cong_trang", "12 inh Công Tráng, Phường Bồ Đề, Thành phố Hà Nội", "Đinh Công Tráng", "Bồ Đề", "Hà Nội"),
        ("TV11_dropped_d_dinh_cong_trang_tilde", "12 inh Cõng Tráng, Phường Bồ Đề, Thành phố Hà Nội", "Đinh Cõng Tráng", "Bồ Đề", "Hà Nội"),
    ]
    for cid, addr, st, wa, pr in dropped_d_cases:
        add(cid, "Cat2_Teacher_Generator_Patterns", "P0", "BUG", "public", addr, st, wa, pr,
            f"Teacher .lstrip('Đường ') pattern breaks on '{st}' (digits excluded from ApproximateIndex or folded tie)",
            "approximate.py:189 & catalog.py")

    add("TV12_spaced_house_suffix_74_59_B_compact", "Cat2_Teacher_Generator_Patterns", "P0", "BUG", "public",
        "74/59 B ÂuCơ, Phường Hồng Hà, Thành phố Hà Nội",
        "Âu Cơ", "Hồng Hà", "Hà Nội",
        "Spaced house suffix 'B' (public.json row 125 pattern) blocks recovery when 'Đường' is absent",
        "approximate.py:357")
    add("TV13_spaced_house_suffix_74_59_B_typo", "Cat2_Teacher_Generator_Patterns", "P0", "BUG", "public",
        "74/59 B Lê Laj, Phường Hồng Hà, Thành phố Hà Nội",
        "Lê Lai", "Hồng Hà", "Hà Nội",
        "Spaced house suffix 'B' blocks Telex/fuzzy recovery when 'Đường' is absent",
        "approximate.py:357")
    add("TV14_attached_house_num_123Le", "Cat2_Teacher_Generator_Patterns", "P1", "BUG", "public",
        "123Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Attached house number '123Lê' merges digits+letters in _token_spans",
        "normalize.py:79")
    add("TV15_attached_house_slash_56_33Pham", "Cat2_Teacher_Generator_Patterns", "P1", "BUG", "public",
        "56/33Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng",
        "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng",
        "Attached slash house number '56/33Phạm' merges into single unrecoverable token",
        "normalize.py:79-83")

    # --- Cat 3: Sub-address prefixes (Ngõ/Hẻm/Ngách/Kiệt/Lô/Tầng/Ấp/KP) + typo ---
    sub_cases = [
        ("SA01_ngach_34_9_typo", "public", "Ngách 34/9 Nguyễn Khắc Việtn, Phường Việt Hưng, Thành phố Hà Nội",
         "Nguyễn Khắc Viện", "Việt Hưng", "Hà Nội"),
        ("SA02_kiet_74_typo", "public", "Kiệt 74 Võ Văn Kiệtt, Phường An Hải, Thành phố Đà Nẵng",
         "Võ Văn Kiệt", "An Hải", "Đà Nẵng"),
        ("SA03_hem_122_typo", "public", "Hẻm 122 Nguyễn Thái Họcc, Phường Quy Nhơn, Tỉnh Gia Lai",
         "Nguyễn Thái Học", "Quy Nhơn", "Gia Lai"),
        ("SA04_ngo_76_typo", "public", "Ngõ 76 Yên Phuj, Phường Tây Hồ, Thành phố Hà Nội",
         "Yên Phụ", "Tây Hồ", "Hà Nội"),
        ("SA05_so_nha_56_typo", "public", "Số nhà 56 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội",
         "Lê Duẩn", "Bồ Đề", "Hà Nội"),
        ("SA06_tang_2_typo", "public", "Tầng 2 số 56 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng",
         "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng"),
        ("SA07_lo_a5_typo", "public", "Lô A5 Phạm Viết Chnáh, Phường Cẩm Lệ, Thành phố Đà Nẵng",
         "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng"),
        ("SA08_ap_3_typo", "ap_kp", "Ấp 3 Hòa Phuu, Cần Thơ",
         "", "Xã Hòa Phú", "Cần Thơ"),
        ("SA09_kp_2_typo", "ap_kp", "KP 2 Bến Thànhh, Thành phố Hồ Chí Minh",
         "", "Phường Bến Thành", "Thành phố Hồ Chí Minh"),
    ]
    for cid, dk, addr, st, wa, pr in sub_cases:
        add(cid, "Cat3_SubAddress_Prefixes", "P1", "BUG", dk, addr, st, wa, pr,
            "Sub-address prefix + number halts house-number stripping in extract_spans, leaving digits in span",
            "approximate.py:357-360,462")

    # --- Cat 4: Joined markers, multi-dot markers & embedded marker words ---
    add("MK01_multiword_joined_thanh_pho", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "Đường Phạm Viết Chánh, Phường Cẩm Lệ, ThànhphốĐà Nẵng",
        "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng",
        "Multiword marker joined internally ('ThànhphốĐà Nẵng') fails when province has_prefix=False",
        "retrieve.py:51-59,90-100")
    add("MK02_multiword_joined_can_tho", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "Hẻm 50 Quang Trung, Phường Ninh Kiều, ThànhphốCần Thơ",
        "Quang Trung", "Ninh Kiều", "Cần Thơ",
        "Multiword marker joined internally ('ThànhphốCần Thơ') fails",
        "retrieve.py:51-59,90-100")
    add("MK03_multiword_joined_thi_tran", "Cat4_Markers_And_Embedded", "P1", "BUG", "hue_alt",
        "12 Lê Lợi, ThịtrấnCửa Tùng, Khánh Hòa",
        "Lê Lợi", "", "Khánh Hòa",
        "Multiword ward marker 'Thịtrấn' joined internally fails to cut/strip",
        "retrieve.py:51-59")
    add("MK04_multidot_tp_lao_cai", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "Phố Lê Khôi, T.P. Lào Cai",
        "Lê Khôi", "", "Lào Cai",
        "Multi-dot 'T.P.' splits into ('t','p') -> trailing 'p' treated as ward marker, flipping province to ward!",
        "retrieve.py:222-281")
    add("MK05_multidot_tp_hn", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Bồ Đề, T.P. HN",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Multi-dot 'T.P. HN' fails province initials",
        "retrieve.py:222-281")
    add("MK06_alt_marker_ph_phg", "Cat4_Markers_And_Embedded", "P2", "BUG", "public",
        "12 Lê Duẩn, Phg Cẩm Lệe, Thành phố Đà Nẵng",
        "Lê Duẩn", "Cẩm Lệ", "Đà Nẵng",
        "Common abbreviation 'Phg' / 'Ph.' not in MARKER_ENDINGS",
        "retrieve.py:33-45")
    add("MK07_dac_khu_tier_2025", "Cat4_Markers_And_Embedded", "P2", "BUG", "dac_khu",
        "12 Lê Lợi, ĐK. Côn Đảo, TP. HCM",
        "Lê Lợi", "Đặc khu Côn Đảo", "Thành phố Hồ Chí Minh",
        "2025 'Đặc khu' / 'ĐK.' administrative type missing from WARD_PREFIX_PATTERNS",
        "catalog.py:31-41 & retrieve.py:33-45")
    add("MK08_tinh_hue_vs_tp_hue", "Cat4_Markers_And_Embedded", "P2", "BUG", "hue_alt",
        "10 Lê Lợi, Phường Thuận Hóa, Tỉnh Huế",
        "Lê Lợi", "Phường Thuận Hóa", "Thành phố Huế",
        "accepts_marker rejects 'Tỉnh' before 'Thành phố Huế'",
        "retrieve.py:206-214")
    add("MK09_joined_guard_phuong_an", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "12 Lê Duẩn, PHương An, Thành phố Huế",
        "Lê Duẩn", "Hương An", "Huế",
        "joined_markers guard (token.folded in MARKER_FIELD_BY_ENDING) blocks 'P' + 'Hương An'",
        "retrieve.py:76")
    add("MK10_embedded_marker_pho_hien", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Phố Hiếns, Tỉnh Hưng Yên",
        "Lê Duẩn", "Phố Hiến", "Hưng Yên",
        "Embedded 'Phố' in 'Phố Hiến' causes extract_spans to cut inside ward body",
        "approximate.py:342-352")
    add("MK11_embedded_abbreviated_duong", "Cat4_Markers_And_Embedded", "P1", "BUG", "public",
        "Ngõ Số 177 Đ. Quang Trung, Phường Quang Trung, Tỉnh Thanh Hóa",
        "Ngõ Số 177 Đường Quang Trung", "Quang Trung", "Thanh Hóa",
        "Embedded 'Đ.' inside canonical street name splits and drops 'Ngõ Số 177'",
        "retrieve.py & approximate.py:342-352")
    add("MK12_embedded_xa_dan_typo", "Cat4_Markers_And_Embedded", "P1", "BUG", "xadan",
        "123 Xã Đànn, Phường Bến Thành, Hà Nội",
        "Xã Đàn", "Phường Bến Thành", "Hà Nội",
        "'Xã' in street 'Xã Đànn' triggers ward marker cut in extract_spans",
        "approximate.py:342-352")
    add("MK13_joined_marker_abbrev_first_word", "Cat4_Markers_And_Embedded", "P1", "AMBIGUOUS", "public",
        "76 Pham V Chanh, PC L, TPD N",
        "Phạm Viết Chánh", "", "Đà Nẵng",
        "Three wards share these initials. DN is Đà Nẵng or Đồng Nai, and only Đà Nẵng is a TP.",
        "select.py:select_candidates")

    # --- Cat 5: Delimiters, Slashes, Hyphens, Comma-Less & Invisible Unicode ---
    add("DL01_unspaced_slash_sep", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Lê Duẩn/Bồ Đề/Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Unspaced '/' fuses 'Duẩn/Bồ' and 'Đề/Hà' into single tokens -> all empty!",
        "normalize.py:83")
    add("DL02_hyphen_sep_typo", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Pham Viet Chnah - Cam Le - Da Nang",
        "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng",
        "COMPONENT_SEPARATOR excludes ' - ', so typo span crosses component boundary",
        "approximate.py:41")
    add("DL03_pipe_sep_typo", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Pham Viet Chnah | Cam Le | Da Nang",
        "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng",
        "COMPONENT_SEPARATOR excludes '|', blocking street recovery",
        "approximate.py:41")
    add("DL04_dot_sep_typo", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Pham Viet Chnah. Cam Le. Da Nang",
        "Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng",
        "COMPONENT_SEPARATOR excludes '.', blocking street recovery",
        "approximate.py:41")
    add("DL05_cross_hyphen_false_exact", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "vinh_nguyen",
        "Phuong Vinh Nguyen - Hue",
        "", "Phường Vĩnh Nguyên", "Huế",
        "'-' is not a separator in retrieve.py:327 -> 'Nguyen - Hue' matches street 'Nguyễn Huệ' & kills province",
        "retrieve.py:327 & select.py:64-73")
    add("DL06_nocomma_markerless_typo", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 le duan bo de ha noj",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Comma-less marker-less input with province typo fails span extraction",
        "approximate.py:328-369")
    add("DL07_trailing_exact_not_trimmed", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Lê Duẩn, P. Bồ Đềe Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "extract_spans never trims trailing exact 'Hà Nội' from typo ward span",
        "approximate.py:365-369")
    add("DL08_zwsp_inside_word", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Lê\u200b Duẩn, Phường Bồ Đề, Thành phố Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "ZWSP U+200B inside word splits token and breaks exact/fuzzy matching",
        "normalize.py:71")
    add("DL09_zwsp_after_marker", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Lê Duẩn, P.\u200b Bồ Đề, Thành phố Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "ZWSP U+200B after 'P.' breaks is_valid_marker_delimiter",
        "retrieve.py:217-219")
    add("DL10_latin_eth_confusable", "Cat5_Delimiters_And_Unicode", "P1", "BUG", "public",
        "12 Ðiện Biên Phủ, Phường Thanh Khê, Ðà Nẵng",
        "Điện Biên Phủ", "Thanh Khê", "Đà Nẵng",
        "Latin Eth Ð (U+00D0) not folded to d in fold_accents (only đ U+0111 is folded)",
        "normalize.py:37")
    add("DL11_cyrillic_homoglyph", "Cat5_Delimiters_And_Unicode", "P2", "BUG", "public",
        "12 Lê Duẩn, Phường Bồ Đề, ТP. НN",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Cyrillic homoglyphs Т/Н defeat ASCII initials",
        "normalize.py:30-47")
    add("DL12_nfd_equal_ccc_order", "Cat5_Delimiters_And_Unicode", "P2", "BUG", "public",
        "12 Nguye\u0303\u0302n Trãi, Phường Bồ Đề, Thành phố Hà Nội",
        "Nguyễn Trãi", "Bồ Đề", "Hà Nội",
        "Equal-CCC NFD mark order (e + tilde + circumflex) stays unnormalized after NFC",
        "normalize.py:33,52")

    # --- Cat 6: Numeric streets, ethnic names & alphanumeric abbreviations ---
    add("NM01_slash_vs_thang_3_2", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "120 Đường 3/2, Phường Hải Châu, Thành phố Đà Nẵng",
        "3 Tháng 2", "Hải Châu", "Đà Nẵng",
        "Input '3/2' does not match canonical '3 Tháng 2' in public_list_street",
        "catalog.py & retrieve.py")
    add("NM02_hyphen_vs_slash_3_2", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "ethnic",
        "120 Đường 3-2, Xã Ea H'leo, Đắk Lắk",
        "3/2", "Xã Ea H'leo", "Đắk Lắk",
        "Hyphenated '3-2' splits into ('3','2') and misses '3/2'",
        "normalize.py:83")
    add("NM03_leading_zero_dcd_5", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "Số 461 ĐCD 5, Phường Mường Lay, Tỉnh Điện Biên",
        "ĐCD 05", "Mường Lay", "Điện Biên",
        "Numeric padding mismatch ('5' vs '05') fails on alphanumeric street",
        "retrieve.py & approximate.py:189")
    add("NM04_numeric_street_typo", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "123 Đường 3 Thangg 2, Phường Hải Châu, Thành phố Đà Nẵng",
        "3 Tháng 2", "Hải Châu", "Đà Nẵng",
        "Typo inside mixed-digit street '3 Thangg 2' is blocked by digit guard",
        "approximate.py:462-463")
    add("NM05_numeric_street_postal_code", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "123 Đường 3 Tháng 2 700000, Phường Hải Châu, Thành phố Đà Nẵng",
        "3 Tháng 2", "Hải Châu", "Đà Nẵng",
        "Trailing postal code '700000' triggers unfinished-numeric guard at retrieve.py:351",
        "retrieve.py:351-354")
    add("NM06_alnum_abbrev_ql13", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "123 QL13, Phường Bình Dương, Thành phố Hồ Chí Minh",
        "Quốc Lộ 13", "Bình Dương", "Hồ Chí Minh",
        "Alphanumeric abbreviation 'QL13' / 'QL 13' unsupported (isalpha() filter)",
        "catalog.py:221 & retrieve.py:528")
    add("NM07_alnum_abbrev_cmt8", "Cat6_Numeric_And_Ethnic", "P1", "BUG", "public",
        "123 CMT8, Phường Cẩm Lệ, Thành phố Đà Nẵng",
        "Cách Mạng Tháng 8", "Cẩm Lệ", "Đà Nẵng",
        "Alphanumeric abbreviation 'CMT8' unsupported",
        "catalog.py:221")
    add("NM08_ethnic_dran_no_apos", "Cat6_Numeric_And_Ethnic", "P2", "BUG", "ethnic",
        "12 Lê Lợi, TT. DRan, Lâm Đồng",
        "Lê Lợi", "Thị trấn D'Ran", "Lâm Đồng",
        "Apostrophe splits D'Ran -> 'dran' len=4 < 5 skipped by compact & fuzzy",
        "normalize.py:71 & approximate.py:462")
    add("NM09_ethnic_ea_hleo_apos_vs_no_apos", "Cat6_Numeric_And_Ethnic", "P2", "BUG", "ethnic_no_apos",
        "12 Lê Lợi, Xã Ea H'leo, Đắk Lắk",
        "Lê Lợi", "Xã Ea Hleo", "Đắk Lắk",
        "Apostrophe mismatch against no-apostrophe dict exceeds edit limit / blocked in compact",
        "typing.py:162 & approximate.py:549")

    # --- Cat 7: IME Telex/VNI, Loanwords, Short Names & Tone Placement ---
    add("TY01_loanword_unis_roads", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 UNIS Roads, Phường Tây Hồ, Thành phố Hà Nội",
        "UNIS Road", "Tây Hồ", "Hà Nội",
        "English street 'UNIS Road' + 's' blocked by contradicts_tone (treats 's' as sắc tone)",
        "typing.py:180-205")
    add("TY02_loanword_exports", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Exports, Phường Cẩm Lệ, Thành phố Đà Nẵng",
        "Export", "Cẩm Lệ", "Đà Nẵng",
        "English street 'Export' + 's' blocked by contradicts_tone",
        "typing.py:180-205")
    add("TY03_loanword_yersins", "Cat7_Typing_And_Loanwords", "P2", "BUG", "loanword_yersin",
        "123 Yersins, Phường Bến Thành, Hà Nội",
        "Yersin", "Phường Bến Thành", "Hà Nội",
        "Foreign street 'Yersin' + 's' blocked by contradicts_tone",
        "typing.py:180-205")
    add("TY04_short_telex_tp_hues", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Phú Xuân, TP. Hues",
        "Lê Duẩn", "Phú Xuân", "Huế",
        "Short <4-char typing 'Hues' skipped by TypingIndex len>=4 and fuzzy len>=5",
        "typing.py:99 & approximate.py:189")
    add("TY05_short_vni_tp_hue61", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Phú Xuân, TP. Hue61",
        "Lê Duẩn", "Phú Xuân", "Huế",
        "Short <4-char VNI 'Hue61' fails typing & digit-blocked in fuzzy",
        "typing.py:99 & approximate.py:463")
    add("TY06_short_len2_ys", "Cat7_Typing_And_Loanwords", "P2", "BUG", "short_len2",
        "123 Ys Yeen, Phường Ỷ La, Hà Nội",
        "Ý Yên", "Phường Ỷ La", "Hà Nội",
        "decode_token requires len(text) > 2, rejecting 2-char toned syllable 'Ys'",
        "typing.py:40")
    add("TY07_literal_oo_plus_telex_muong_toong", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường muwowngf toong, Tỉnh Điện Biên",
        "Lê Duẩn", "Mường Toong", "Điện Biên",
        "Literal 'oo' in 'Toong' is corrupted to 'ô' by SHAPES['telex'] in decode_token",
        "typing.py:44-47,62-64")
    add("TY08_telex_ooo_escape_boong", "Cat7_Typing_And_Loanwords", "P2", "BUG", "telex_ooo",
        "10 Lê Lợi, Xã Boooongf, Lạng Sơn",
        "Lê Lợi", "Xã Boòng", "Lạng Sơn",
        "text.replace('oo','ô') turns 'boooong' into 'bôoong'",
        "typing.py:44-47")
    add("TY09_telex_free_w_truong_son", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Đường Truongwf Sơn, Phường Cẩm Lệ, Thành phố Đà Nẵng",
        "Trường Sơn", "Cẩm Lệ", "Đà Nẵng",
        "Delayed/free-order 'w' ('Truongwf') fails typing & bypasses contradicts_tone",
        "typing.py:35-48")
    add("TY10_telex_standalone_w_tu", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "10 Lý Twj Trọng, Phường Bồ Đề, Thành phố Hà Nội",
        "Lý Tự Trọng", "Bồ Đề", "Hà Nội",
        "SHAPES['telex'] lacks standalone 'w' -> 'ư' ('Twj')",
        "typing.py:22-23")
    add("TY11_vni_mid_syllable_digits", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "123 Nguye4n Trãi, Phường Bồ Đề, Thành phố Hà Nội",
        "Nguyễn Trãi", "Bồ Đề", "Hà Nội",
        "Mid-syllable VNI digit ('Nguye4n') fails decode_token AND triggers digit guard in fuzzy",
        "typing.py:40 & approximate.py:463")
    add("TY12_combined_compact_plus_telex", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "12 Lê Duẩn, PhuongfCamLe, Thành phố Đà Nẵng",
        "Lê Duẩn", "Cẩm Lệ", "Đà Nẵng",
        "Combined compact (no spaces) + Telex/VNI cannot be decoded in a single pass",
        "typing.py:128-135")
    add("TY13_telex_marker_dduowngf", "Cat7_Typing_And_Loanwords", "P1", "BUG", "public",
        "10 Dduowngf Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "find_preceding_marker does not recognize Telex-typed marker 'Dduowngf'",
        "retrieve.py:222-281")
    add("TY14_old_vs_new_tone_tie", "Cat7_Typing_And_Loanwords", "P1", "BUG", "tone_tie",
        "10 Lê Lợi, Phường An Hoà, Khánh Hòa",
        "Lê Lợi", "Phường An Hòa", "Khánh Hòa",
        "Old-style 'Hoà' != 'Hòa' misses exact -> drops to folded and ties 'Phường An Hóa'",
        "normalize.py & retrieve.py")
    add("TY15_contradicts_tone_false_neg_mid", "Cat7_Typing_And_Loanwords", "P2", "BUG", "public",
        "12 Lê Duẩn, Phường Thuyr Xuân, Thành phố Huế",
        "Lê Duẩn", "Thủy Xuân", "Huế",
        "Check mid/end Telex tone behavior",
        "typing.py:180-205")

    # --- Cat 8: Selection traps, delivery notes & legacy 3-level ---
    add("SL01_delivery_note_marked_street", "Cat8_Selection_And_Legacy", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Bồ Đề, Thành phố Hà Nội (gần đường Quang Trung)",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "Parenthetical delivery note with marker ('đường Quang Trung'=120.0) beats bare real street ('Lê Duẩn'=100.0)",
        "retrieve.py:382 & select.py:160-175")
    add("SL02_delivery_note_province_vs_initials", "Cat8_Selection_And_Legacy", "P1", "BUG", "public",
        "12 Lê Duẩn, Phường Bồ Đề, TP. HCM (gửi từ Hà Nội)",
        "Lê Duẩn", "Bồ Đề", "Hồ Chí Minh",
        "Note bare 'Hà Nội' (100.0) beats 'TP. HCM' initials (60.0)",
        "retrieve.py:348 & select.py:160-175")
    add("SL03_legacy_district_hijacks_ward", "Cat8_Selection_And_Legacy", "P1", "BUG", "public",
        "12 Đường Lý Thường Kiệt, Phường Hàng Đào, Quận Hoàn Kiếm, Hà Nội",
        "Lý Thường Kiệt", "", "Hà Nội",
        "Unlisted abolished ward + old district 'Quận Hoàn Kiếm' -> check if Hoàn Kiếm hijacks ward",
        "retrieve.py:284-292")
    add("SL04_legacy_tp_nha_trang_hijacks", "Cat8_Selection_And_Legacy", "P1", "BUG", "legacy_3tier",
        "10 Trần Phú, TP. Nha Trang, Khánh Hòa",
        "Trần Phú", "", "Khánh Hòa",
        "Provincial city 'TP. Nha Trang' collides with ward 'Nha Trang'",
        "retrieve.py & select.py")
    add("SL05_folded_longer_kills_exact_shorter", "Cat8_Selection_And_Legacy", "P1", "BUG", "tone_tie",
        "123 Trần Hưng Đạo, Phường An Bình Đống, Hà Nội",
        "Trần Hưng Đạo", "Phường An Bình", "Hà Nội",
        "Folded longer 'Phường An Bình Đồng' (75.0) supersedes higher exact 'Phường An Bình' (125.0) despite tone mismatch",
        "select.py:64-73")
    add("SL06_conjunction_ampersand_asymmetry", "Cat8_Selection_And_Legacy", "P2", "BUG", "lang_conj",
        "Góc đường Láng & Trần Hưng Đạo, Hà Nội",
        "", "", "Hà Nội",
        "Conjunction '&' not propagated (only 'và'/'va'), so 'Đường Láng' wins instead of abstaining",
        "retrieve.py:610")
    add("SL07_conjunction_has_prefix_asymmetry", "Cat8_Selection_And_Legacy", "P2", "BUG", "lang_conj",
        "Góc đường Láng và Trần Hưng Đạo, Hà Nội",
        "", "", "Hà Nội",
        "has_prefix=+5.0 makes 'Đường Láng' (125.0) beat conjunction-propagated 'Trần Hưng Đạo' (120.0)",
        "retrieve.py:382,614-618")
    add("SL08_topk8_overflow_ties_prunes_field", "Cat8_Selection_And_Legacy", "P2", "BUG", "public",
        "12 Lê Duẩn, Phường Bồ Đề, " + ", ".join(["Hà Nội"] * 9),
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "9 identical 'Hà Nội' occurrences (> top_k=8) tie at top score and prune entire province field!",
        "select.py:120-132")

    # --- Cat 9: Fast-path premature skip & budget exhaustion ---
    add("FP01_fastpath_so_blocks_extension", "Cat9_FastPath_And_Budgets", "P1", "BUG", "fastpath_so",
        "123 Lê Lợi, Phường An Sơ, Hà Nội",
        "Lê Lợi", "Phường An Sơn", "Hà Nội",
        "token.folded=='so' is exempted in _is_full_exact_fast_path, skipping extension to 'Phường An Sơn'",
        "matcher.py:89-91")
    add("FP02_fastpath_crossfield_losers", "Cat9_FastPath_And_Budgets", "P1", "BUG", "fastpath_cross",
        "123 An Ha, Phường Bến Thành, Hà Nội",
        "An Hòa", "Phường Bến Thành", "Hà Nội",
        "Losing ward fragments 'Phường An' + 'Phường Hà' cover 'An Ha' -> fast path skips recovery of 'An Hòa'",
        "matcher.py:82-92")
    add("BG01_budget_128_spans_kills_fuzzy", "Cat9_FastPath_And_Budgets", "P1", "BUG", "public",
        "a," * 128 + "123 Lê Duẩnn, Phường Bồ Đề, Thành phố Hà Nội",
        "Lê Duẩn", "Bồ Đề", "Hà Nội",
        "128 dummy spans (302 chars) exhaust max_fuzzy_spans=128 and kill street recovery",
        "approximate.py:321 & matcher.py:235-237")
    add("BG02_short_name_telex_self_dos", "Cat9_FastPath_And_Budgets", "P1", "BUG", "public",
        "123 Kim Max, Phường Bồ Đề, Thành phố Hà Nội",
        "Kim Mã", "Bồ Đề", "Hà Nội",
        "Check if 6-char Telex 'Kim Max' hits candidates_per_span exhaustion on public dict",
        "approximate.py:514-518 & matcher.py:182-183")

    return cases


def run_contract_checks(
    public_inv: dict[str, list[str]],
    solution_cls: type,
    solution_path: Path,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    def rec(check_id: str, severity: str, status: str, detail: str, cause: str) -> None:
        findings.append({
            "check_id": check_id,
            "severity": severity,
            "status": status,  # CRASH, BUG, SUSPECT, PASS
            "detail": detail,
            "root_cause": cause,
        })

    # 1. Fatal Solution.__init__ checks (execute outside try/except in Cell 6!)
    init_probes = [
        ("INIT01_internal_blank_line", "P0",
         public_inv["province"], public_inv["ward"], ["Lê Duẩn", "", "Nguyễn Trãi"],
         "Blank line inside list_street crashes Solution.__init__ (0/10 fatal)"),
        ("INIT02_raw_public_list_street_unstripped", "P0",
         public_inv["province"], public_inv["ward"],
         (TEACHER_DIR / "public_list_street.txt").read_text(encoding="utf-8").splitlines(),
         "public_list_street.txt has leading blank line at row 0; unstripped splitlines() crashes __init__"),
        ("INIT03_punctuation_only_entry", "P0",
         public_inv["province"], public_inv["ward"], ["Lê Duẩn", "---"],
         "Punctuation-only entry '---' in dictionary crashes Solution.__init__"),
        ("INIT04_non_string_entry", "P0",
         public_inv["province"], public_inv["ward"], ["Lê Duẩn", None],
         "None inside dictionary list crashes Solution.__init__"),
    ]
    for cid, sev, p, w, s, msg in init_probes:
        try:
            solution_cls(p, w, s)
            rec(cid, sev, "PASS", msg + " -> survived", "catalog.py:133-148")
        except Exception as exc:
            rec(cid, sev, "CRASH", f"{msg} -> {type(exc).__name__}: {exc}", "catalog.py:133-148")

    # NFC vs NFD duplicate in same dictionary list
    sol_nfc_nfd = solution_cls(["Hà Nội"], ["Bồ Đề"], ["Nguyễn Trãi", unicodedata.normalize("NFD", "Nguyễn Trãi")])
    res_dup = sol_nfc_nfd.process("123 Nguyễn Trãi, Phường Bồ Đề, Hà Nội")
    if res_dup["street"] != "Nguyễn Trãi":
        rec("INIT05_nfc_nfd_duplicate_self_tie", "P1", "BUG",
            f"Duplicate NFC+NFD label in list_street self-ties to empty: {res_dup}",
            "catalog.py:172")
    else:
        rec("INIT05_nfc_nfd_duplicate_self_tie", "P1", "PASS", "Survived NFC+NFD duplicate", "catalog.py:172")

    # Whitespace-padded label preserved verbatim
    sol_ws = solution_cls([" Hà Nội "], ["Bồ Đề"], ["Lê Duẩn"])
    res_ws = sol_ws.process("123 Lê Duẩn, Phường Bồ Đề, Hà Nội")
    if res_ws["province"] == " Hà Nội ":
        rec("INIT06_whitespace_padded_label", "P2", "SUSPECT",
            "Leading/trailing whitespace in dictionary label is preserved verbatim (' Hà Nội ')",
            "catalog.py:189")

    # 2. Solution.process(s) robustness & contract checks
    sol = solution_cls(public_inv["province"], public_inv["ward"], public_inv["street"])
    for cid, bad_input in [
        ("PROC01_none_input", None),
        ("PROC02_int_input", 12345),
    ]:
        try:
            out = sol.process(bad_input)  # type: ignore[arg-type]
            rec(cid, "P2", "PASS", f"Handled {bad_input!r} -> {out}", "matcher.py:270")
        except Exception as exc:
            rec(cid, "P2", "SUSPECT", f"process({bad_input!r}) raises {type(exc).__name__}: {exc} (0/3 in Cell 6)", "matcher.py:270")

    for cid, s_input in [
        ("PROC03_empty_string", ""),
        ("PROC04_punct_only", ",,, ;;; ---"),
        ("PROC05_emoji_only", "🏠🚗📍"),
        ("PROC06_lone_surrogate", "123 Lê Duẩn \ud800, Phường Bồ Đề, Hà Nội"),
    ]:
        try:
            out = sol.process(s_input)
            ok_keys = set(out.keys()) == {"province", "ward", "street"} and all(v is None or isinstance(v, str) for v in out.values())
            rec(cid, "P1", "PASS" if ok_keys else "BUG", f"process({s_input!r}) -> {out}", "tools/build_submission.py:28-30")
        except Exception as exc:
            rec(cid, "P0", "CRASH", f"process({s_input!r}) crashed: {type(exc).__name__}: {exc}", "matcher.py")

    # Dict mutation safety (grader Cell 6 mutates returned dict)
    d1 = sol.process("Đường Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng")
    d1["province_normalized"] = "MUTATED"
    d1["province"] = "MUTATED"
    d2 = sol.process("Đường Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng")
    if d2 != {"street": "Phạm Viết Chánh", "ward": "Cẩm Lệ", "province": "Đà Nẵng"}:
        rec("PROC07_return_dict_mutation", "P0", "BUG", f"Mutated dict affected next call: {d2}", "matcher.py:274")
    else:
        rec("PROC07_return_dict_mutation", "P0", "PASS", "Fresh dict returned on every call", "matcher.py:274")

    # The private answers store null for a missing field, and None != ""
    missing = sol.process("")
    rec("PROC08_missing_is_none_contract", "P0",
        "PASS" if missing == dict.fromkeys(("street", "ward", "province")) else "BUG",
        f"Missing fields must be None: {missing}", "tools/build_submission.py")

    # 3. Notebook & standalone .py structure + isolated parity
    nb_path = solution_path if solution_path.suffix == ".ipynb" else GROUP_NB
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    tmpl = json.loads(TEMPLATE_NB.read_text(encoding="utf-8"))
    cells = nb["cells"]
    nb_issues = []
    if len(cells) != 7 or any(c["cell_type"] != "code" for c in cells):
        nb_issues.append(f"Expected 7 code cells, got {len(cells)}")
    if any(c.get("outputs") for c in cells) or any(c.get("execution_count") is not None for c in cells):
        nb_issues.append("Notebook outputs or execution_count not cleared")
    if [c["source"] for c in cells[-2:]] != [c["source"] for c in tmpl["cells"][-2:]]:
        nb_issues.append("Grader cells 6-7 differ from GettingStarted_v2.ipynb template")
    student_src = "\n".join("".join(c["source"]) for c in cells[:5])
    if "drive.mount" in student_src:
        nb_issues.append("Forbidden drive.mount detected")
    parsed = ast.parse(student_src)
    top_defs = [n.name for n in parsed.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    if top_defs != ["Solution"]:
        nb_issues.append(f"Top-level defs outside Solution: {top_defs}")
    rec("NB01_structure_and_grader_cells", "P0", "BUG" if nb_issues else "PASS",
        "; ".join(nb_issues) if nb_issues else "7 cells valid, outputs cleared, grader cells intact, all methods inside Solution",
        "Group_01/Group_01.ipynb")

    # Isolated execution parity test (outside repo sys.path)
    parity_driver = (
        "import importlib.util, json, runpy, sys, types\n"
        "assert importlib.util.find_spec('address_segmentation') is None\n"
        "py_cls = runpy.run_path(sys.argv[1])['Solution']\n"
        "nb = json.loads(open(sys.argv[2], encoding='utf-8').read())\n"
        "mod = types.ModuleType('nb_iso')\n"
        "sys.modules['nb_iso'] = mod\n"
        "for c in nb['cells'][:5]: exec(''.join(c['source']), mod.__dict__)\n"
        "data = json.load(sys.stdin)\n"
        "s1 = py_cls(data['p'], data['w'], data['s'])\n"
        "s2 = mod.Solution(data['p'], data['w'], data['s'])\n"
        "for addr in data['addrs']:\n"
        "    assert s1.process(addr) == s2.process(addr), addr\n"
    )
    payload = json.dumps({
        "p": public_inv["province"], "w": public_inv["ward"], "s": public_inv["street"],
        "addrs": ["Đường Phạm Viết Chánh, Phường Cẩm Lệ, Thành phố Đà Nẵng", "74/59 B ÂuCơ, Phường Hồng Hà, Thành phố Hà Nội", ""],
    })
    proc = subprocess.run(
        [sys.executable, "-I", "-S", "-c", parity_driver, str(GROUP_PY.resolve()), str(nb_path.resolve())],
        cwd="/tmp", input=payload, text=True, capture_output=True, check=False,
    )
    rec("NB02_isolated_py_ipynb_parity", "P0", "PASS" if proc.returncode == 0 else "BUG",
        "Isolated python -I -S parity passed" if proc.returncode == 0 else f"Parity failed: {proc.stderr}",
        "Group_01/Group_01.py & Group_01.ipynb")

    # Python 3.12 compatibility note for legacy prepared tests
    if sys.version_info < (3, 13):
        rec("ENV01_python312_test_prepared_error", "P2", "SUSPECT",
            f"Running on Python {sys.version.split()[0]}: legacy tools/compile_dictionary.py & prepared.py use marshal(..., allow_code=False) (Python 3.13+ only), causing 1 test error in tests/test_prepared.py",
            "tools/compile_dictionary.py:185 & address_segmentation/prepared.py:45")

    return findings


def evaluate_corner_cases(
    cases: list[CornerCase],
    dicts: dict[str, dict[str, list[str]]],
    solution_cls: type,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    solutions: dict[str, Any] = {}
    matchers: dict[str, AddressMatcher] = {}
    for key, d in dicts.items():
        solutions[key] = solution_cls(d["province"], d["ward"], d["street"])
        matchers[key] = AddressMatcher(streets=d["street"], wards=d["ward"], provinces=d["province"])

    results: list[dict[str, Any]] = []
    timings: list[dict[str, Any]] = []
    status_counts = {"BUG": 0, "SUSPECT_FAILED": 0, "AMBIGUOUS_FAILED": 0, "PASS": 0}

    for case in cases:
        sol = solutions[case.dict_key]
        t0 = perf_counter_ns()
        actual = sol.process(case.address)
        elapsed_ns = perf_counter_ns() - t0
        passed = actual == case.expected
        if passed:
            status_counts["PASS"] += 1
        elif case.kind == "BUG":
            status_counts["BUG"] += 1
        else:
            status_counts[case.kind + "_FAILED"] += 1

        results.append({
            **asdict(case),
            "actual": actual,
            "passed": passed,
            "elapsed_ms": elapsed_ns / 1_000_000.0,
        })
        timings.append({
            "workload": "qa_corner_cases",
            "case_id": case.case_id,
            "dict_key": case.dict_key,
            "address": case.address,
            "elapsed_ns": elapsed_ns,
            "elapsed_ms": elapsed_ns / 1_000_000.0,
            "passed": passed,
        })

    return results, timings, status_counts


def run_public_perturbations(
    public_inv: dict[str, list[str]],
    public_rows: list[dict[str, Any]],
    solution_cls: type,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sol = solution_cls(public_inv["province"], public_inv["ward"], public_inv["street"])
    rng = random.Random(42)

    def drop_component(addr: str, target: str) -> str:
        parts = [p.strip() for p in addr.split(",")]
        if len(parts) >= 3 and target.lower() in parts[-2].lower():
            return ", ".join(parts[:-2] + [parts[-1]])
        kept = [p for p in parts[:-1] if target.lower() not in p.lower()] + parts[-1:]
        return ", ".join(kept) if len(kept) < len(parts) else addr

    def replace_ward_with_unlisted(addr: str, idx: int) -> str:
        unlisted = ["Phường Tân Định", "Phường Bến Thành", "Phường Đa Kao", "Phường Hàng Đào", "Phường Tràng Tiền"]
        parts = [p.strip() for p in addr.split(",")]
        if len(parts) >= 3:
            parts[-2] = unlisted[idx % len(unlisted)]
        return ", ".join(parts)

    def add_alley_and_street_typo(addr: str, row: dict[str, Any]) -> str:
        st = row["result"]["street"]
        if len(st) >= 4:
            typo_st = st[:-1] + ("z" if st[-1] != "z" else "x")
        else:
            typo_st = st + "z"
        return f"Ngõ 12A {typo_st}, Phường {row['result']['ward']}, Tỉnh {row['result']['province']}"

    def telex_word(word: str, mid: bool) -> str:
        tones = {"\u0301": "s", "\u0300": "f", "\u0309": "r", "\u0303": "x", "\u0323": "j"}
        shapes = {"\u0302": None, "\u0306": "w", "\u031b": "w"}

        def encode_alpha(token: str) -> str:
            nfd = unicodedata.normalize("NFD", token)
            out: list[str] = []
            tone_ch = ""
            for ch in nfd:
                if ch in tones:
                    tone_ch = tones[ch]
                elif ch in shapes:
                    if shapes[ch]:
                        out.append(shapes[ch])
                    elif out:
                        out.append(out[-1].lower())
                elif ch in ("đ", "Đ"):
                    out.append("dd" if ch == "đ" else "Dd")
                else:
                    out.append(ch)
            if not tone_ch:
                return "".join(out)
            if mid and len(out) >= 3:
                return "".join(out[:-1]) + tone_ch + out[-1]
            return "".join(out) + tone_ch

        return re.sub(r"[^\W\d_]+", lambda m: encode_alpha(m[0]), word)

    def telex_addr(addr: str, mid: bool) -> str:
        return " ".join(telex_word(tok, mid) if any(c.isalpha() for c in tok) else tok for tok in addr.split(" "))

    unlisted_districts = ["Quận Hoàn Kiếm", "Quận Ba Đình", "Quận Hai Bà Trưng", "Quận Tân Bình", "Huyện An Phú", "Thị xã Hương Thủy"]

    scenarios = [
        ("clean_public",
         lambda idx, r: r["address"],
         lambda r: dict(r["result"])),
        ("missing_street_removed",
         lambda idx, r: f"Phường {r['result']['ward']}, Tỉnh {r['result']['province']}",
         lambda r: {"street": None, "ward": r["result"]["ward"], "province": r["result"]["province"]}),
        ("missing_ward_removed",
         lambda idx, r: drop_component(r["address"], r["result"]["ward"]),
         lambda r: {"street": r["result"]["street"], "ward": None, "province": r["result"]["province"]}),
        ("missing_ward_unlisted_replaced",
         lambda idx, r: replace_ward_with_unlisted(r["address"], idx),
         lambda r: {"street": r["result"]["street"], "ward": None, "province": r["result"]["province"]}),
        ("missing_province_removed",
         lambda idx, r: f"Đường {r['result']['street']}, Phường {r['result']['ward']}",
         lambda r: {"street": r["result"]["street"], "ward": r["result"]["ward"], "province": None}),
        ("alley_12A_plus_street_typo",
         lambda idx, r: add_alley_and_street_typo(r["address"], r),
         lambda r: dict(r["result"])),
        ("hyphen_delim_and_slash_sep",
         lambda idx, r: r["address"].replace(", ", " - " if idx % 2 == 0 else "/"),
         lambda r: dict(r["result"])),
        ("parenthetical_delivery_note",
         lambda idx, r: f"{r['address']} (gần đường Quang Trung)",
         lambda r: dict(r["result"])),
        ("legacy_3tier_district_inserted",
         lambda idx, r: f"Đường {r['result']['street']}, Phường {r['result']['ward']}, {unlisted_districts[idx % len(unlisted_districts)]}, {r['result']['province']}",
         lambda r: dict(r["result"])),
        ("telex_terminal_all",
         lambda idx, r: telex_addr(r["address"], mid=False),
         lambda r: dict(r["result"])),
        ("telex_midword_all",
         lambda idx, r: telex_addr(r["address"], mid=True),
         lambda r: dict(r["result"])),
    ]

    summaries: list[dict[str, Any]] = []
    timings: list[dict[str, Any]] = []

    for name, gen_addr, gen_exp in scenarios:
        correct_fields = 0
        complete_ok = 0
        false_non_empty = 0
        wrong_label = 0
        missed = 0
        sample_failures: list[dict[str, Any]] = []
        lat_ms: list[float] = []

        for idx, row in enumerate(public_rows):
            addr = gen_addr(idx, row)
            exp = gen_exp(row)
            t0 = perf_counter_ns()
            got = sol.process(addr)
            elapsed_ns = perf_counter_ns() - t0
            ms = elapsed_ns / 1_000_000.0
            lat_ms.append(ms)
            timings.append({
                "workload": "public_perturbed",
                "case_id": f"{name}_{idx}",
                "dict_key": "public",
                "address": addr,
                "elapsed_ns": elapsed_ns,
                "elapsed_ms": ms,
                "passed": got == exp,
            })

            row_ok = True
            for f in ("province", "ward", "street"):
                if got[f] == exp[f]:
                    correct_fields += 1
                else:
                    row_ok = False
                    if exp[f] is None and got[f] is not None:
                        false_non_empty += 1
                    elif exp[f] is not None and got[f] is None:
                        missed += 1
                    else:
                        wrong_label += 1
            if row_ok:
                complete_ok += 1
            elif len(sample_failures) < 3:
                sample_failures.append({"addr": addr, "exp": exp, "got": got})

        total_fields = len(public_rows) * 3
        summaries.append({
            "scenario": name,
            "complete": complete_ok,
            "total_cases": len(public_rows),
            "correct_fields": correct_fields,
            "total_fields": total_fields,
            "score_10": round(correct_fields / total_fields * 10, 2),
            "false_non_empty": false_non_empty,
            "wrong_label": wrong_label,
            "missed": missed,
            "mean_ms": sum(lat_ms) / len(lat_ms),
            "max_ms": max(lat_ms),
            "sample_failures": sample_failures,
        })

    _ = rng
    return summaries, timings


def run_latency_workloads(
    public_inv: dict[str, list[str]],
    public_rows: list[dict[str, Any]],
    solution_cls: type,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, list[str]]]]:
    all_timings: list[dict[str, Any]] = []
    workload_meta: dict[str, dict[str, Any]] = {}
    extra_dicts: dict[str, dict[str, list[str]]] = {"public": public_inv}

    # 1. Public (200 x 3 passes = 600 calls)
    t_init0 = perf_counter_ns()
    sol_pub = solution_cls(public_inv["province"], public_inv["ward"], public_inv["street"])
    pub_init_ms = (perf_counter_ns() - t_init0) / 1_000_000.0
    for p in range(3):
        for idx, row in enumerate(public_rows):
            addr = row["address"]
            t0 = perf_counter_ns()
            _ = sol_pub.process(addr)
            ns = perf_counter_ns() - t0
            all_timings.append({
                "workload": "public",
                "case_id": f"pub_p{p}_{idx}",
                "dict_key": "public",
                "address": addr,
                "elapsed_ns": ns,
                "elapsed_ms": ns / 1_000_000.0,
            })
    workload_meta["public"] = {"construction_ms": pub_init_ms}

    # 2. Scale 23.8k exact (200 cases) + Scale 23.8k recovery (60 stratified typo/telex/compact probes)
    rng = random.Random(47)
    plural_scale = generate_synthetic_dictionaries(23_800, 340, 34, rng)
    scale_inv = {k.removesuffix("s"): v for k, v in plural_scale.items()}
    extra_dicts["scale_23.8k"] = scale_inv
    scale_cases = generate_synthetic_cases(200, plural_scale, rng)

    t_init0 = perf_counter_ns()
    sol_scale = solution_cls(scale_inv["province"], scale_inv["ward"], scale_inv["street"])
    scale_init_ms = (perf_counter_ns() - t_init0) / 1_000_000.0
    for idx, sc in enumerate(scale_cases):
        addr = sc["address"]
        t0 = perf_counter_ns()
        _ = sol_scale.process(addr)
        ns = perf_counter_ns() - t0
        all_timings.append({
            "workload": "scale_23.8k_exact",
            "case_id": f"scale_{idx}",
            "dict_key": "scale_23.8k",
            "address": addr,
            "elapsed_ns": ns,
            "elapsed_ms": ns / 1_000_000.0,
        })
    workload_meta["scale_23.8k_exact"] = {"construction_ms": scale_init_ms}

    # Scale recovery probes: realistic typos, transpositions, common Vietnamese surname dense buckets
    sample_streets = [s for s in scale_inv["street"] if not any(c.isdigit() for c in s)]
    rng_rec = random.Random(99)
    chosen_streets = rng_rec.sample(sample_streets, min(55, len(sample_streets)))
    recovery_addrs: list[tuple[str, str]] = []
    for i, st in enumerate(chosen_streets):
        w = scale_inv["ward"][i % len(scale_inv["ward"])]
        p = scale_inv["province"][i % len(scale_inv["province"])]
        if len(st) >= 8:
            # 1-char transposition or substitution
            chars = list(st)
            pos = max(1, len(chars) // 2)
            if chars[pos] != chars[pos - 1] and chars[pos].isalpha() and chars[pos - 1].isalpha():
                chars[pos], chars[pos - 1] = chars[pos - 1], chars[pos]
            else:
                chars[-1] = "z"
            noisy_st = "".join(chars)
        else:
            noisy_st = st + "z"
        recovery_addrs.append((f"scale_rec_typo_{i}", f"123 Đường {noisy_st}, {w}, {p}"))
    # Add known dense-bucket worst-case probes on 23.8k streets
    recovery_addrs.extend([
        ("scale_dense_nguyen_tria", "123 Đường Nguyen Tria, Phường Bến Thành, Thành phố Hồ Chí Minh"),
        ("scale_dense_nguyeb_posting", "nguyeb, 123 Giải Phóngz, Phường Bến Thành, Thành phố Hồ Chí Minh"),
        ("scale_dense_tran_hung", "123 Đường Trần Hnưg Đạo, Phường Bến Thành, Thành phố Hồ Chí Minh"),
        ("scale_dense_le_van_luong", "123 Đường Lê Vna Lương, Phường Bến Thành, Thành phố Hồ Chí Minh"),
        ("scale_dense_pham_van_dong", "123 Đường Phạm Vna Đồng, Phường Bến Thành, Thành phố Hồ Chí Minh"),
    ])
    for cid, addr in recovery_addrs:
        t0 = perf_counter_ns()
        _ = sol_scale.process(addr)
        ns = perf_counter_ns() - t0
        all_timings.append({
            "workload": "scale_23.8k_recovery",
            "case_id": cid,
            "dict_key": "scale_23.8k",
            "address": addr,
            "elapsed_ns": ns,
            "elapsed_ms": ns / 1_000_000.0,
        })
    workload_meta["scale_23.8k_recovery"] = {"construction_ms": scale_init_ms}

    # 3. Noisy long workload (from tools/benchmark_solution.py)
    noisy_inv, noisy_cases, _ = stress_workload("noisy")
    extra_dicts["noisy"] = noisy_inv
    t_init0 = perf_counter_ns()
    sol_noisy = solution_cls(noisy_inv["province"], noisy_inv["ward"], noisy_inv["street"])
    noisy_init_ms = (perf_counter_ns() - t_init0) / 1_000_000.0
    for idx, nc in enumerate(noisy_cases):
        t0 = perf_counter_ns()
        _ = sol_noisy.process(nc.address)
        ns = perf_counter_ns() - t0
        all_timings.append({
            "workload": "noisy_long",
            "case_id": f"noisy_{idx}_len{len(nc.address)}",
            "dict_key": "noisy",
            "address": nc.address,
            "elapsed_ns": ns,
            "elapsed_ms": ns / 1_000_000.0,
        })
    workload_meta["noisy_long"] = {"construction_ms": noisy_init_ms}

    return workload_meta, all_timings, extra_dicts


def summarize_timings(timings: list[dict[str, Any]], workload_meta: dict[str, dict[str, Any]]) -> dict[str, Any]:
    by_wl: dict[str, list[float]] = {}
    for row in timings:
        by_wl.setdefault(row["workload"], []).append(row["elapsed_ms"])

    summary: dict[str, Any] = {}
    for wl, vals in by_wl.items():
        s = sorted(vals)
        n = len(s)
        mean_ms = sum(s) / n
        max_ms = s[-1]
        summary[wl] = {
            "count": n,
            "mean_ms": round(mean_ms, 4),
            "p50_ms": round(s[ceil(n * 0.50) - 1], 4),
            "p95_ms": round(s[ceil(n * 0.95) - 1], 4),
            "p99_ms": round(s[ceil(n * 0.99) - 1], 4),
            "max_ms": round(max_ms, 4),
            "pct_over_10ms": round(100.0 * sum(1 for v in s if v > MEAN_LIMIT_MS) / n, 2),
            "pct_over_100ms": round(100.0 * sum(1 for v in s if v > MAX_LIMIT_MS) / n, 2),
            "violates_avg_10ms": mean_ms > MEAN_LIMIT_MS,
            "violates_max_100ms": max_ms > MAX_LIMIT_MS,
            "construction_ms": round(workload_meta.get(wl, {}).get("construction_ms", 0.0), 3),
        }
    return summary


def profile_slowest_cases(
    timings: list[dict[str, Any]],
    dicts: dict[str, dict[str, list[str]]],
    top_n: int = 15,
) -> list[dict[str, Any]]:
    ordered = sorted(timings, key=lambda r: r["elapsed_ms"], reverse=True)[:top_n]
    matcher_cache: dict[str, AddressMatcher] = {}
    profiled: list[dict[str, Any]] = []
    for rank, row in enumerate(ordered, 1):
        dk = row["dict_key"]
        if dk not in matcher_cache:
            d = dicts[dk]
            matcher_cache[dk] = AddressMatcher(streets=d["street"], wards=d["ward"], provinces=d["province"])
        m = matcher_cache[dk]
        res, trace = m.identify_with_trace(row["address"])
        counts = trace["budgets"]["counts"]
        flags = trace["budgets"].get("exhaustion_flags", {})
        if len(row["address"]) >= 2000:
            bottleneck = "Long-input token/span scanning (normalize + retrieve + extract_spans)"
        elif counts["postings"] >= 500 or counts["verifications"] >= 100:
            bottleneck = "Stage D dense-bucket postings / OSA verification (approximate.py)"
        elif len(trace["retrieved"]) >= 12:
            bottleneck = "Stage C retrieval + select.py triple enumeration"
        else:
            bottleneck = "Combined pipeline overhead"

        preview = row["address"] if len(row["address"]) <= 80 else row["address"][:60] + "..." + row["address"][-15:]
        profiled.append({
            "rank": rank,
            "workload": row["workload"],
            "case_id": row["case_id"],
            "elapsed_ms": round(row["elapsed_ms"], 3),
            "input_len": len(row["address"]),
            "address_preview": preview,
            "counts": counts,
            "exhausted": trace["budgets"]["exhausted"],
            "exhaustion_flags": flags,
            "retrieved": len(trace["retrieved"]),
            "verified": len(trace["verified"]),
            "result": res,
            "bottleneck": bottleneck,
        })
    return profiled


def render_visualizations(
    timings: list[dict[str, Any]],
    summary: dict[str, Any],
    slowest: list[dict[str, Any]],
    output_dir: Path,
) -> tuple[Path, Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    order = [
        ("public", "1. Teacher Public (n=600)"),
        ("qa_corner_cases", "2. QA Corner Cases"),
        ("public_perturbed", "3. Public Perturbed (11x200)"),
        ("scale_23.8k_exact", "4. Scale 23.8k Exact (n=200)"),
        ("scale_23.8k_recovery", "5. Scale 23.8k Recovery (Typo/Dense)"),
        ("noisy_long", "6. Noisy Long Inputs (up to 41k chars)"),
    ]
    by_wl: dict[str, list[float]] = {}
    for row in timings:
        by_wl.setdefault(row["workload"], []).append(row["elapsed_ms"])

    fig, axes = plt.subplots(2, 3, figsize=(16, 9.5), dpi=160)
    fig.suptitle(
        f"Runtime Distribution vs Teacher Limits (Python {sys.version.split()[0]} | Avg <= 10 ms, Max <= 100 ms)",
        fontsize=14, fontweight="bold", y=0.98,
    )

    for ax, (wl, title) in zip(axes.flat, order):
        vals = np.array(by_wl.get(wl, [0.0]), dtype=float)
        st = summary[wl]
        clipped = np.maximum(vals, 1e-3)
        lo = min(0.05, float(clipped.min()) * 0.8)
        hi = max(120.0, float(clipped.max()) * 1.25)
        bins = np.logspace(np.log10(lo), np.log10(hi), 30)

        bar_color = "#d62728" if (st["violates_avg_10ms"] or st["violates_max_100ms"]) else "#1f77b4"
        ax.hist(clipped, bins=bins, color=bar_color, alpha=0.72, edgecolor="white", linewidth=0.5)
        ax.set_xscale("log")
        ax.axvline(MEAN_LIMIT_MS, color="#d62728", linestyle="--", linewidth=1.6, label="Avg Limit (10 ms)")
        ax.axvline(MAX_LIMIT_MS, color="#7f0000", linestyle="-.", linewidth=1.6, label="Max Limit (100 ms)")
        ax.axvline(st["mean_ms"], color="#0055aa", linestyle="-", linewidth=1.8, label=f"Mean ({st['mean_ms']:.2f} ms)")
        ax.axvline(st["max_ms"], color="#ff7f0e", linestyle=":", linewidth=1.8, label=f"Max ({st['max_ms']:.2f} ms)")

        avg_badge = "VIOLATE" if st["violates_avg_10ms"] else "PASS"
        max_badge = "VIOLATE" if st["violates_max_100ms"] else "PASS"
        ax.set_title(f"{title}\nAVG: {st['mean_ms']:.2f}ms [{avg_badge}] | MAX: {st['max_ms']:.2f}ms [{max_badge}]",
                     fontsize=10, fontweight="bold",
                     color="#b00020" if (st["violates_avg_10ms"] or st["violates_max_100ms"]) else "#1b5e20")
        ax.set_xlabel("Latency (ms, log scale)", fontsize=8.5)
        ax.set_ylabel("Requests", fontsize=8.5)
        ax.grid(True, which="both", alpha=0.22)
        ax.legend(fontsize=7.2, loc="upper right")

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    hist_path = output_dir / "runtime_histogram.png"
    fig.savefig(hist_path)
    plt.close(fig)

    # Second chart: Top-15 Slowest Cases horizontal bar chart
    fig2, ax2 = plt.subplots(figsize=(14, 7.5), dpi=160)
    labels = [
        f"#{s['rank']} [{s['workload']}] {s['case_id']} (len={s['input_len']}, post={s['counts']['postings']}, ver={s['counts']['verifications']})"
        for s in reversed(slowest)
    ]
    ms_vals = [s["elapsed_ms"] for s in reversed(slowest)]
    colors = [
        "#b00020" if m > MAX_LIMIT_MS else ("#e65100" if m > MEAN_LIMIT_MS else "#1f77b4")
        for m in ms_vals
    ]
    bars = ax2.barh(range(len(labels)), ms_vals, color=colors, alpha=0.85)
    ax2.set_yticks(range(len(labels)))
    ax2.set_yticklabels(labels, fontsize=8.5)
    ax2.axvline(MEAN_LIMIT_MS, color="#d62728", linestyle="--", linewidth=1.4, label="10 ms Avg Limit")
    ax2.axvline(MAX_LIMIT_MS, color="#7f0000", linestyle="-.", linewidth=1.6, label="100 ms Max Limit")
    for bar, m in zip(bars, ms_vals):
        ax2.text(m + max(ms_vals) * 0.01, bar.get_y() + bar.get_height() / 2, f"{m:.2f} ms",
                 va="center", fontsize=8, fontweight="bold")
    ax2.set_xlim(0, max(ms_vals) * 1.16)
    ax2.set_xlabel("Single-Request Latency (ms)", fontsize=10)
    ax2.set_title("Top-15 Slowest Cases Across All QA Workloads (Focus Targets for Dev)", fontsize=12.5, fontweight="bold")
    ax2.grid(True, axis="x", alpha=0.25)
    ax2.legend(loc="lower right", fontsize=9)
    plt.tight_layout()
    slow_path = output_dir / "slowest_cases.png"
    fig2.savefig(slow_path)
    plt.close(fig2)

    return hist_path, slow_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", type=Path, default=GROUP_NB)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports" / "qa-release")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    solution_cls = load_solution_class(args.solution)
    public_inv, public_rows = load_public_inventories()
    custom_dicts = build_custom_dictionaries(public_inv)
    corner_cases = build_corner_cases()

    contract_findings = run_contract_checks(public_inv, solution_cls, args.solution)
    case_results, case_timings, case_counts = evaluate_corner_cases(corner_cases, custom_dicts, solution_cls)
    pert_summaries, pert_timings = run_public_perturbations(public_inv, public_rows, solution_cls)
    wl_meta, wl_timings, extra_dicts = run_latency_workloads(public_inv, public_rows, solution_cls)

    all_dicts = {**custom_dicts, **extra_dicts}
    all_timings = case_timings + pert_timings + wl_timings
    timing_summary = summarize_timings(all_timings, wl_meta)
    slowest = profile_slowest_cases(all_timings, all_dicts, top_n=15)
    hist_path, slow_path = render_visualizations(all_timings, timing_summary, slowest, args.output_dir)

    report = {
        "python_version": sys.version,
        "contract_findings": contract_findings,
        "corner_case_summary": case_counts,
        "corner_case_results": case_results,
        "perturbation_summaries": pert_summaries,
        "timing_summary": timing_summary,
        "top_15_slowest": slowest,
        "artifacts": {"histogram": str(hist_path), "slowest_chart": str(slow_path)},
    }
    report_path = args.output_dir / "qa_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Print concise terminal dashboard
    print("=== GATE 1: CONTRACT & FATAL CRASH FINDINGS ===")
    for f in contract_findings:
        if f["status"] != "PASS":
            print(f"  [{f['status']}/{f['severity']}] {f['check_id']}: {f['detail']}")
    print(f"\n=== GATE 2 & 3: CORNER CASES ({len(case_results)} total) ===")
    print(f"  Counts: {case_counts}")
    print("\n=== GATE 3B: PUBLIC.JSON PERTURBATIONS (200 cases each) ===")
    for p in pert_summaries:
        print(f"  {p['scenario']:32s} | {p['correct_fields']:3d}/600 ({p['score_10']:5.2f}/10) | "
              f"halluc={p['false_non_empty']:3d} wrong={p['wrong_label']:3d} miss={p['missed']:3d} | "
              f"mean={p['mean_ms']:.3f}ms max={p['max_ms']:.3f}ms")
    print("\n=== GATE 4: TIMING SUMMARY (Limits: Mean <= 10 ms, Max <= 100 ms) ===")
    for wl, st in timing_summary.items():
        print(f"  {wl:22s} | n={st['count']:4d} | mean={st['mean_ms']:7.3f}ms ({'VIOLATE' if st['violates_avg_10ms'] else 'OK':7s}) | "
              f"p95={st['p95_ms']:7.3f}ms | max={st['max_ms']:7.3f}ms ({'VIOLATE' if st['violates_max_100ms'] else 'OK':7s})")
    print("\n=== TOP-15 SLOWEST CASES ===")
    for s in slowest:
        print(f"  #{s['rank']:2d} {s['elapsed_ms']:8.2f} ms | {s['workload']:20s} | {s['case_id']:28s} | "
              f"post={s['counts']['postings']:5d} ver={s['counts']['verifications']:4d} exh={s['exhausted']} | {s['bottleneck']}")
    print(f"\nSaved: {report_path}, {hist_path}, {slow_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
