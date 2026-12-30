import io
import os
import re
from datetime import date
from decimal import Decimal, ROUND_DOWN
import pandas as pd
import pypdf
from pypdf.generic import (
    ArrayObject, DictionaryObject, FloatObject,
    NameObject, NumberObject, TextStringObject
)
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color
import streamlit as st

# ==========================================
# 1. CONSTANTS & TOOTH MAPPING
# ==========================================
UPPER_TEETH = ["18", "17", "16", "15", "14", "13", "12", "11",
               "21", "22", "23", "24", "25", "26", "27", "28"]
LOWER_TEETH = ["48", "47", "46", "45", "44", "43", "42", "41",
               "31", "32", "33", "34", "35", "36", "37", "38"]

UPPER_INCISORS = {"12", "11", "21", "22"}
LOWER_INCISORS = {"42", "41", "31", "32"}
ALL_INCISORS = UPPER_INCISORS | LOWER_INCISORS

QUADRANT_PREFIX = {"UR": "1", "UL": "2", "LL": "3", "LR": "4"}
PRIMARY_LETTER_TO_NUM = {"A": "1", "B": "2", "C": "3", "D": "4", "E": "5"}
FDI_PRIMARY_TO_PERM = {"5": "1", "6": "2", "7": "3", "8": "4"}

# Eruption / Pontic highlight color (Soft Lavender — clearly distinct from Yellow/Blue/Gray on chart)
ERUPTION_BG_RGB = (0.90, 0.84, 0.99)
ERUPTION_BG_HEX = "#E6D6FC"
ERUPTION_TEXT_HEX = "#5B21B6"

# AXP 2 Arch Highlight Colors (Upper = Red, Lower = Blue)
AXP2_ARCH_COLORS = {
    "U": {
        "hex": "#D90000",
        "bg_hex": "#FEF2F2",
        "hdr_hex": "#FEE2E2",
        "rgb": (0.85, 0.00, 0.00),
        "hdr_rgb": (0.99, 0.89, 0.89),
        "label": "ฟันบน (18 – 28)",
        "pdf_title": "Upper (U)",
    },
    "L": {
        "hex": "#0044CC",
        "bg_hex": "#EFF6FF",
        "hdr_hex": "#DBEAFE",
        "rgb": (0.00, 0.27, 0.80),
        "hdr_rgb": (0.86, 0.92, 1.00),
        "label": "ฟันล่าง (48 – 38)",
        "pdf_title": "Lower (L)",
    },
}

# AXP 5 Color Scheme (6 distinct colors) + kind (IPR vs Space for net cancellation preview)
AXP5_TYPES = {
    "Real IPR":     {"hex": "#000000", "rgb": (0.00, 0.00, 0.00), "kind": "IPR",   "dot": "⚫"},
    "Real space":   {"hex": "#006400", "rgb": (0.00, 0.39, 0.00), "kind": "Space", "dot": "🟢"},
    "Fake IPR":     {"hex": "#D90000", "rgb": (0.85, 0.00, 0.00), "kind": "IPR",   "dot": "🔴"},
    "Fake space":   {"hex": "#0044CC", "rgb": (0.00, 0.27, 0.80), "kind": "Space", "dot": "🔵"},
    "Unreal IPR":   {"hex": "#D81B60", "rgb": (0.85, 0.11, 0.38), "kind": "IPR",   "dot": "🩷"},
    "Unreal space": {"hex": "#8B4513", "rgb": (0.55, 0.27, 0.07), "kind": "Space", "dot": "🟤"},
}

# AXP 5 Contact coordinates on Page 2 (PDF pts: 595.2 x 841.8)
AXP5_UPPER_CONTACTS = [
    ("17-16", (371.0, 653.0), (362.0, 650.0), "right"),
    ("16-15", (374.0, 672.0), (362.0, 669.0), "right"),
    ("15-14", (377.5, 690.5), (362.0, 688.0), "right"),
    ("14-13", (383.0, 707.5), (365.0, 707.0), "right"),
    ("13-12", (392.0, 723.5), (373.0, 726.0), "right"),
    ("12-11", (407.0, 738.0), (387.0, 743.0), "right"),
    ("11-21", (429.0, 745.0), (429.0, 750.5), "center"),
    ("21-22", (451.0, 738.0), (471.0, 743.0), "left"),
    ("22-23", (466.0, 723.5), (487.0, 726.0), "left"),
    ("23-24", (475.0, 707.5), (495.0, 707.0), "left"),
    ("24-25", (480.5, 690.5), (497.0, 688.0), "left"),
    ("25-26", (484.0, 672.0), (497.0, 669.0), "left"),
    ("26-27", (487.0, 653.0), (497.0, 650.0), "left"),
]

AXP5_LOWER_CONTACTS = [
    ("47-46", (377.5, 605.0), (365.0, 607.0), "right"),
    ("46-45", (380.5, 586.0), (365.0, 588.0), "right"),
    ("45-44", (384.5, 567.5), (365.0, 569.0), "right"),
    ("44-43", (390.5, 550.5), (368.0, 550.0), "right"),
    ("43-42", (400.0, 534.5), (376.0, 531.0), "right"),
    ("42-41", (413.0, 519.5), (388.0, 513.0), "right"),
    ("41-31", (430.5, 512.0), (430.5, 502.0), "center"),
    ("31-32", (448.0, 519.5), (472.0, 513.0), "left"),
    ("32-33", (461.0, 534.5), (486.0, 531.0), "left"),
    ("33-34", (470.5, 550.5), (495.0, 550.0), "left"),
    ("34-35", (476.5, 567.5), (497.0, 569.0), "left"),
    ("35-36", (480.5, 586.0), (497.0, 588.0), "left"),
    ("36-37", (483.5, 605.0), (497.0, 607.0), "left"),
]

AXP5_CONTACT_META = {c[0]: c for c in (AXP5_UPPER_CONTACTS + AXP5_LOWER_CONTACTS)}


def format_axp5_label(tname: str, raw_val: str) -> str:
    """Format AXP 5 entry as full explicit label, e.g. 'Real IPR = 0.2 mm.'."""
    v = str(raw_val or "").strip()
    if not v:
        return tname
    if tname.lower() in v.lower():
        return v
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*(?:mm\.?)?", v, re.I)
    if m:
        return f"{tname} = {m.group(1)} mm."
    return f"{tname} = {v}"


def compute_contact_net_summary(items: list[dict]) -> str | None:
    """Calculate net cancellation between IPR and Space in the same contact."""
    ipr_sum = Decimal("0")
    space_sum = Decimal("0")
    found_num = False
    for it in items:
        m = re.search(r"(\d+(?:\.\d+)?)", str(it.get("text", "")))
        if not m:
            continue
        found_num = True
        val = Decimal(m.group(1))
        kind = AXP5_TYPES.get(it.get("type", ""), {}).get("kind", "IPR")
        if kind == "IPR":
            ipr_sum += val
        else:
            space_sum += val

    if not found_num or (ipr_sum == 0 and space_sum == 0):
        return None
    if ipr_sum > 0 and space_sum > 0:
        net = space_sum - ipr_sum
        if net == 0:
            return f"⚖️ หักล้างพอดี 0 mm. (IPR {ipr_sum:.1f} vs Space {space_sum:.1f})"
        elif net > 0:
            return f"⚖️ หักล้างแล้วเหลือ Space {net:.1f} mm. (Space {space_sum:.1f} − IPR {ipr_sum:.1f})"
        else:
            return f"⚖️ หักล้างแล้วเหลือ IPR {abs(net):.1f} mm. (IPR {ipr_sum:.1f} − Space {space_sum:.1f})"
    return None


def map_tooth_to_fdi(token: str) -> str | None:
    """
    Convert ClinCheck tooth notation to 2-digit FDI chart slot (11-48).
    Supports:
      - Palmer/Quadrant: UR6, UL1, LR3, LL4, URE, ULC (optional space/dot, e.g. UR 6, UR.6)
      - FDI without dot: 16, 21, 43, 34, 55, 63, 75, 85
      - FDI with dot:    1.6, 2.1, 4.3, 3.4, 5.5, 6.3, 7.5, 8.5
    """
    t = token.strip().upper()
    if not t:
        return None
    # Palmer permanent: UR6, UR 6, UR.6
    m = re.fullmatch(r"(UR|UL|LR|LL)[\s.\-]?([1-8])", t)
    if m:
        return QUADRANT_PREFIX[m.group(1)] + m.group(2)
    # Palmer primary: URE, UR E, UR.E
    m = re.fullmatch(r"(UR|UL|LR|LL)[\s.\-]?([A-E])", t)
    if m:
        return QUADRANT_PREFIX[m.group(1)] + PRIMARY_LETTER_TO_NUM[m.group(2)]
    # FDI permanent (with or without dot): 11-48 or 1.1-4.8
    m = re.fullmatch(r"([1-4])\.?([1-8])", t)
    if m:
        return m.group(1) + m.group(2)
    # FDI primary (with or without dot): 51-85 or 5.1-8.5 -> mapped to permanent slot
    m = re.fullmatch(r"([5-8])\.?([1-5])", t)
    if m:
        return FDI_PRIMARY_TO_PERM[m.group(1)] + m.group(2)
    return None


# ==========================================
# 2. CLINCHECK CLIPBOARD PARSER
# ==========================================
ROW_PATTERNS = {
    "ie": re.compile(r"^(?:extrusion\s*/?\s*intrusion|intrusion\s*/?\s*extrusion)", re.I),
    "rel_ie": re.compile(r"^relative\s+ext", re.I),
    "bl": re.compile(r"^translation.*(buccal|b/l)", re.I),
    "md": re.compile(r"^translation.*(mesial|m/d)", re.I),
    "rot": re.compile(r"^rotation", re.I),
    "ang": re.compile(r"^angulation", re.I),
    "inc": re.compile(r"^inclination", re.I),
}


def _row_has_nonzero(values: list[str]) -> bool:
    for v in values:
        s = v.strip()
        if s and s not in ("-", "0", "0.0", "0.00"):
            return True
    return False


def parse_clincheck_table(raw_text: str) -> dict[str, dict[str, str]]:
    result = {k: {} for k in ROW_PATTERNS}
    if not raw_text or not raw_text.strip():
        return result

    lines = [ln.rstrip("\r\n") for ln in raw_text.strip().splitlines() if ln.strip()]
    tooth_cols: list[str | None] = []

    for ln in lines:
        parts = [p.strip() for p in ln.split("\t")]
        if len(parts) < 2:
            continue
        if parts[0].lower().startswith(("teeth", "tooth")):
            tooth_cols = [map_tooth_to_fdi(tok) for tok in parts[1:]]
            continue
        if not tooth_cols and not any(pat.search(parts[0]) for pat in ROW_PATTERNS.values()):
            mapped = [map_tooth_to_fdi(tok) for tok in parts[1:]]
            if sum(1 for x in mapped if x is not None) >= 4:
                tooth_cols = mapped
                continue
        if not tooth_cols:
            continue

        label = parts[0]
        values = parts[1:]
        for key, pattern in ROW_PATTERNS.items():
            if pattern.search(label):
                # Do not overwrite existing non-zero data with a duplicate all-zero row
                if result[key] and _row_has_nonzero(list(result[key].values())) and not _row_has_nonzero(values):
                    break
                # If we already have non-zero data for this metric, keep the first non-zero row
                if result[key] and _row_has_nonzero(list(result[key].values())):
                    break
                for fdi, val in zip(tooth_cols, values):
                    if fdi and val and val != "-":
                        result[key][fdi] = val
                break
    return result


# ==========================================
# 3. SIGNED VALUE HELPERS (EXACT DECIMAL)
# ==========================================
def parse_signed(val_str: str, pos_dir: str, neg_dir: str) -> Decimal | None:
    if not val_str:
        return None
    s = str(val_str).strip().upper().replace(",", ".").replace("−", "-")
    s = re.sub(r"\s*MM\.?$", "", s)
    if not s or s == "-":
        return None
    if s in ("0", "0.0", "0.00"):
        return Decimal("0")
    # Support both "0.3 E" and "E 0.3"
    m = re.match(rf"^([+-]?\d+(?:\.\d+)?)\s*([{pos_dir}{neg_dir}])?$", s)
    if m:
        num = Decimal(m.group(1))
        d = m.group(2)
    else:
        m2 = re.match(rf"^([{pos_dir}{neg_dir}])\s*([+-]?\d+(?:\.\d+)?)$", s)
        if not m2:
            return None
        d = m2.group(1)
        num = Decimal(m2.group(2))
    if d == neg_dir:
        return -abs(num)
    if d == pos_dir:
        return abs(num)
    return num


def format_signed(val: Decimal | None, pos_dir: str, neg_dir: str, trunc1: bool = True, show_zero: bool = True) -> str:
    if val is None:
        return ""
    if trunc1:
        val = val.quantize(Decimal("0.1"), rounding=ROUND_DOWN)
    if val == 0:
        return "0" if show_zero else ""
    mag = f"{abs(val):.1f}"
    return f"{mag} {pos_dir}" if val > 0 else f"{mag} {neg_dir}"


def format_deg(val: Decimal | None, pos_dir: str = "M", neg_dir: str = "D", show_zero: bool = True) -> str:
    if val is None:
        return ""
    if val == 0:
        return "0" if show_zero else ""
    a = abs(val).quantize(Decimal("0.1"), rounding=ROUND_DOWN)
    mag = str(int(a)) if a == int(a) else f"{a:.1f}"
    return f"{mag} {pos_dir}" if val > 0 else f"{mag} {neg_dir}"


def format_clean_num(val: Decimal) -> str:
    """Format Decimal cleanly without trailing .0 (e.g. 5.0 -> '5', 10.5 -> '10.5')."""
    v = val.quantize(Decimal("0.1"), rounding=ROUND_DOWN)
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


def trunc1(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.1"), rounding=ROUND_DOWN)


# ==========================================
# 4. AXP 1 CALCULATOR (SKIP ERUPTION TEETH)
# ==========================================
def axp1_standard_xc(target_abs: Decimal, trigger: Decimal, limit: Decimal) -> tuple[Decimal, Decimal]:
    if target_abs < trigger:
        return Decimal("0"), target_abs
    raw_new = trunc1(target_abs / Decimal("0.6"))
    xc = raw_new - target_abs
    if xc > limit:
        xc = limit
    return xc, target_abs + xc


def compute_axp1(
    root_md: dict[str, str],
    root_bl: dict[str, str],
    extract_upper: bool = False,
    extract_lower: bool = False,
    eruption_teeth: set[str] | None = None,
) -> dict:
    erup = eruption_teeth or set()
    md_xc, md_new, md_xc_signed = {}, {}, {}

    for t, val_str in root_md.items():
        if t in erup:
            md_xc_signed[t] = Decimal("0")
            continue
        v = parse_signed(val_str, "M", "D")
        if v is None:
            continue
        xc_abs, new_abs = axp1_standard_xc(abs(v), Decimal("0.75"), Decimal("2.0"))
        if xc_abs > 0:
            sign = Decimal("1") if v > 0 else Decimal("-1")
            md_xc_signed[t] = xc_abs * sign
            md_xc[t] = format_signed(xc_abs * sign, "M", "D")
            md_new[t] = format_signed(new_abs * sign, "M", "D")
        else:
            md_xc_signed[t] = Decimal("0")

    bl_xc1, bl_new1, bl_new1_signed = {}, {}, {}
    for t, val_str in root_bl.items():
        if t in erup:
            continue
        v = parse_signed(val_str, "B", "L")
        if v is None:
            continue
        is_incisor = t in ALL_INCISORS
        if v > 0:
            trigger = Decimal("2.0") if is_incisor else Decimal("1.0")
            limit = Decimal("1.0")
        else:
            trigger = Decimal("2.0")
            limit = Decimal("2.0")

        xc_abs, new_abs = axp1_standard_xc(abs(v), trigger, limit)
        if xc_abs > 0:
            sign = Decimal("1") if v > 0 else Decimal("-1")
            bl_xc1[t] = format_signed(xc_abs * sign, "B", "L")
            bl_new1[t] = format_signed(new_abs * sign, "B", "L")
            bl_new1_signed[t] = new_abs * sign
        else:
            bl_new1_signed[t] = v

    bl_xc2, bl_new2 = {}, {}

    def apply_step2(extract_flag: bool, molars: tuple[str, str], incisors: set[str]):
        if not extract_flag:
            return
        m_pos = [md_xc_signed.get(m, Decimal("0")) for m in molars if m not in erup and md_xc_signed.get(m, Decimal("0")) > 0]
        if not m_pos:
            return
        xc2_signed = -max(m_pos)
        for inc in incisors:
            if inc in erup:
                continue
            if inc not in root_bl and inc not in bl_new1_signed:
                continue
            base = bl_new1_signed.get(inc, Decimal("0"))
            bl_xc2[inc] = format_signed(xc2_signed, "B", "L")
            bl_new2[inc] = format_signed(base + xc2_signed, "B", "L")

    apply_step2(extract_upper, ("16", "26"), UPPER_INCISORS)
    apply_step2(extract_lower, ("46", "36"), LOWER_INCISORS)

    return {
        "md_xc": md_xc, "md_new": md_new,
        "bl_xc1": bl_xc1, "bl_new1": bl_new1,
        "bl_xc2": bl_xc2, "bl_new2": bl_new2,
    }


# ==========================================
# 5. AXP 2 CALCULATOR (SKIP ERUPTION TEETH + DYNAMIC BIN RANGES)
# ==========================================
def compute_ie_average(val_a: str, val_b: str) -> str:
    a = parse_signed(val_a, "E", "I")
    b = parse_signed(val_b, "E", "I")
    if a is not None and b is not None:
        return format_signed((a + b) / Decimal("2"), "E", "I", trunc1=True, show_zero=True)
    if a is not None:
        return format_signed(a, "E", "I", trunc1=True, show_zero=True)
    if b is not None:
        return format_signed(b, "E", "I", trunc1=True, show_zero=True)
    return ""


def select_best_ie_map(root_data: dict, crown_data: dict) -> dict[str, str]:
    """Prefer whichever table (Root or Crown) actually has non-zero I-E values."""
    r_ie = root_data.get("ie") or {}
    c_ie = crown_data.get("ie") or {}
    if r_ie and _row_has_nonzero(list(r_ie.values())):
        return r_ie
    if c_ie and _row_has_nonzero(list(c_ie.values())):
        return c_ie
    return r_ie or c_ie or {}


def pick_ie_ref(ie_map: dict[str, str], candidates: tuple[str, ...], eruption_teeth: set[str] | None = None) -> tuple[str, str]:
    """Pick first available non-eruption reference tooth (e.g. 16 -> 17) and its I-E value."""
    erup = eruption_teeth or set()
    for t in candidates:
        if t in ie_map and t not in erup:
            return t, ie_map[t]
    return candidates[0], ""


def build_axp2_bin_ranges(max_diff: Decimal) -> tuple[Decimal, list[tuple[str, int]]]:
    """
    Build the 5 Diff-to-Click ranges for AXP 2 Step 1:
      - max_diff <= 20 -> eff_max = 20, bin_w = 3  (5-7.9:1, 8-10.9:2, ..., 17-20:5)
      - max_diff > 20  -> eff_max = max_diff, bin_w = (max_diff - 5) / 5
        e.g. max_diff = 33 -> bin_w = 5.6 -> 5-10.5:1, 10.6-16.1:2, 16.2-21.7:3, 21.8-27.3:4, 27.4-33:5
    Returns (bin_w, [(range_str, clicks), ...]).
    """
    eff_max = Decimal("20") if max_diff <= Decimal("20") else max_diff
    bin_w = (eff_max - Decimal("5")) / Decimal("5")
    ranges: list[tuple[str, int]] = []
    for i in range(5):
        lo = Decimal("5") + Decimal(i) * bin_w
        if i < 4:
            hi = Decimal("5") + Decimal(i + 1) * bin_w - Decimal("0.1")
        else:
            hi = eff_max
        ranges.append((f"{format_clean_num(lo)}-{format_clean_num(hi)}", i + 1))
    return bin_w, ranges


def compute_axp2_arch_step1(
    arch_teeth: list[str],
    ie_map: dict[str, str],
    right_refs: tuple[str, str],
    left_refs: tuple[str, str],
    incisors: set[str],
    avg_1b_str: str,
    eruption_teeth: set[str] | None = None,
) -> dict:
    erup = eruption_teeth or set()
    ref_r = next((r for r in right_refs if r in ie_map and r not in erup), None)
    ref_l = next((r for r in left_refs if r in ie_map and r not in erup), None)
    ref_r_val = parse_signed(ie_map[ref_r], "E", "I") if ref_r else Decimal("0")
    ref_l_val = parse_signed(ie_map[ref_l], "E", "I") if ref_l else Decimal("0")
    avg_1b_val = parse_signed(avg_1b_str, "E", "I") or Decimal("0")

    diffs_clicks: dict[str, Decimal] = {}
    for t in arch_teeth:
        if t in erup or t not in ie_map:
            continue
        val = parse_signed(ie_map[t], "E", "I")
        if val is None:
            continue
        if t in (ref_r, ref_l):
            diffs_clicks[t] = Decimal("0")
        elif t in incisors:
            diffs_clicks[t] = (val - avg_1b_val) * Decimal("10")
        elif ref_r and t[0] == ref_r[0]:
            diffs_clicks[t] = (val - ref_r_val) * Decimal("10")
        elif ref_l and t[0] == ref_l[0]:
            diffs_clicks[t] = (val - ref_l_val) * Decimal("10")

    max_diff = max((abs(d) for d in diffs_clicks.values()), default=Decimal("0"))
    max_diff_teeth = [t for t in arch_teeth if t in diffs_clicks and max_diff > 0 and abs(diffs_clicks[t]) == max_diff]
    bin_w, bin_ranges = build_axp2_bin_ranges(max_diff)

    xc1: dict[str, str] = {}
    for t, d in diffs_clicks.items():
        ad = abs(d)
        if ad >= Decimal("5"):
            clicks = min(int(((ad - Decimal("5")) / bin_w).to_integral_value(rounding=ROUND_DOWN)) + 1, 5)
            sign = Decimal("1") if d > 0 else Decimal("-1")
            xc1[t] = format_signed((Decimal(clicks) * sign) / Decimal("10"), "E", "I")

    canting_diff = abs(ref_r_val - ref_l_val) if (ref_r and ref_l) else Decimal("0")
    return {
        "xc1": xc1,
        "diffs_clicks": diffs_clicks,
        "max_diff": max_diff,
        "max_diff_teeth": max_diff_teeth,
        "bin_w": bin_w,
        "bin_ranges": bin_ranges,
        "canting_diff": canting_diff,
        "canting_alert": canting_diff >= Decimal("1.0"),
    }


def compute_axp2_totals_and_warnings(
    arch_teeth: list[str],
    ie_map: dict[str, str],
    xc1: dict[str, str],
    xc2: dict[str, str],
    xc3: dict[str, str],
    centrals: tuple[str, str],
    eruption_teeth: set[str] | None = None,
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    erup = eruption_teeth or set()
    sum_xc, new_mod, sum_signed, warnings = {}, {}, {}, []
    for t in arch_teeth:
        if t in erup:
            continue
        if t not in ie_map and t not in xc1 and t not in xc2 and t not in xc3:
            continue
        end_v = parse_signed(ie_map.get(t, ""), "E", "I") or Decimal("0")
        total = (
            (parse_signed(xc1.get(t, ""), "E", "I") or Decimal("0"))
            + (parse_signed(xc2.get(t, ""), "E", "I") or Decimal("0"))
            + (parse_signed(xc3.get(t, ""), "E", "I") or Decimal("0"))
        )
        sum_signed[t] = total
        if total != 0:
            sum_xc[t] = format_signed(total, "E", "I")
            new_mod[t] = format_signed(end_v + total, "E", "I")

    present = [t for t in arch_teeth if t in ie_map and t not in erup]
    for i in range(len(present) - 1):
        t1, t2 = present[i], present[i + 1]
        if abs(arch_teeth.index(t1) - arch_teeth.index(t2)) != 1:
            continue
        diff = abs(sum_signed.get(t1, Decimal("0")) - sum_signed.get(t2, Decimal("0")))
        if diff >= Decimal("0.8"):
            warnings.append(f"⚠️ ซี่ {t1}–{t2}: รวม XC ต่างกัน {diff:.1f} mm (≥ 0.8 mm เสี่ยงใส่ไม่ลง)")

    c1, c2 = centrals
    if c1 in ie_map and c2 in ie_map and c1 not in erup and c2 not in erup:
        cdiff = abs(sum_signed.get(c1, Decimal("0")) - sum_signed.get(c2, Decimal("0")))
        if cdiff >= Decimal("0.3"):
            warnings.append(f"⚠️ ฟันหน้ากลาง {c1}–{c2}: รวม XC ต่างกัน {cdiff:.1f} mm (≥ 0.3 mm เสี่ยงเห็นเป็น step)")

    return sum_xc, new_mod, warnings


# ==========================================
# 6. AXP 4 CALCULATOR (SKIP ERUPTION TEETH)
# ==========================================
def compute_axp4_rotation(
    crown_rot: dict[str, str],
    rot_overrides: dict[str, str] | None = None,
    eruption_teeth: set[str] | None = None,
) -> dict:
    erup = eruption_teeth or set()
    xc_rot, new_rot, red_teeth, warnings = {}, {}, set(), []
    for t, val_str in crown_rot.items():
        if t in erup:
            continue
        v = parse_signed(val_str, "M", "D")
        if v is None:
            continue
        av = abs(v)
        sign = Decimal("1") if v > 0 else Decimal("-1")
        dir_str = "M" if v > 0 else "D"

        if av > Decimal("15"):
            red_teeth.add(t)
            ov = (rot_overrides or {}).get(t, "").strip()
            if ov:
                ov_v = parse_signed(ov, "M", "D")
                if ov_v is not None and ov_v != 0:
                    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", ov):
                        ov_v = abs(ov_v) * sign
                    if abs(ov_v) > Decimal("8"):
                        warnings.append(f"🛑 ซี่ {t}: XC Rotation = {abs(ov_v):.1f}° เกินกฎสูงสุด 8 คลิก!")
                    xc_rot[t] = format_deg(ov_v, "M", "D")
                    new_rot[t] = format_deg(v + ov_v, "M", "D")
        elif av >= Decimal("5"):
            if av < Decimal("7"):
                clicks = Decimal("1")
            elif av < Decimal("9"):
                clicks = Decimal("2")
            elif av < Decimal("11"):
                clicks = Decimal("3")
            elif av < Decimal("13"):
                clicks = Decimal("4")
            else:
                clicks = Decimal("5")
            xc_rot[t] = f"{int(clicks)} {dir_str}"
            new_rot[t] = format_deg(v + clicks * sign, "M", "D")

    return {"xc_rot": xc_rot, "new_rot": new_rot, "red_teeth": red_teeth, "warnings": warnings}


def compute_axp4_bl(
    arch_teeth: list[str],
    crown_bl: dict[str, str],
    bl_xc_input: dict[str, str],
    eruption_teeth: set[str] | None = None,
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    erup = eruption_teeth or set()
    xc_out, new_out, xc_signed, warnings = {}, {}, {}, []
    for t in arch_teeth:
        if t in erup:
            continue
        end_v = parse_signed(crown_bl.get(t, ""), "B", "L")
        xc_v = parse_signed(bl_xc_input.get(t, ""), "B", "L")
        if xc_v is not None and xc_v != 0:
            xc_signed[t] = xc_v
            xc_out[t] = format_signed(xc_v, "B", "L")
            new_out[t] = format_signed((end_v or Decimal("0")) + xc_v, "B", "L")

    present = [t for t in arch_teeth if t in crown_bl and t not in erup]
    for i in range(len(present) - 1):
        t1, t2 = present[i], present[i + 1]
        if abs(arch_teeth.index(t1) - arch_teeth.index(t2)) != 1:
            continue
        diff = abs(xc_signed.get(t1, Decimal("0")) - xc_signed.get(t2, Decimal("0")))
        if diff >= Decimal("0.8"):
            warnings.append(f"⚠️ Crown B-L ซี่ {t1}–{t2}: XC ต่างกัน {diff:.1f} mm (≥ 0.8 mm)")

    return xc_out, new_out, warnings


# ==========================================
# 7. AXP 2 BOXES, ERUPTION & AXP 5 OVERLAYS / PDF FIELDS
# ==========================================
def draw_axp2_bin_box_on_canvas(
    c: rl_canvas.Canvas,
    x0: float,
    y0: float,
    width: float,
    height: float,
    arch_key: str,
    step1_info: dict,
):
    """Draw a compact color-coded Diff-to-Click range box on Page 1 next to AXP 2 summary."""
    meta = AXP2_ARCH_COLORS[arch_key]
    r, g, b = meta["rgb"]
    hr, hg, hb = meta["hdr_rgb"]

    max_diff = step1_info.get("max_diff", Decimal("0"))
    bin_ranges = step1_info.get("bin_ranges", [])
    max_teeth = step1_info.get("max_diff_teeth", [])

    # Outer box
    c.saveState()
    c.setFillColor(Color(1, 1, 1))
    c.setStrokeColor(Color(r, g, b))
    c.setLineWidth(0.9)
    c.rect(x0, y0, width, height, stroke=1, fill=1)

    # Row layout: 1 title header + 1 subheader (Diff | Click) + 5 range rows = 7 rows
    row_h = height / 7.0
    split_x = x0 + width * 0.66

    # Title header row (top)
    y_title = y0 + height - row_h
    c.setFillColor(Color(hr, hg, hb))
    c.rect(x0, y_title, width, row_h, stroke=1, fill=1)
    c.setFillColor(Color(r, g, b))
    c.setFont("Helvetica-Bold", 5.8)
    tooth_tag = f" ({','.join(max_teeth[:2])})" if max_teeth else ""
    c.drawCentredString(x0 + width / 2.0, y_title + 2.5, f"{meta['pdf_title']} Max:{format_clean_num(max_diff)}{tooth_tag}")

    # Subheader row (Diff | Click)
    y_sub = y_title - row_h
    c.setStrokeColor(Color(r, g, b, alpha=0.55))
    c.setLineWidth(0.45)
    c.line(x0, y_sub, x0 + width, y_sub)
    c.line(split_x, y0, split_x, y_title)

    c.setFillColor(Color(r, g, b))
    c.setFont("Helvetica-Bold", 5.5)
    c.drawCentredString((x0 + split_x) / 2.0, y_sub + 2.3, "Diff")
    c.drawCentredString((split_x + x0 + width) / 2.0, y_sub + 2.3, "Click")

    # 5 bin rows
    c.setFont("Helvetica-Bold", 5.8)
    for idx, (rng_str, clicks) in enumerate(bin_ranges):
        ry = y_sub - (idx + 1) * row_h
        if idx < 4:
            c.setStrokeColor(Color(r, g, b, alpha=0.35))
            c.setLineWidth(0.35)
            c.line(x0, ry, x0 + width, ry)
        c.setFillColor(Color(r, g, b))
        c.drawCentredString((x0 + split_x) / 2.0, ry + 2.3, rng_str)
        c.drawCentredString((split_x + x0 + width) / 2.0, ry + 2.3, str(clicks))

    c.restoreState()


def build_page_overlay_pdf(
    page_idx: int,
    eruption_rects: list[list[float]],
    eruption_teeth_sorted: list[str],
    include_axp5_legend: bool = False,
    axp2_pdf_info: dict | None = None,
    max_diff_rects: dict[str, list[list[float]]] | None = None,
    page_w: float = 595.2,
    page_h: float = 841.8,
) -> bytes | None:
    """
    Create a transparent vector overlay for Page 1 or Page 2:
      - Translucent soft-lavender tint over Eruption/Pontic tooth columns
      - Page 1: 2 separate color-coded AXP 2 Diff->Click boxes (Upper Red, Lower Blue)
        + bold Red/Blue border highlight around Max Diff tooth cells
      - Page 2: Compact AXP 5 Color Key legend
    """
    has_p1_extras = (page_idx == 0 and (axp2_pdf_info or any((max_diff_rects or {}).values())))
    if not eruption_rects and not include_axp5_legend and not has_p1_extras:
        return None

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(page_w, page_h))

    # 1. Translucent lavender tint for Eruption/Pontic cells
    if eruption_rects:
        r, g, b = ERUPTION_BG_RGB
        c.saveState()
        c.setFillColor(Color(r, g, b, alpha=0.55))
        c.setStrokeColor(Color(0.58, 0.42, 0.88, alpha=0.65))
        c.setLineWidth(0.4)
        for x0, y0, x1, y1 in eruption_rects:
            c.rect(x0, y0, x1 - x0, y1 - y0, stroke=1, fill=1)
        c.restoreState()

        badge_txt = f"Eruption / Pontic (No XC): {', '.join(eruption_teeth_sorted)}"
        c.saveState()
        c.setFont("Helvetica-Bold", 7.0)
        tw = c.stringWidth(badge_txt, "Helvetica-Bold", 7.0)
        rx = 559.0
        swatch_x = rx - tw - 11.0
        c.setFillColor(Color(r, g, b))
        c.setStrokeColor(Color(0.45, 0.25, 0.78))
        c.setLineWidth(0.5)
        c.rect(swatch_x, 14.2, 7.5, 6.5, stroke=1, fill=1)
        c.setFillColor(Color(0.36, 0.13, 0.71))
        c.drawRightString(rx, 15.0, badge_txt)
        c.restoreState()

    # 2. Page 1: 2 separate AXP 2 Diff->Click boxes (Upper = Red, Lower = Blue) + Max Diff cell borders
    if page_idx == 0:
        if axp2_pdf_info:
            if "U" in axp2_pdf_info:
                draw_axp2_bin_box_on_canvas(c, 390.0, 290.0, 81.5, 64.5, "U", axp2_pdf_info["U"])
            if "L" in axp2_pdf_info:
                draw_axp2_bin_box_on_canvas(c, 476.5, 290.0, 81.5, 64.5, "L", axp2_pdf_info["L"])

        if max_diff_rects:
            for arch_key in ("U", "L"):
                rects = max_diff_rects.get(arch_key) or []
                if not rects:
                    continue
                r, g, b = AXP2_ARCH_COLORS[arch_key]["rgb"]
                c.saveState()
                c.setStrokeColor(Color(r, g, b))
                c.setLineWidth(1.6)
                for x0, y0, x1, y1 in rects:
                    c.rect(x0 - 0.4, y0 - 0.4, (x1 - x0) + 0.8, (y1 - y0) + 0.8, stroke=1, fill=0)
                c.restoreState()

    # 3. AXP 5 Color Key legend on Page 2
    if include_axp5_legend:
        c.setFont("Helvetica-Bold", 5.8)
        lx_leg, ly_leg = 216.0, 560.0
        c.setFillColor(Color(0.35, 0.35, 0.35))
        c.drawString(lx_leg, ly_leg + 8, "AXP 5 Color Key:")
        for idx, (tname, meta) in enumerate(AXP5_TYPES.items()):
            r, g, b = meta["rgb"]
            c.setFillColor(Color(r, g, b))
            c.drawString(lx_leg, ly_leg - idx * 7.8, f"■ {tname}")

    c.save()
    buf.seek(0)
    return buf.getvalue()


def add_editable_axp5_fields(writer: pypdf.PdfWriter, axp5_entries: dict[str, list[dict]]):
    """Create interactive editable AcroForm Text Fields (/Tx) for all 26 AXP 5 contacts on Page 2."""
    page = writer.pages[1]
    if "/Annots" not in page:
        page[NameObject("/Annots")] = ArrayObject()
    annots = page["/Annots"]
    if isinstance(annots, pypdf.generic.IndirectObject):
        annots = annots.get_object()

    acro_ref = writer._root_object.get("/AcroForm")
    acro = acro_ref.get_object() if isinstance(acro_ref, pypdf.generic.IndirectObject) else acro_ref
    fields_arr = acro["/Fields"]
    if isinstance(fields_arr, pypdf.generic.IndirectObject):
        fields_arr = fields_arr.get_object()

    box_w = 88.0
    line_h = 8.4
    font_sz = 6.0

    def _add_tx(name: str, rect: list[float], value: str, rgb: tuple[float, float, float], align_q: int, multiline: bool = False):
        r, g, b = rgb
        ff = 4096 if multiline else 0
        annot = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject(name),
            NameObject("/V"): TextStringObject(value),
            NameObject("/Rect"): ArrayObject([FloatObject(round(v, 2)) for v in rect]),
            NameObject("/F"): NumberObject(4),
            NameObject("/Ff"): NumberObject(ff),
            NameObject("/Q"): NumberObject(align_q),
            NameObject("/DA"): TextStringObject(f"/Helv {font_sz:.1f} Tf {r:.2f} {g:.2f} {b:.2f} rg"),
            NameObject("/Border"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0)]),
            NameObject("/MK"): DictionaryObject(),
            NameObject("/P"): page.indirect_reference,
        })
        ref = writer._add_object(annot)
        annots.append(ref)
        fields_arr.append(ref)

    for cid, _, (lx, ly), align in (AXP5_UPPER_CONTACTS + AXP5_LOWER_CONTACTS):
        items = (axp5_entries or {}).get(cid, [])
        if align == "right":
            x0, x1, q = lx - box_w, lx, 2
        elif align == "left":
            x0, x1, q = lx, lx + box_w, 0
        else:
            x0, x1, q = lx - box_w / 2.0, lx + box_w / 2.0, 1

        if x1 > 590.0:
            x0 -= (x1 - 590.0)
            x1 = 590.0
        if x0 < 210.0:
            x1 += (210.0 - x0)
            x0 = 210.0

        if items:
            n = len(items)
            if cid == "11-21":
                top_y = ly + n * line_h
            elif cid == "41-31":
                top_y = ly + line_h * 0.5
            else:
                top_y = ly + (n * line_h) / 2.0

            for i, it in enumerate(items):
                tname = it.get("type", "Real IPR")
                meta = AXP5_TYPES.get(tname, AXP5_TYPES["Real IPR"])
                lbl = format_axp5_label(tname, it.get("text", ""))
                y1 = top_y - i * line_h
                y0 = y1 - line_h
                _add_tx(f"axp5_{cid}_L{i+1}", [x0, y0, x1, y1], lbl, meta["rgb"], q, multiline=False)

            y1_ex = top_y - n * line_h
            y0_ex = y1_ex - line_h
            _add_tx(f"axp5_{cid}_add", [x0, y0_ex, x1, y1_ex], "", (0.0, 0.0, 0.0), q, multiline=False)
        else:
            h_empty = 15.0
            if cid == "11-21":
                y0, y1 = ly - 2.0, ly + h_empty - 2.0
            elif cid == "41-31":
                y0, y1 = ly - h_empty + 4.0, ly + 4.0
            else:
                y0, y1 = ly - h_empty / 2.0, ly + h_empty / 2.0
            _add_tx(f"axp5_{cid}_note", [x0, y0, x1, y1], "", (0.0, 0.0, 0.0), q, multiline=True)


def render_axp5_svg(axp5_entries: dict[str, list[dict]]) -> str:
    def sx(x_pdf):
        return (x_pdf - 210.0) * 1.55

    def sy(y_pdf):
        return (778.0 - y_pdf) * 1.48

    parts = [
        '<svg viewBox="0 0 610 440" width="100%" style="max-width:640px; background:#fff; border:1px solid #e5e7eb; border-radius:10px;">',
        '<text x="335" y="20" text-anchor="middle" font-size="13" font-weight="bold" fill="#eab308">AXP 5: Fake IPR\'s + Fake Spaces (Live Preview)</text>',
        f'<path d="M {sx(371):.1f} {sy(642):.1f} Q {sx(375):.1f} {sy(745):.1f} {sx(429):.1f} {sy(745):.1f} Q {sx(483):.1f} {sy(745):.1f} {sx(487):.1f} {sy(642):.1f}" fill="none" stroke="#d6d3d1" stroke-width="14" stroke-linecap="round"/>',
        f'<path d="M {sx(378):.1f} {sy(616):.1f} Q {sx(382):.1f} {sy(512):.1f} {sx(430.5):.1f} {sy(512):.1f} Q {sx(479):.1f} {sy(512):.1f} {sx(483):.1f} {sy(616):.1f}" fill="none" stroke="#d6d3d1" stroke-width="14" stroke-linecap="round"/>',
        f'<text x="{sx(429):.1f}" y="{sy(685):.1f}" text-anchor="middle" font-size="11" fill="#78716c">UPPER (U)</text>',
        f'<text x="{sx(430.5):.1f}" y="{sy(570):.1f}" text-anchor="middle" font-size="11" fill="#78716c">LOWER (L)</text>',
    ]

    for cid, (tx, ty), (lx, ly), align in (AXP5_UPPER_CONTACTS + AXP5_LOWER_CONTACTS):
        items = axp5_entries.get(cid, [])
        cx, cy = sx(tx), sy(ty)
        ax, ay = sx(lx), sy(ly)
        if items:
            parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="#9ca3af" stroke-width="1"/>')
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.0" fill="#374151"/>')
            anchor = "end" if align == "right" else ("start" if align == "left" else "middle")
            dx = -3 if align == "right" else (3 if align == "left" else 0)
            n = len(items)
            lh = 11.5
            start_y = ay - ((n - 1) * lh) / 2.0 + 3
            if cid == "11-21":
                start_y = ay - (n - 1) * lh
            elif cid == "41-31":
                start_y = ay + 6
            for i, it in enumerate(items):
                tname = it.get("type", "Real IPR")
                col = AXP5_TYPES.get(tname, AXP5_TYPES["Real IPR"])["hex"]
                txt = format_axp5_label(tname, it.get("text", "")).replace("&", "&amp;").replace("<", "&lt;")
                parts.append(
                    f'<text x="{ax + dx:.1f}" y="{start_y + i * lh:.1f}" text-anchor="{anchor}" '
                    f'font-size="9.5" font-weight="bold" fill="{col}">{txt}</text>'
                )
        else:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.0" fill="#a8a29e"/>')

    for idx, (tname, meta) in enumerate(AXP5_TYPES.items()):
        parts.append(
            f'<text x="12" y="{315 + idx * 15}" font-size="10" font-weight="bold" fill="{meta["hex"]}">■ {tname}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


# ==========================================
# 8. PDF FIELD BUILDER & WRITER
# ==========================================
def build_all_pdf_fields(
    meta: dict,
    root_data: dict[str, dict[str, str]],
    crown_data: dict[str, dict[str, str]],
    axp1_res: dict,
    ie_summary: dict,
    axp2_u: dict,
    axp2_l: dict,
    axp4_bl_u: tuple,
    axp4_bl_l: tuple,
    axp4_rot_res: dict,
    eruption_teeth: set[str] | None = None,
) -> tuple[dict[str, str], dict[str, str], set[str]]:
    erup = eruption_teeth or set()
    p1, p2, red_fields = {}, {}, set()

    for prefix, target in [("p1", p1), ("p2", p2)]:
        target[f"{prefix}_pt_name"] = meta.get("pt_name", "")
        target[f"{prefix}_hn"] = meta.get("hn", "")
        target[f"{prefix}_aligner_set"] = meta.get("aligner_set", "")
        target[f"{prefix}_date"] = meta.get("date_str", "")

    root_md, root_bl = root_data.get("md", {}), root_data.get("bl", {})
    for arch, teeth in [("U", UPPER_TEETH), ("L", LOWER_TEETH)]:
        for t in teeth:
            if t in root_md:
                p1[f"axp1_rootMD_{arch}_end_result_{t}"] = root_md[t]
            if t not in erup:
                if t in axp1_res["md_xc"]:
                    p1[f"axp1_rootMD_{arch}_xc_{t}"] = axp1_res["md_xc"][t]
                if t in axp1_res["md_new"]:
                    p1[f"axp1_rootMD_{arch}_new_mod_{t}"] = axp1_res["md_new"][t]

            if t in root_bl:
                p1[f"axp1_rootBL_{arch}_end_result_{t}"] = root_bl[t]
            if t not in erup:
                if t in axp1_res["bl_xc1"]:
                    p1[f"axp1_rootBL_{arch}_xc1_{t}"] = axp1_res["bl_xc1"][t]
                if t in axp1_res["bl_new1"]:
                    p1[f"axp1_rootBL_{arch}_new_mod1_{t}"] = axp1_res["bl_new1"][t]
                if t in axp1_res["bl_xc2"]:
                    p1[f"axp1_rootBL_{arch}_xc2_{t}"] = axp1_res["bl_xc2"][t]
                if t in axp1_res["bl_new2"]:
                    p1[f"axp1_rootBL_{arch}_new_mod2_{t}"] = axp1_res["bl_new2"][t]

    p1["axp2_sum_U_16"] = ie_summary.get("16", "")
    p1["axp2_sum_U_26"] = ie_summary.get("26", "")
    p1["axp2_sum_U_avg"] = ie_summary.get("u_avg", "")
    p1["axp2_sum_L_46"] = ie_summary.get("46", "")
    p1["axp2_sum_L_36"] = ie_summary.get("36", "")
    p1["axp2_sum_L_avg"] = ie_summary.get("l_avg", "")

    ie_map = select_best_ie_map(root_data, crown_data)
    for arch, teeth, res in [("U", UPPER_TEETH, axp2_u), ("L", LOWER_TEETH, axp2_l)]:
        for t in teeth:
            if t in ie_map:
                p1[f"axp2_IE_{arch}_end_result_{t}"] = ie_map[t]
            if t not in erup:
                if t in res["xc1"]:
                    p1[f"axp2_IE_{arch}_xc1_{t}"] = res["xc1"][t]
                if t in res["xc2"] and res["xc2"][t]:
                    p1[f"axp2_IE_{arch}_xc2_{t}"] = res["xc2"][t]
                if t in res["xc3"] and res["xc3"][t]:
                    p1[f"axp2_IE_{arch}_xc3_{t}"] = res["xc3"][t]
                if t in res["sum_xc"]:
                    p1[f"axp2_IE_{arch}_sum_xc_{t}"] = res["sum_xc"][t]
                if t in res["new_mod"]:
                    p1[f"axp2_IE_{arch}_new_mod_{t}"] = res["new_mod"][t]

    crown_bl, crown_rot = crown_data.get("bl", {}), crown_data.get("rot", {})
    for arch, teeth, (bl_xc, bl_new, _) in [("U", UPPER_TEETH, axp4_bl_u), ("L", LOWER_TEETH, axp4_bl_l)]:
        for t in teeth:
            if t in crown_bl:
                p2[f"axp4_crown_{arch}_end_BL_{t}"] = crown_bl[t]
            if t not in erup:
                if t in bl_xc:
                    p2[f"axp4_crown_{arch}_xc_BL_{t}"] = bl_xc[t]
                if t in bl_new:
                    p2[f"axp4_crown_{arch}_new_mod_BL_{t}"] = bl_new[t]

            if t in crown_rot:
                fname_end = f"axp4_crown_{arch}_end_Rot_{t}"
                fname_xc = f"axp4_crown_{arch}_xc_Rot_{t}"
                fname_new = f"axp4_crown_{arch}_new_mod_Rot_{t}"
                p2[fname_end] = crown_rot[t]
                if t not in erup:
                    if t in axp4_rot_res["xc_rot"]:
                        p2[fname_xc] = axp4_rot_res["xc_rot"][t]
                    if t in axp4_rot_res["new_rot"]:
                        p2[fname_new] = axp4_rot_res["new_rot"][t]
                    if t in axp4_rot_res["red_teeth"]:
                        red_fields.update([fname_end, fname_xc, fname_new])

    return p1, p2, red_fields


def fill_pdf_bytes(
    template_source,
    p1_values: dict[str, str],
    p2_values: dict[str, str],
    red_fields: set[str] | None = None,
    axp5_entries: dict[str, list[dict]] | None = None,
    eruption_teeth: set[str] | None = None,
    axp2_pdf_info: dict | None = None,
) -> bytes:
    """
    Populate fillable PDF:
      - Auto-fit AXP 4 font size to 7pt so rotation directions (M/D) never clip
      - Color >15 deg rotation fields RED
      - Highlight Eruption / Pontic tooth columns in soft lavender
      - Draw 2 separate AXP 2 Diff->Click boxes (Upper Red, Lower Blue) on Page 1
        + bold Red/Blue border around Max Diff tooth cells
      - Add editable color-coded AcroForm fields for ALL 26 AXP 5 contacts
    """
    writer = pypdf.PdfWriter(clone_from=template_source)
    writer.update_page_form_field_values(writer.pages[0], p1_values)
    writer.update_page_form_field_values(writer.pages[1], p2_values)

    red_set = red_fields or set()
    erup_set = eruption_teeth or set()
    erup_sorted = sorted(erup_set, key=lambda x: (UPPER_TEETH + LOWER_TEETH).index(x)) if erup_set else []
    erup_rects_by_page: dict[int, list[list[float]]] = {0: [], 1: []}

    u_max_teeth = set((axp2_pdf_info or {}).get("U", {}).get("max_diff_teeth", []))
    l_max_teeth = set((axp2_pdf_info or {}).get("L", {}).get("max_diff_teeth", []))
    max_diff_rects: dict[str, list[list[float]]] = {"U": [], "L": []}

    tooth_field_re = re.compile(r"^(?:axp1_|axp2_IE_|axp4_crown_).*_([1-4][1-8])$")

    for pidx, page in enumerate(writer.pages):
        annots = page.get("/Annots") or []
        if isinstance(annots, pypdf.generic.IndirectObject):
            annots = annots.get_object()
        for ref in annots:
            annot = ref.get_object()
            name = str(annot.get("/T", ""))

            # Font sizing & red color for AXP 4
            if name.startswith("axp4_crown_"):
                if name in red_set:
                    annot[NameObject("/DA")] = TextStringObject("/Helv 7 Tf 1 0 0 rg")
                else:
                    annot[NameObject("/DA")] = TextStringObject("/Helv 7 Tf 0 g")
            elif name in red_set:
                annot[NameObject("/DA")] = TextStringObject("/Helv 7 Tf 1 0 0 rg")

            # Collect Max Diff End-result cell rects on Page 1 for Red (U) / Blue (L) border highlight
            if pidx == 0:
                if name.startswith("axp2_IE_U_end_result_"):
                    t = name.rsplit("_", 1)[-1]
                    if t in u_max_teeth:
                        max_diff_rects["U"].append([float(v) for v in annot["/Rect"]])
                elif name.startswith("axp2_IE_L_end_result_"):
                    t = name.rsplit("_", 1)[-1]
                    if t in l_max_teeth:
                        max_diff_rects["L"].append([float(v) for v in annot["/Rect"]])

            # Soft lavender background for Eruption / Pontic tooth columns
            if erup_set:
                m = tooth_field_re.match(name)
                if m and m.group(1) in erup_set:
                    rect = [float(v) for v in annot["/Rect"]]
                    erup_rects_by_page[pidx].append(rect)
                    mk = annot.get("/MK")
                    if isinstance(mk, pypdf.generic.IndirectObject):
                        mk = mk.get_object()
                    if not isinstance(mk, DictionaryObject):
                        mk = DictionaryObject()
                    r, g, b = ERUPTION_BG_RGB
                    mk[NameObject("/BG")] = ArrayObject([FloatObject(r), FloatObject(g), FloatObject(b)])
                    annot[NameObject("/MK")] = mk

    # Merge vector overlays
    p1_ov = build_page_overlay_pdf(
        0, erup_rects_by_page[0], erup_sorted,
        include_axp5_legend=False,
        axp2_pdf_info=axp2_pdf_info,
        max_diff_rects=max_diff_rects,
    )
    if p1_ov:
        writer.pages[0].merge_page(pypdf.PdfReader(io.BytesIO(p1_ov)).pages[0])

    p2_ov = build_page_overlay_pdf(1, erup_rects_by_page[1], erup_sorted, include_axp5_legend=True)
    if p2_ov:
        writer.pages[1].merge_page(pypdf.PdfReader(io.BytesIO(p2_ov)).pages[0])

    # Add editable AcroForm fields for all 26 AXP 5 contacts
    add_editable_axp5_fields(writer, axp5_entries or {})

    writer.set_need_appearances_writer()
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return buf.getvalue()


# ==========================================
# 9. STREAMLIT UI HELPERS
# ==========================================
def render_axp2_bin_box_html(arch_key: str, step1_info: dict) -> str:
    """Render a color-coded Diff-to-Click range card (Upper = Red, Lower = Blue)."""
    meta = AXP2_ARCH_COLORS[arch_key]
    col = meta["hex"]
    bg = meta["bg_hex"]
    hdr = meta["hdr_hex"]

    max_diff = step1_info.get("max_diff", Decimal("0"))
    bin_w = step1_info.get("bin_w", Decimal("3"))
    max_teeth = step1_info.get("max_diff_teeth", [])
    bin_ranges = step1_info.get("bin_ranges", [])
    teeth_label = f" (ซี่ {', '.join(max_teeth)})" if max_teeth else ""

    rows_html = "".join(
        f'<tr>'
        f'<td style="padding:4px 10px; border-top:1px solid {col}33; text-align:center; font-weight:700; color:{col};">{rng}</td>'
        f'<td style="padding:4px 10px; border-top:1px solid {col}33; border-left:1px solid {col}33; text-align:center; font-weight:700; color:{col};">{clk}</td>'
        f'</tr>'
        for rng, clk in bin_ranges
    )

    return (
        f'<div style="border:2px solid {col}; border-radius:10px; overflow:hidden; background:{bg}; margin-bottom:10px;">'
        f'  <div style="background:{hdr}; padding:7px 12px; border-bottom:1.5px solid {col}; color:{col}; font-weight:700; font-size:0.92rem;">'
        f'    {meta["label"]} — Max Diff: {format_clean_num(max_diff)} คลิก{teeth_label} | ขนาดช่วง: {format_clean_num(bin_w)} คลิก'
        f'  </div>'
        f'  <table style="width:100%; border-collapse:collapse; background:#ffffff; font-size:0.9rem;">'
        f'    <thead>'
        f'      <tr style="background:{bg}; color:{col};">'
        f'        <th style="padding:5px 10px; text-align:center; width:62%;">Diff (คลิก)</th>'
        f'        <th style="padding:5px 10px; border-left:1px solid {col}33; text-align:center; width:38%;">จำนวนคลิก</th>'
        f'      </tr>'
        f'    </thead>'
        f'    <tbody>{rows_html}</tbody>'
        f'  </table>'
        f'</div>'
    )


def render_contact_popover(cid: str):
    entries = st.session_state.axp5_entries.get(cid, [])
    btn_label = f"➕ {cid}" if not entries else f"✏️ {cid} ({len(entries)})"
    with st.popover(btn_label, use_container_width=True):
        st.markdown(f"**ช่องระหว่างซี่ `{cid}`**")
        if entries:
            for idx, item in enumerate(entries):
                meta = AXP5_TYPES.get(item["type"], AXP5_TYPES["Real IPR"])
                full_lbl = format_axp5_label(item["type"], item["text"])
                c_txt, c_del = st.columns([4, 1])
                c_txt.markdown(
                    f'<span style="color:{meta["hex"]}; font-weight:700;">{meta["dot"]} {full_lbl}</span>',
                    unsafe_allow_html=True,
                )
                if c_del.button("🗑️", key=f"del_{cid}_{idx}", help="ลบรายการนี้"):
                    st.session_state.axp5_entries[cid].pop(idx)
                    st.rerun()

            net_msg = compute_contact_net_summary(entries)
            if net_msg:
                st.caption(net_msg)
            st.divider()

        type_opts = list(AXP5_TYPES.keys())
        sel_type = st.selectbox(
            "ประเภท (สีข้อความ)",
            type_opts,
            format_func=lambda k: f'{AXP5_TYPES[k]["dot"]} {k}',
            key=f"sel_{cid}",
        )
        val_txt = st.text_input(
            "ค่า (พิมพ์แค่ตัวเลข เช่น 0.2 ระบบจะเติมเป็น '... = 0.2 mm.' ให้)",
            key=f"txt_{cid}",
            placeholder="เช่น 0.2",
        )
        if st.button("➕ เพิ่มบรรทัดนี้", key=f"add_{cid}", type="primary", use_container_width=True):
            if cid not in st.session_state.axp5_entries:
                st.session_state.axp5_entries[cid] = []
            st.session_state.axp5_entries[cid].append({
                "type": sel_type,
                "text": val_txt.strip(),
            })
            st.rerun()


def style_eruption_cols(
    df: pd.DataFrame,
    eruption_teeth: set[str],
    red_rot_teeth: set[str] | None = None,
    max_diff_teeth: set[str] | None = None,
    max_diff_color: str | None = None,
):
    red_rot = red_rot_teeth or set()
    max_set = max_diff_teeth or set()

    def _style_col(col):
        if col.name in eruption_teeth:
            return [f"background-color: {ERUPTION_BG_HEX}; color: {ERUPTION_TEXT_HEX};" for _ in col]
        styles = []
        for idx in col.index:
            s = ""
            if red_rot and col.name in red_rot and idx in ("End result Rot", "XC Rot", "New mod Rot"):
                s += "color: red; font-weight: bold;"
            if max_set and max_diff_color and col.name in max_set and idx in ("End result", "Diff (คลิก)"):
                s += f"border: 2.5px solid {max_diff_color}; color: {max_diff_color}; font-weight: bold;"
            styles.append(s)
        return styles

    return df.style.apply(_style_col, axis=0)


def main():
    st.set_page_config(
        page_title="AA010 Xtra Correction Chart — Full AXP App (v9.1)",
        page_icon="🦷",
        layout="wide",
    )

    if "axp5_entries" not in st.session_state:
        st.session_state.axp5_entries = {}

    st.title("🦷 AA010 Xtra Correction Chart — AXP Auto-Calculator (v9.1)")
    st.caption("รองรับซี่ฟันทั้งแบบ UR/UL/LR/LL, 1.1/2.1 และ 11/21 (รวมฟันน้ำนม 5.5/URE) • AXP 2 แยก 2 กล่อง • Eruption • AXP 1–5")

    default_template = "AA010_Xtra_Correction_Chart_Fillable.pdf"
    with st.sidebar:
        st.header("⚙️ ตั้งค่าไฟล์แม่แบบ & เคส")
        uploaded_tpl = st.file_uploader("อัปโหลดไฟล์แม่แบบ Fillable PDF", type=["pdf"])
        if uploaded_tpl is not None:
            template_source = uploaded_tpl
            st.success(f"ใช้ไฟล์ที่อัปโหลด: {uploaded_tpl.name}")
        elif os.path.exists(default_template):
            template_source = default_template
            st.success(f"พบไฟล์แม่แบบอัตโนมัติ: {default_template}")
        else:
            template_source = None
            st.warning(f"ไม่พบ `{default_template}` กรุณาอัปโหลดด้านบน")

        st.divider()
        st.subheader("🦷 ตัวเลือกเคสถอน (AXP 1 ขั้น 2)")
        extract_upper = st.checkbox("เคสถอนฟันบน (เติม Root L ฟันหน้าบน)", value=False)
        extract_lower = st.checkbox("เคสถอนฟันล่าง (เติม Root L ฟันหน้าล่าง)", value=False)

        st.divider()
        st.subheader("🟣 ซี่ Eruption / กระเปาะกลวง")
        st.markdown(
            f'<span style="background:{ERUPTION_BG_HEX}; color:{ERUPTION_TEXT_HEX}; padding:2px 6px; border-radius:4px; font-weight:700;">'
            f'■ พื้นหลังสีม่วงอ่อน = งด XC ทุกขั้นตอน</span>',
            unsafe_allow_html=True,
        )

        st.divider()
        st.subheader("🎨 โค้ดสี AXP 5")
        for tname, meta in AXP5_TYPES.items():
            st.markdown(
                f'<span style="color:{meta["hex"]}; font-weight:700;">■ {tname} = ... mm.</span>',
                unsafe_allow_html=True,
            )

    # 1. Patient Info
    st.subheader("1. ข้อมูลคนไข้")
    c1, c2, c3, c4 = st.columns([3, 2, 1.5, 1.5])
    pt_name = c1.text_input("Pt's name", placeholder="ชื่อ-นามสกุล คนไข้")
    hn = c2.text_input("HN", placeholder="เช่น HN-12345")
    aligner_set = c3.text_input("Aligner set no.", placeholder="เช่น 1")
    date_str = c4.text_input("Date", value=date.today().strftime("%d/%m/%Y"))

    # 2. Eruption / Pontic Selector (Upper & Lower Arch)
    st.subheader("2. ระบุซี่ฟันที่เป็น Eruption / กระเปาะกลวง (ไม่ทำ XC ทุกขั้นตอน)")
    st.caption("ติ๊กเลือกซี่ที่ยังเป็นกระเปาะไกด์รอฟันขึ้น — ระบบจะงดคำนวณ XC ทุก AXP และไฮไลต์พื้นหลังสีม่วงอ่อนแยกให้ชัดเจนทั้งในแอปและใน PDF")

    eruption_teeth: set[str] = set()
    st.markdown("**ฟันบน (Upper Arch):**")
    u_cols = st.columns(16)
    for i, t in enumerate(UPPER_TEETH):
        if u_cols[i].checkbox(t, key=f"erup_{t}"):
            eruption_teeth.add(t)

    st.markdown("**ฟันล่าง (Lower Arch):**")
    l_cols = st.columns(16)
    for i, t in enumerate(LOWER_TEETH):
        if l_cols[i].checkbox(t, key=f"erup_{t}"):
            eruption_teeth.add(t)

    if eruption_teeth:
        erup_list = sorted(eruption_teeth, key=lambda x: (UPPER_TEETH + LOWER_TEETH).index(x))
        st.markdown(
            f'<div style="background:{ERUPTION_BG_HEX}; color:{ERUPTION_TEXT_HEX}; padding:8px 12px; border-radius:8px; font-weight:600;">'
            f'🟣 ซี่ Eruption / กระเปาะกลวงที่เลือก ({len(erup_list)} ซี่ — งด XC ทุกขั้นตอน): {", ".join(erup_list)}</div>',
            unsafe_allow_html=True,
        )

    # 3. Clipboard Paste
    st.subheader("3. วางข้อมูลจาก ClinCheck Clipboard")
    col_r, col_c = st.columns(2)
    root_raw = col_r.text_area("ตาราง Root (Paste)", height=160, placeholder="วางตาราง Root ที่นี่...")
    crown_raw = col_c.text_area("ตาราง Crown (Paste)", height=160, placeholder="วางตาราง Crown ที่นี่...")

    root_data = parse_clincheck_table(root_raw)
    crown_data = parse_clincheck_table(crown_raw)

    axp1_res = compute_axp1(root_data["md"], root_data["bl"], extract_upper, extract_lower, eruption_teeth)
    ie_map = select_best_ie_map(root_data, crown_data)
    u_ref_r, auto_u16 = pick_ie_ref(ie_map, ("16", "17"), eruption_teeth)
    u_ref_l, auto_u26 = pick_ie_ref(ie_map, ("26", "27"), eruption_teeth)
    l_ref_r, auto_l46 = pick_ie_ref(ie_map, ("46", "47"), eruption_teeth)
    l_ref_l, auto_l36 = pick_ie_ref(ie_map, ("36", "37"), eruption_teeth)
    auto_u_avg = compute_ie_average(auto_u16, auto_u26)
    auto_l_avg = compute_ie_average(auto_l46, auto_l36)

    # Sync I-E summary widgets whenever pasted table or eruption selection changes
    ie_src_sig = (u_ref_r, auto_u16, u_ref_l, auto_u26, l_ref_r, auto_l46, l_ref_l, auto_l36)
    if st.session_state.get("_ie_src_sig") != ie_src_sig:
        st.session_state["ie_u16_in"] = auto_u16
        st.session_state["ie_u26_in"] = auto_u26
        st.session_state["ie_u_avg_in"] = auto_u_avg
        st.session_state["ie_l46_in"] = auto_l46
        st.session_state["ie_l36_in"] = auto_l36
        st.session_state["ie_l_avg_in"] = auto_l_avg
        st.session_state["_ie_src_sig"] = ie_src_sig

    def _recalc_u_avg():
        st.session_state["ie_u_avg_in"] = compute_ie_average(
            st.session_state.get("ie_u16_in", ""),
            st.session_state.get("ie_u26_in", ""),
        )

    def _recalc_l_avg():
        st.session_state["ie_l_avg_in"] = compute_ie_average(
            st.session_state.get("ie_l46_in", ""),
            st.session_state.get("ie_l36_in", ""),
        )

    tab1, tab2, tab4, tab5 = st.tabs([
        "AXP 1: Root M-D / B-L",
        "AXP 2: I-E (3 ขั้น + ช่วงคลิก)",
        "AXP 4: Crown B-L & Rotation",
        "AXP 5: Fake IPR & Space (แก้ต่อใน PDF ได้)",
    ])

    # ================= TAB 1: AXP 1 =================
    with tab1:
        st.markdown("#### AXP 1: คำนวณอัตโนมัติ 100% (ALARA — ข้ามซี่ Eruption อัตโนมัติ)")
        for label, teeth in [("ฟันบน (18 – 28)", UPPER_TEETH), ("ฟันล่าง (48 – 38)", LOWER_TEETH)]:
            st.markdown(f"**{label}**")
            df1 = pd.DataFrame({
                "Root M-D End": [root_data["md"].get(t, "") for t in teeth],
                "Root M-D XC": [axp1_res["md_xc"].get(t, "") for t in teeth],
                "Root M-D New": [axp1_res["md_new"].get(t, "") for t in teeth],
                "Root B-L End": [root_data["bl"].get(t, "") for t in teeth],
                "B-L XC 1": [axp1_res["bl_xc1"].get(t, "") for t in teeth],
                "B-L New 1": [axp1_res["bl_new1"].get(t, "") for t in teeth],
                "B-L XC 2": [axp1_res["bl_xc2"].get(t, "") for t in teeth],
                "B-L New 2": [axp1_res["bl_new2"].get(t, "") for t in teeth],
            }, index=teeth).T
            st.dataframe(style_eruption_cols(df1, eruption_teeth), use_container_width=True)

    # ================= TAB 2: AXP 2 =================
    with tab2:
        st.markdown("#### ตารางสรุป Average for step 1B (ตัดทศนิยม 1 ตำแหน่ง ไม่ปัด)")
        s1, s2, s3 = st.columns(3)
        u16_in = s1.text_input(f"U: {u_ref_r} =", key="ie_u16_in", on_change=_recalc_u_avg)
        u26_in = s2.text_input(f"U: {u_ref_l} =", key="ie_u26_in", on_change=_recalc_u_avg)
        u_avg_in = s3.text_input("U: Average for step 1B", key="ie_u_avg_in")

        s4, s5, s6 = st.columns(3)
        l46_in = s4.text_input(f"L: {l_ref_r} =", key="ie_l46_in", on_change=_recalc_l_avg)
        l36_in = s5.text_input(f"L: {l_ref_l} =", key="ie_l36_in", on_change=_recalc_l_avg)
        l_avg_in = s6.text_input("L: Average for step 1B", key="ie_l_avg_in")

        ie_summary = {
            "16": u16_in, "26": u26_in, "u_avg": u_avg_in,
            "46": l46_in, "36": l36_in, "l_avg": l_avg_in,
        }

        u_step1 = compute_axp2_arch_step1(UPPER_TEETH, ie_map, ("16", "17"), ("26", "27"), UPPER_INCISORS, u_avg_in, eruption_teeth)
        l_step1 = compute_axp2_arch_step1(LOWER_TEETH, ie_map, ("46", "47"), ("36", "37"), LOWER_INCISORS, l_avg_in, eruption_teeth)

        # 2 separate Diff->Click range boxes (Upper = Red, Lower = Blue) — always shown separately
        st.markdown("#### ตารางแบ่งช่วงคลิก I-E (แยกฟันบนสีแดง / ฟันล่างสีน้ำเงิน)")
        b_col_u, b_col_l = st.columns(2)
        with b_col_u:
            st.markdown(render_axp2_bin_box_html("U", u_step1), unsafe_allow_html=True)
        with b_col_l:
            st.markdown(render_axp2_bin_box_html("L", l_step1), unsafe_allow_html=True)

        axp2_results = {}
        for arch_key, title, teeth, st1, centrals in [
            ("U", "ฟันบน (18 – 28)", UPPER_TEETH, u_step1, ("11", "21")),
            ("L", "ฟันล่าง (48 – 38)", LOWER_TEETH, l_step1, ("41", "31")),
        ]:
            arch_col = AXP2_ARCH_COLORS[arch_key]["hex"]
            max_teeth_str = ", ".join(st1["max_diff_teeth"]) if st1["max_diff_teeth"] else "-"
            st.markdown(
                f'<div style="color:{arch_col}; font-weight:700; margin-top:8px;">'
                f'■ {title} — Max Diff: {format_clean_num(st1["max_diff"])} คลิก (ซี่ {max_teeth_str}) | ขนาดช่วง: {format_clean_num(st1["bin_w"])} คลิก'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st1["canting_alert"]:
                st.warning(f"📐 ตรวจพบ Canting ({arch_key}): ซี่ 6 ซ้าย-ขวาต่างกัน {st1['canting_diff']:.1f} mm (≥ 1.0 mm)")

            edit_df = pd.DataFrame({
                t: [ie_map.get(t, ""), st1["xc1"].get(t, ""), "", ""]
                for t in teeth
            }, index=["End result", "XC ขั้น 1 (Auto)", "XC ขั้น 2 (กรอกเอง)", "XC ขั้น 3 (กรอกเอง)"])
            edited = st.data_editor(edit_df, key=f"axp2_ed_{arch_key}", use_container_width=True)

            xc1_dict = {t: ("" if t in eruption_teeth else str(edited.loc["XC ขั้น 1 (Auto)", t] or "").strip()) for t in teeth}
            xc2_dict = {t: ("" if t in eruption_teeth else str(edited.loc["XC ขั้น 2 (กรอกเอง)", t] or "").strip()) for t in teeth}
            xc3_dict = {t: ("" if t in eruption_teeth else str(edited.loc["XC ขั้น 3 (กรอกเอง)", t] or "").strip()) for t in teeth}
            sum_xc, new_mod, warns = compute_axp2_totals_and_warnings(teeth, ie_map, xc1_dict, xc2_dict, xc3_dict, centrals, eruption_teeth)

            diffs_row = [
                (format_clean_num(abs(st1["diffs_clicks"][t])) if t in st1["diffs_clicks"] else "")
                for t in teeth
            ]
            res_df = pd.DataFrame({
                t: [ie_map.get(t, ""), diffs_row[i], sum_xc.get(t, ""), new_mod.get(t, "")]
                for i, t in enumerate(teeth)
            }, index=["End result", "Diff (คลิก)", "รวม XC", "New mod"])

            st.dataframe(
                style_eruption_cols(
                    res_df,
                    eruption_teeth,
                    max_diff_teeth=set(st1["max_diff_teeth"]),
                    max_diff_color=arch_col,
                ),
                use_container_width=True,
            )
            for w in warns:
                st.error(w)

            axp2_results[arch_key] = {"xc1": xc1_dict, "xc2": xc2_dict, "xc3": xc3_dict, "sum_xc": sum_xc, "new_mod": new_mod}

    # ================= TAB 4: AXP 4 =================
    with tab4:
        st.markdown("#### AXP 4: Crown Rotation (Auto 5–15° | สีแดง > 15° | ข้ามซี่ Eruption อัตโนมัติ)")
        base_rot = compute_axp4_rotation(crown_data["rot"], eruption_teeth=eruption_teeth)
        red_teeth = sorted(base_rot["red_teeth"], key=lambda x: (UPPER_TEETH + LOWER_TEETH).index(x))

        rot_overrides = {}
        if red_teeth:
            st.error(f"🔴 พบซี่ที่ Rotation เกิน 15° จำนวน {len(red_teeth)} ซี่ (แสดงเป็น **สีแดง** ใน PDF): " +
                     ", ".join(f"**{t}** ({crown_data['rot'][t]})" for t in red_teeth))
            cols = st.columns(min(len(red_teeth), 6))
            for idx, t in enumerate(red_teeth):
                with cols[idx % len(cols)]:
                    rot_overrides[t] = st.text_input(f"🔴 ซี่ {t} ({crown_data['rot'][t]})", value="", placeholder="สูงสุด 8", key=f"rot_ov_{t}")

        axp4_rot_res = compute_axp4_rotation(crown_data["rot"], rot_overrides, eruption_teeth=eruption_teeth)
        for w in axp4_rot_res["warnings"]:
            st.error(w)

        axp4_bl_results = {}
        for arch_key, title, teeth in [("U", "ฟันบน (18 – 28)", UPPER_TEETH), ("L", "ฟันล่าง (48 – 38)", LOWER_TEETH)]:
            st.markdown(f"**{title}**")
            bl_df = pd.DataFrame({t: [crown_data["bl"].get(t, ""), ""] for t in teeth}, index=["End result B-L", "XC B-L (กรอกเอง)"])
            bl_edited = st.data_editor(bl_df, key=f"axp4_bl_{arch_key}", use_container_width=True)
            bl_in = {t: ("" if t in eruption_teeth else str(bl_edited.loc["XC B-L (กรอกเอง)", t] or "").strip()) for t in teeth}
            bl_xc, bl_new, bl_warns = compute_axp4_bl(teeth, crown_data["bl"], bl_in, eruption_teeth)
            axp4_bl_results[arch_key] = (bl_xc, bl_new, bl_warns)
            for w in bl_warns:
                st.error(w)

            rot_preview = pd.DataFrame({
                t: [bl_new.get(t, ""), crown_data["rot"].get(t, ""), axp4_rot_res["xc_rot"].get(t, ""), axp4_rot_res["new_rot"].get(t, "")]
                for t in teeth
            }, index=["New mod B-L", "End result Rot", "XC Rot", "New mod Rot"])

            st.dataframe(style_eruption_cols(rot_preview, eruption_teeth, axp4_rot_res["red_teeth"]), use_container_width=True)

    # ================= TAB 5: AXP 5 =================
    with tab5:
        st.markdown("#### AXP 5: กดปุ่ม `➕` ตรงช่องระหว่างซี่ฟัน (ทุกช่องส่งออกเป็นช่องพิมพ์แก้/เพิ่ม/ลบต่อใน PDF ได้ทันที)")
        col_ctrl, col_svg = st.columns([1.2, 1.1])

        with col_ctrl:
            st.markdown("**ฟันบน (Upper Arch Contacts)**")
            u_ids = [c[0] for c in AXP5_UPPER_CONTACTS]
            u_row1 = st.columns(7)
            for i, cid in enumerate(u_ids[:7]):
                with u_row1[i]:
                    render_contact_popover(cid)
            u_row2 = st.columns(6)
            for i, cid in enumerate(u_ids[7:]):
                with u_row2[i]:
                    render_contact_popover(cid)

            st.markdown("**ฟันล่าง (Lower Arch Contacts)**")
            l_ids = [c[0] for c in AXP5_LOWER_CONTACTS]
            l_row1 = st.columns(7)
            for i, cid in enumerate(l_ids[:7]):
                with l_row1[i]:
                    render_contact_popover(cid)
            l_row2 = st.columns(6)
            for i, cid in enumerate(l_ids[7:]):
                with l_row2[i]:
                    render_contact_popover(cid)

            if any(st.session_state.axp5_entries.values()):
                if st.button("🧹 ล้างข้อมูล AXP 5 ทั้งหมด", use_container_width=True):
                    st.session_state.axp5_entries = {}
                    st.rerun()

        with col_svg:
            st.markdown(render_axp5_svg(st.session_state.axp5_entries), unsafe_allow_html=True)

    # ================= EXPORT PDF =================
    st.divider()
    if template_source is None:
        st.error("กรุณาอัปโหลดไฟล์แม่แบบ `AA010_Xtra_Correction_Chart_Fillable.pdf` ที่แถบด้านซ้ายก่อนสร้างไฟล์")
    else:
        meta = {"pt_name": pt_name, "hn": hn, "aligner_set": aligner_set, "date_str": date_str}
        p1_vals, p2_vals, red_fields = build_all_pdf_fields(
            meta, root_data, crown_data, axp1_res, ie_summary,
            axp2_results["U"], axp2_results["L"],
            axp4_bl_results["U"], axp4_bl_results["L"],
            axp4_rot_res,
            eruption_teeth=eruption_teeth,
        )
        pdf_bytes = fill_pdf_bytes(
            template_source, p1_vals, p2_vals, red_fields,
            axp5_entries=st.session_state.axp5_entries,
            eruption_teeth=eruption_teeth,
            axp2_pdf_info={"U": u_step1, "L": l_step1},
        )
        safe_id = re.sub(r"[^A-Za-z0-9ก-๙_-]+", "_", (hn or pt_name or "Chart")).strip("_")
        st.download_button(
            label="📥 ดาวน์โหลดไฟล์ PDF ฉบับสมบูรณ์ (v9.1 — แก้ I-E Average + รองรับซี่ฟันทุกแบบ)",
            data=pdf_bytes,
            file_name=f"AA010_Xtra_Correction_{safe_id}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )


if __name__ == "__main__":
    main()
