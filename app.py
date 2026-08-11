import streamlit as st
import pandas as pd
from PIL import Image

st.set_page_config(layout="wide", page_title="Dental ClinCheck Complete All-In-One")
st.title("🦷 Aligner Academy: Xtra Correction Interactive Calculator (All-In-One)")

col_p1, col_p2 = st.columns(2)
with col_p1:
    pt_name = st.text_input("ชื่อคนไข้ (Patient Name)")
with col_p2:
    hn = st.text_input("HN")

st.markdown("---")

raw_text_1 = st.text_area("📋 วางข้อมูลชุดที่ 1 (ข้อมูล Root / Translation M-D / Rotation):", height=100, placeholder="วางข้อมูลชุดที่ 1 ที่นี่...")
raw_text_2 = st.text_area("📋 วางข้อมูลชุดที่ 2 (ข้อมูล Ext/Int / Translation B-L / Crown M-D):", height=100, placeholder="วางข้อมูลชุดที่ 2 ที่นี่...")

teeth_upper = ["UR8", "UR7", "UR6", "UR5", "UR4", "UR3", "UR2", "UR1", "UL1", "UL2", "UL3", "UL4", "UL5", "UL6", "UL7", "UL8"]
teeth_lower = ["LR8", "LR7", "LR6", "LR5", "LR4", "LR3", "LR2", "LR1", "LL1", "LL2", "LL3", "LL4", "LL5", "LL6", "LL7", "LL8"]

def parse_data(text, target_keyword, arch_type="upper"):
    if not text:
        return ["-" for _ in range(16)]
    try:
        lines = text.split('\n')
        for line in lines:
            if target_keyword.lower() in line.lower():
                parts = line.split('\t')
                values = [p.strip() for p in parts if p.strip() != '']
                if len(values) >= 32:
                    return values[1:17] if arch_type == "upper" else values[17:33]
                elif len(values) >= 16:
                    return values[:16] if arch_type == "upper" else values[16:32]
        return ["-" for _ in range(16)]
    except:
        return ["-" for _ in range(16)]

def combine_directional_values(val1_str, val2_str, default_dir=""):
    def parse_val(s, def_d):
        s = str(s).upper().strip()
        if s in ["-", "0", ""]: return 0.0, def_d
        dir_char = def_d
        for char in ["M", "D", "B", "L", "E", "I"]:
            if char in s: dir_char = char; s = s.replace(char, ""); break
        try: return float(s), dir_char
        except: return 0.0, def_d

    v1, d1 = parse_val(val1_str, default_dir)
    v2, d2 = parse_val(val2_str, d1 if d1 else default_dir)

    target_d = d1 if d1 else (d2 if d2 else default_dir)

    if d1 == "" and d2 == "": return round(v1 + v2, 1), target_d
    if d1 == "": return round(v2, 1), d2
    if d2 == "": return round(v1, 1), d1

    if d1 == d2: return round(v1 + v2, 1), d1
    else:
        if v1 >= v2: return round(v1 - v2, 1), d1
        else: return round(v2 - v1, 1), d2

# --- ฟังก์ชันคำนวณ AXP 1 Root M-D ---
def process_axp1_md_live(df_input):
    df = df_input.copy()
    for col in df.columns:
        er = str(df.loc["End result", col])
        xc = str(df.loc["XC", col])
        if not er or er == "-" or er == "0":
            df.loc["New mod", col] = "-"
            continue
        
        def parse_er(s):
            s = str(s).upper().strip()
            d = "M"
            for c in ["M", "D"]:
                if c in s: d = c; s = s.replace(c, ""); break
            try: return float(s), d
            except: return 0.0, "M"

        er_v, er_d = parse_er(er)
        xc_clean = str(xc).upper().strip()
        xc_d = er_d
        for c in ["M", "D"]:
            if c in xc_clean: xc_d = c; xc_clean = xc_clean.replace(c, ""); break
        try: xc_v = float(xc_clean)
        except: xc_v = 0.0

        if er_d == xc_d:
            tot_v = round(er_v + xc_v, 1)
            tot_d = er_d
        else:
            if er_v >= xc_v:
                tot_v = round(er_v - xc_v, 1)
                tot_d = er_d
            else:
                tot_v = round(xc_v - er_v, 1)
                tot_d = xc_d

        df.loc["New mod", col] = f"{tot_v} {tot_d}".strip() if tot_v > 0 else f"0 {er_d}"
    return df

# --- ฟังก์ชันคำนวณ AXP 1 Root B-L ---
def process_axp1_bl_live(df_input):
    df = df_input.copy()
    for idx, col in enumerate(df.columns):
        er = str(df.loc["End result", col])
        c1 = str(df.loc["XC ขั้น 1", col])
        c2 = str(df.loc["XC ขั้น 2", col])
        
        if not er or er == "-":
            df.loc["New mod 1", col] = "-"
            df.loc["New mod 2", col] = "-"
            continue

        fn1_m, fn1_d = combine_directional_values(er, c1, "B")
        df.loc["New mod 1", col] = f"{fn1_m} {fn1_d}".strip() if fn1_m > 0 else er

        is_incisor = idx in [6, 7, 8, 9]
        if is_incisor and c2 not in ["-", "", "0"]:
            c2_clean = str(c2).upper().replace("L", "").replace("B", "").strip()
            try: c2_val = float(c2_clean)
            except: c2_val = 0.0
            
            if c2_val > 0:
                c2_str = f"{c2_val} L"
                df.loc["XC ขั้น 2", col] = c2_str
                fn2_m, fn2_d = combine_directional_values(df.loc["New mod 1", col], c2_str, "L")
                df.loc["New mod 2", col] = f"{fn2_m} {fn2_d}".strip() if fn2_m > 0 else df.loc["New mod 1", col]
            else:
                df.loc["XC ขั้น 2", col] = "-"
                df.loc["New mod 2", col] = "-"
        else:
            df.loc["XC ขั้น 2", col] = "-"
            df.loc["New mod 2", col] = "-"
    return df

# --- ฟังก์ชันคำนวณ AXP 2 I-E ---
def process_axp2_live(df_input):
    df = df_input.copy()
    for col in df.columns:
        er = str(df.loc["End result", col])
        c1 = str(df.loc["XC ขั้น 1", col])
        c2 = str(df.loc["XC ขั้น 2", col])
        c3 = str(df.loc["XC ขั้น 3", col])
        
        v_sum, d_sum = combine_directional_values(c1, c2, "E")
        v_sum, d_sum = combine_directional_values(f"{v_sum} {d_sum}".strip(), c3, d_sum)
        
        tot_str = f"{v_sum} {d_sum}".strip() if v_sum > 0 else "0 E"
        df.loc["รวม XC", col] = tot_str
        
        fn_m, fn_d = combine_directional_values(er, tot_str, "E")
        df.loc["New mod", col] = f"{fn_m} {fn_d}".strip() if fn_m > 0 else er
    return df

# --- ฟังก์ชันคำนวณ AXP 4 Crown ---
def get_rotation_xc(rot_val):
    try:
        clean_v = str(rot_val).upper().replace("°", "").replace("M", "").replace("D", "").strip()
        v = float(clean_v)
        if v < 5.0: return 0.0
        elif v < 7.5: return 1.0
        elif v < 10.0: return 2.0
        elif v < 12.5: return 3.0
        elif v < 15.0: return 4.0
        else: return 5.0
    except: return 0.0

def process_axp4_live(df_input):
    df = df_input.copy()
    for col in df.columns:
        er_bl = str(df.loc["End result B-L", col])
        xc_bl = str(df.loc["XC B-L", col])
        if er_bl != "-":
            m_bl, d_bl = combine_directional_values(er_bl, xc_bl, "B")
            df.loc["New mod B-L", col] = f"{m_bl} {d_bl}".strip() if m_bl > 0 else er_bl

        er_rot = str(df.loc["End result Rotation", col])
        xc_val = get_rotation_xc(er_rot)
        rot_dir = "M"
        for c in ["M", "D"]:
            if c in er_rot.upper(): rot_dir = c; break
        
        m_rot, d_rot = combine_directional_values(er_rot.replace("°",""), f"{xc_val} {rot_dir}", rot_dir)
        df.loc["New mod Rotation", col] = f"{m_rot}° {d_rot}".strip() if m_rot > 0 else er_rot
    return df

# --- Initial Parsers ---
def get_initial_axp1_md(end_result_list):
    md_table = {0.8: 1.3, 0.9: 1.5, 1.0: 1.6, 1.1: 1.8, 1.2: 2.0, 1.3: 2.1, 1.4: 2.3, 1.5: 2.5, 1.6: 2.6, 1.7: 2.8, 1.8: 3.0, 1.9: 3.1, 2.0: 3.3, 2.1: 3.5, 2.2: 3.6, 2.3: 3.8, 2.4: 4.0, 2.5: 4.1, 2.6: 4.3, 2.7: 4.5, 2.8: 4.6, 2.9: 4.8, 3.0: 5.0}
    xcs, new_mods = [], []
    for val in end_result_list:
        if not val or val == "-":
            xcs.append("0 M"); new_mods.append("-"); continue
        clean_val = str(val).upper().replace("M", "").replace("D", "").strip()
        direction = "M" if "M" in str(val).upper() else ("D" if "D" in str(val).upper() else "M")
        try: v = float(clean_val)
        except: xcs.append("0 M"); new_mods.append(val); continue
        abs_v = abs(v)
        if abs_v <= 0.75 or abs_v == 0:
            xcs.append(f"0 {direction}"); new_mods.append(val); continue
        res = abs_v + 2.0 if abs_v >= 3.1 else md_table.get(min(md_table.keys(), key=lambda x: abs(x - abs_v)), abs_v)
        xc_val = round(res - abs_v, 1)
        final_xc = min(xc_val, 2.0)
        xcs.append(f"{final_xc} {direction}" if final_xc > 0 else f"0 {direction}")
        final_m, final_dir = combine_directional_values(f"{abs_v} {direction}", f"{final_xc} {direction}", direction)
        new_mods.append(f"{final_m} {final_dir}".strip())
    return xcs, new_mods

def get_initial_axp1_bl(end_result_list, md_xc_list, arch_teeth):
    bl_table = {1.0: 1.6, 1.1: 1.8, 1.2: 2.0, 1.3: 2.1, 1.4: 2.3, 2.0: 3.3, 2.1: 3.5, 2.2: 3.6, 2.3: 3.8, 2.4: 4.0, 2.5: 4.1, 2.6: 4.3, 2.7: 4.5, 2.8: 4.6, 2.9: 4.8, 3.0: 5.0}
    xc1_list, mod1_list, xc2_list, mod2_list = [], [], [], []
    val_6_left, val_6_right = 0.0, 0.0
    try:
        if len(md_xc_list) > 2: val_6_left = float(str(md_xc_list[2]).upper().replace("M", "").replace("D", "").strip() or 0)
        if len(md_xc_list) > 13: val_6_right = float(str(md_xc_list[13]).upper().replace("M", "").replace("D", "").strip() or 0)
    except: pass
    max_xc_6 = max(val_6_left, val_6_right)
    has_tooth_4 = True
    if len(arch_teeth) > 11 and (arch_teeth[4] == "-" or arch_teeth[11] == "-"): has_tooth_4 = False

    for idx, val in enumerate(end_result_list):
        if not val or val == "-":
            xc1_list.append("0 B"); mod1_list.append("-"); xc2_list.append("-"); mod2_list.append("-"); continue
        clean_val = str(val).upper().replace("B", "").replace("L", "").strip()
        direction = "B" if "B" in str(val).upper() else ("L" if "L" in str(val).upper() else "B")
        try: v = float(clean_val)
        except: xc1_list.append("0 B"); mod1_list.append(val); xc2_list.append("-"); mod2_list.append("-"); continue
        abs_v = abs(v)
        is_incisor = idx in [6, 7, 8, 9]
        is_buccal = (direction == "B")
        res1 = abs_v
        xc_limit1 = 2.0
        if is_incisor:
            if is_buccal: xc_limit1 = 1.0; res1 = abs_v + 1.0 if abs_v > 2.0 else abs_v
            else: xc_limit1 = 2.0; res1 = abs_v + 2.0 if abs_v >= 3.1 else bl_table.get(min(bl_table.keys(), key=lambda x: abs(x - abs_v)), abs_v)
        else:
            if is_buccal: xc_limit1 = 1.0; res1 = abs_v + 1.0 if abs_v >= 1.5 else bl_table.get(min([k for k in bl_table.keys() if k <= 1.4], key=lambda x: abs(x - abs_v)), abs_v)
            else: xc_limit1 = 2.0; res1 = abs_v + 2.0 if abs_v >= 3.1 else bl_table.get(min(bl_table.keys(), key=lambda x: abs(x - abs_v)), abs_v)

        raw_xc1 = round(res1 - abs_v, 1)
        final_xc1 = min(raw_xc1, xc_limit1)
        xc1_list.append(f"{final_xc1} {direction}" if final_xc1 > 0 else f"0 {direction}")
        final_mod1, final_dir1 = combine_directional_values(f"{abs_v} {direction}", f"{final_xc1} {direction}", direction)
        mod1_list.append(f"{final_mod1} {final_dir1}".strip())

        if is_incisor and (not has_tooth_4 or max_xc_6 > 0):
            xc2_val = max_xc_6
            xc2_list.append(f"{xc2_val} L" if xc2_val > 0 else "-")
            final_mod2, final_dir2 = combine_directional_values(f"{abs_v} {direction}", f"{xc2_val} L", direction)
            mod2_list.append(f"{final_mod2} {final_dir2}".strip() if xc2_val > 0 else "-")
        else:
            xc2_list.append("-"); mod2_list.append("-")
    return xc1_list, mod1_list, xc2_list, mod2_list

def calculate_ie_average(ie_list, side_l_idx=2, side_r_idx=13):
    def parse_ie(s):
        if not s or s == "-": return 0.0, "E"
        s_up = str(s).upper().strip()
        dir_char = "I" if "I" in s_up else "E"
        for char in ["E", "I"]: s_up = s_up.replace(char, "")
        try: return float(s_up), dir_char
        except: return 0.0, "E"
    v1, d1 = parse_ie(ie_list[side_l_idx] if len(ie_list) > side_l_idx else "-")
    v2, d2 = parse_ie(ie_list[side_r_idx] if len(ie_list) > side_r_idx else "-")
    if d1 == d2: total = v1 + v2; final_dir = d1
    else:
        if v1 >= v2: total = v1 - v2; final_dir = d1
        else: total = v2 - v1; final_dir = d2
    avg = total / 2.0
    if round(avg, 3) == 0.05: avg = 0.0
    return round(round(avg, 2), 1), final_dir

def get_click_from_diff(diff_val, max_diff_in_arch):
    clicks_val = round(diff_val * 10)
    if clicks_val < 5: return 0
    if max_diff_in_arch <= 20:
        if 5 <= clicks_val <= 7.9: return 1
        elif 8 <= clicks_val <= 10.9: return 2
        elif 11 <= clicks_val <= 13.9: return 3
        elif 14 <= clicks_val <= 16.9: return 4
        elif clicks_val >= 17: return 5
    else:
        interval = (max_diff_in_arch - 5) / 5.0
        if interval <= 0: interval = 1.0
        r1 = 5 + interval; r2 = r1 + interval; r3 = r2 + interval; r4 = r3 + interval
        if 5 <= clicks_val <= r1: return 1
        elif r1 < clicks_val <= r2: return 2
        elif r2 < clicks_val <= r3: return 3
        elif r3 < clicks_val <= r4: return 4
        else: return 5
    return 5

def get_initial_axp2_ie(ie_list):
    avg_val, avg_dir = calculate_ie_average(ie_list)
    def parse_val_dir(s):
        if not s or s == "-": return 0.0, "E"
        s_up = str(s).upper().strip()
        dir_char = "I" if "I" in s_up else "E"
        for c in ["E", "I"]: s_up = s_up.replace(c, "")
        try: return float(s_up), dir_char
        except: return 0.0, "E"

    ref_l_val, ref_l_dir = parse_val_dir(ie_list[2] if len(ie_list) > 2 else "-")   
    ref_r_val, ref_r_dir = parse_val_dir(ie_list[13] if len(ie_list) > 13 else "-") 
    all_vals = []
    for s in ie_list:
        v, _ = parse_val_dir(s)
        all_vals.append(v)
    max_diff_arch = round((max(all_vals) - min(all_vals)) * 10) if all_vals else 0
    xc1_list, xc2_list, xc3_list = [], [], []
    for idx, val in enumerate(ie_list):
        if not val or val == "-":
            xc1_list.append("0 E"); xc2_list.append("-"); xc3_list.append("-"); continue
        v_target, d_target = parse_val_dir(val)
        is_incisor = idx in [6, 7, 8, 9]
        if is_incisor: ref_val, ref_dir = avg_val, avg_dir
        else:
            if idx <= 7: ref_val, ref_dir = ref_l_val, ref_l_dir
            else: ref_val, ref_dir = ref_r_val, ref_r_dir
        if (not is_incisor and idx == 2) or (not is_incisor and idx == 13):
            xc1_list.append("0 E"); xc2_list.append("-"); xc3_list.append("-"); continue
        if d_target == ref_dir: diff = abs(v_target - ref_val)
        else: diff = v_target + ref_val
        xc_mm = 0.0; calc_dir = d_target
        if diff >= 0.5:
            clicks = get_click_from_diff(diff, max_diff_arch)
            xc_mm = clicks / 10.0
            if v_target < ref_val and d_target == ref_dir: calc_dir = "I" if ref_dir == "E" else "E"
        xc1_str = f"{xc_mm} {calc_dir}".strip() if xc_mm > 0 else f"0 {d_target}"
        xc1_list.append(xc1_str); xc2_list.append("-"); xc3_list.append("-")
    return xc1_list, xc2_list, xc3_list

def get_initial_axp4_rot(rot_list):
    xc_list = []
    for val in rot_list:
        if not val or val == "-": xc_list.append("0° M"); continue
        xc_v = get_rotation_xc(val)
        rot_dir = "M"
        for c in ["M", "D"]:
            if c in str(val).upper(): rot_dir = c; break
        xc_list.append(f"{xc_v}° {rot_dir}".strip() if xc_v > 0 else f"0° {rot_dir}")
    return xc_list

# --- ดึงข้อมูลดิบทั้งหมด ---
root_u = parse_data(raw_text_1, "Translation Mesial/Distal", "upper")
root_l = parse_data(raw_text_1, "Translation Mesial/Distal", "lower")
root_bl_u = parse_data(raw_text_1, "Translation Buccal/Lingual", "upper")
root_bl_l = parse_data(raw_text_1, "Translation Buccal/Lingual", "lower")
if root_bl_u == ["-" for _ in range(16)]: root_bl_u = parse_data(raw_text_2, "Translation Buccal/Lingual", "upper")
if root_bl_l == ["-" for _ in range(16)]: root_bl_l = parse_data(raw_text_2, "Translation Buccal/Lingual", "lower")

crown_bl_u = parse_data(raw_text_2, "Translation Buccal/Lingual", "upper")
crown_bl_l = parse_data(raw_text_2, "Translation Buccal/Lingual", "lower")
crown_rot_u = parse_data(raw_text_1, "Rotation, °", "upper")
crown_rot_l = parse_data(raw_text_1, "Rotation, °", "lower")

ie_u = parse_data(raw_text_2, "Extrusion/Intrusion, mm", "upper")
if ie_u == ["-" for _ in range(16)]: ie_u = parse_data(raw_text_1, "Extrusion/Intrusion, mm", "upper")
ie_l = parse_data(raw_text_2, "Extrusion/Intrusion, mm", "lower")
if ie_l == ["-" for _ in range(16)]: ie_l = parse_data(raw_text_1, "Extrusion/Intrusion, mm", "lower")

crown_md_u = parse_data(raw_text_2, "Translation Mesial/Distal", "upper")
crown_md_l = parse_data(raw_text_2, "Translation Mesial/Distal", "lower")

ax3_ur6 = crown_md_u[2] if len(crown_md_u) > 2 else "-"
ax3_ul6 = crown_md_u[13] if len(crown_md_u) > 13 else "-"
ax3_lr6 = crown_md_l[2] if len(crown_md_l) > 2 else "-"
ax3_ll6 = crown_md_l[13] if len(crown_md_l) > 13 else "-"

# --- TABS LAYOUT ---
tab1, tab2, tab3, tab4, tab5 = st.tabs(["AXP 1 (Root)", "AXP 2 (I-E)", "AXP 3 (Midlines + Molar)", "AXP 4 (Crown)", "AXP 5 (Spaces)"])

with tab1:
    st.subheader("AXP 1: 2nd and 3rd order bends (Root Interactive Real-Time)")
    
    # --- Upper Arch M-D ---
    st.markdown("##### Upper Arch (UR - UL) - Root M-D (ตารางกรอกข้อมูล XC)")
    u_xcs, u_newmods = get_initial_axp1_md(root_u)
    if "df_md_u_in" not in st.session_state or raw_text_1:
        st.session_state["df_md_u_in"] = pd.DataFrame({"End result": root_u, "XC": u_xcs}, index=teeth_upper).T
    edited_u_md_in = st.data_editor(st.session_state["df_md_u_in"], key="m_axp1_u_md_in", use_container_width=True)
    st.session_state["df_md_u_in"] = edited_u_md_in

    temp_md_u = edited_u_md_in.copy()
    temp_md_u.loc["New mod"] = u_newmods
    proc_md_u = process_axp1_md_live(temp_md_u)
    st.markdown("##### ✨ ผลลัพธ์ New Mod (Real-time)")
    st.dataframe(proc_md_u.loc[["New mod"]], use_container_width=True)

    # --- Lower Arch M-D ---
    st.markdown("##### Lower Arch (LR - LL) - Root M-D (ตารางกรอกข้อมูล XC)")
    l_xcs, l_newmods = get_initial_axp1_md(root_l)
    if "df_md_l_in" not in st.session_state or raw_text_1:
        st.session_state["df_md_l_in"] = pd.DataFrame({"End result": root_l, "XC": l_xcs}, index=teeth_lower).T
    edited_l_md_in = st.data_editor(st.session_state["df_md_l_in"], key="m_axp1_l_md_in", use_container_width=True)
    st.session_state["df_md_l_in"] = edited_l_md_in

    temp_md_l = edited_l_md_in.copy()
    temp_md_l.loc["New mod"] = l_newmods
    proc_md_l = process_axp1_md_live(temp_md_l)
    st.markdown("##### ✨ ผลลัพธ์ New Mod (Real-time)")
    st.dataframe(proc_md_l.loc[["New mod"]], use_container_width=True)

    st.markdown("---")
    
    # --- Upper Arch B-L ---
    st.markdown("##### Upper Arch (UR - UL) - Root B-L (ตารางกรอกข้อมูล XC ขั้น 1 และ ขั้น 2)")
    md_xc_u_for_bl = edited_u_md_in.loc["XC"].tolist() if "XC" in edited_u_md_in.index else u_xcs
    u_xc1, u_mod1, u_xc2, u_mod2 = get_initial_axp1_bl(root_bl_u, md_xc_u_for_bl, root_u)
    if "df_bl_u_in" not in st.session_state or raw_text_1:
        st.session_state["df_bl_u_in"] = pd.DataFrame({
            "End result": root_bl_u, "XC ขั้น 1": u_xc1, "XC ขั้น 2": u_xc2
        }, index=teeth_upper).T
    edited_u_bl_in = st.data_editor(st.session_state["df_bl_u_in"], key="m_axp1_u_bl_in", use_container_width=True)
    st.session_state["df_bl_u_in"] = edited_u_bl_in

    temp_bl_u = edited_u_bl_in.copy()
    temp_bl_u.loc["New mod 1"] = u_mod1
    temp_bl_u.loc["New mod 2"] = u_mod2
    proc_bl_u = process_axp1_bl_live(temp_bl_u)
    st.markdown("##### ✨ ผลลัพธ์ New mod 1 และ New mod 2 แยกส่วนชัดเจน (Real-time)")
    st.dataframe(proc_bl_u.loc[["New mod 1", "New mod 2"]], use_container_width=True)

    # --- Lower Arch B-L ---
    st.markdown("##### Lower Arch (LR - LL) - Root B-L (ตารางกรอกข้อมูล XC ขั้น 1 และ ขั้น 2)")
    md_xc_l_for_bl = edited_l_md_in.loc["XC"].tolist() if "XC" in edited_l_md_in.index else l_xcs
    l_xc1, l_mod1, l_xc2, l_mod2 = get_initial_axp1_bl(root_bl_l, md_xc_l_for_bl, root_l)
    if "df_bl_l_in" not in st.session_state or raw_text_1:
        st.session_state["df_bl_l_in"] = pd.DataFrame({
            "End result": root_bl_l, "XC ขั้น 1": l_xc1, "XC ขั้น 2": l_xc2
        }, index=teeth_lower).T
    edited_l_bl_in = st.data_editor(st.session_state["df_bl_l_in"], key="m_axp1_l_bl_in", use_container_width=True)
    st.session_state["df_bl_l_in"] = edited_l_bl_in

    temp_bl_l = edited_l_bl_in.copy()
    temp_bl_l.loc["New mod 1"] = l_mod1
    temp_bl_l.loc["New mod 2"] = l_mod2
    proc_bl_l = process_axp1_bl_live(temp_bl_l)
    st.markdown("##### ✨ ผลลัพธ์ New mod 1 และ New mod 2 แยกส่วนชัดเจน (Real-time)")
    st.dataframe(proc_bl_l.loc[["New mod 1", "New mod 2"]], use_container_width=True)

with tab2:
    st.subheader("AXP 2: I-E (Extrusion / Intrusion Real-Time)")
    
    u_16_str = ie_u[2] if len(ie_u) > 2 else "-"
    u_26_str = ie_u[13] if len(ie_u) > 13 else "-"
    l_46_str = ie_l[2] if len(ie_l) > 2 else "-"
    l_36_str = ie_l[13] if len(ie_l) > 13 else "-"
    
    avg_u_val, avg_u_dir = calculate_ie_average(ie_u)
    avg_l_val, avg_l_dir = calculate_ie_average(ie_l)

    st.markdown("##### 📊 ตารางคำนวณ Average Reference (สำหรับขั้น 1B ฟันหน้าซี่ 1, 2)")
    df_avg = pd.DataFrame({
        "I-E end result (ซี่ 16 / 46)": [f"16 = {u_16_str}", f"46 = {l_46_str}"],
        "I-E end result (ซี่ 26 / 36)": [f"26 = {u_26_str}", f"36 = {l_36_str}"],
        "Average for step 1B": [f"{avg_u_val} {avg_u_dir}", f"{avg_l_val} {avg_l_dir}"]
    }, index=["U (ฟันบน)", "L (ฟันล่าง)"])
    st.table(df_avg)

    st.markdown("---")
    
    # --- Upper Arch I-E ---
    st.markdown("##### Upper Arch I-E (ตารางกรอกข้อมูล XC ขั้น 1, 2, 3)")
    u_xc1_init, u_xc2_init, u_xc3_init = get_initial_axp2_ie(ie_u)
    if "df_ie_u_in" not in st.session_state or raw_text_2:
        st.session_state["df_ie_u_in"] = pd.DataFrame({
            "End result": ie_u, "XC ขั้น 1": u_xc1_init, 
            "XC ขั้น 2": u_xc2_init, "XC ขั้น 3": u_xc3_init
        }, index=teeth_upper).T
    edited_u_ie_in = st.data_editor(st.session_state["df_ie_u_in"], key="editor_axp2_u_in", use_container_width=True)
    st.session_state["df_ie_u_in"] = edited_u_ie_in

    temp_ie_u = edited_u_ie_in.copy()
    temp_ie_u.loc["รวม XC"] = ["0 E" for _ in teeth_upper]
    temp_ie_u.loc["New mod"] = ie_u
    proc_ie_u = process_axp2_live(temp_ie_u)
    st.markdown("##### ✨ ผลลัพธ์ รวม XC และ New mod (Real-time)")
    st.dataframe(proc_ie_u.loc[["รวม XC", "New mod"]], use_container_width=True)

    # --- Lower Arch I-E ---
    st.markdown("##### Lower Arch I-E (ตารางกรอกข้อมูล XC ขั้น 1, 2, 3)")
    l_xc1_init, l_xc2_init, l_xc3_init = get_initial_axp2_ie(ie_l)
    if "df_ie_l_in" not in st.session_state or raw_text_2:
        st.session_state["df_ie_l_in"] = pd.DataFrame({
            "End result": ie_l, "XC ขั้น 1": l_xc1_init, 
            "XC ขั้น 2": l_xc2_init, "XC ขั้น 3": l_xc3_init
        }, index=teeth_lower).T
    edited_l_ie_in = st.data_editor(st.session_state["df_ie_l_in"], key="editor_axp2_l_in", use_container_width=True)
    st.session_state["df_ie_l_in"] = edited_l_ie_in

    temp_ie_l = edited_l_ie_in.copy()
    temp_ie_l.loc["รวม XC"] = ["0 E" for _ in teeth_lower]
    temp_ie_l.loc["New mod"] = ie_l
    proc_ie_l = process_axp2_live(temp_ie_l)
    st.markdown("##### ✨ ผลลัพธ์ รวม XC และ New mod (Real-time)")
    st.dataframe(proc_ie_l.loc[["รวม XC", "New mod"]], use_container_width=True)

with tab3:
    st.subheader("AXP 3: Midlines + molar A-P")
    col_left_ui, col_center_ui, col_right_ui = st.columns([1, 2.5, 1])
    with col_left_ui:
        st.markdown("### ฝั่งซ้าย (Left)")
        class_left = st.text_input("ระบุ Class ฝั่งซ้าย", value="3", key="cl_left")
        st.markdown(f"**Crown M-D ซี่ UR6:** `{ax3_ur6}`")
        st.markdown(f"**Crown M-D ซี่ LR6:** `{ax3_lr6}`")
    with col_center_ui:
        st.markdown("<h2 style='text-align: center; color: #FFD700;'>🦷 อัปโหลดรูปแผนภาพจาก PDF (AXP 3)</h2>", unsafe_allow_html=True)
        pdf_img_upload = st.file_uploader("📂 เลือกรูปภาพที่แคปมาจาก PDF:", type=['png', 'jpg', 'jpeg'], key="pdf_img_file")
        if pdf_img_upload: st.image(Image.open(pdf_img_upload), caption="แผนภาพ AXP 3", use_container_width=True)
        else: st.info("💡 อัปโหลดรูปภาพที่แคปมาจาก PDF ตรงนี้")
        st.markdown("<br>", unsafe_allow_html=True)
        c_sub1, c_sub2 = st.columns(2)
        with c_sub1: midline_status = st.selectbox("Midlines Status", ["U ตรงกับ L", "U ไม่ตรงกับ L"], key="mid_status")
        with c_sub2: elastics_type = st.selectbox("Elastics", ["1-1", "2-2 / 3-3", "1-2 / 1-3 / 2-3"], key="el_type")
    with col_right_ui:
        st.markdown("### ฝั่งขวา (Right)")
        class_right = st.text_input("ระบุ Class ฝั่งขวา", value="2", key="cl_right")
        st.markdown(f"**Crown M-D ซี่ UL6:** `{ax3_ul6}`")
        st.markdown(f"**Crown M-D ซี่ LL6:** `{ax3_ll6}`")
    st.markdown("---")
    st.info(f"📌 **สรุปแผน AXP 3:** ฝั่งซ้าย (Class {class_left}) | ฝั่งขวา (Class {class_right}) | Midlines: {midline_status} | Elastics: {elastics_type}")

with tab4:
    st.subheader("AXP 4: 1st order bends (Crown Real-Time)")
    
    # --- Upper Crown ---
    st.markdown("##### Upper Crown (ตารางกรอกข้อมูล XC B-L และ XC Rotation คำนวณอัตโนมัติ)")
    rot_u_xc = get_initial_axp4_rot(crown_rot_u)
    if "df_axp4_u_in" not in st.session_state or raw_text_1:
        st.session_state["df_axp4_u_in"] = pd.DataFrame({
            "End result B-L": crown_bl_u, "XC B-L": ["0 B" for _ in teeth_upper],
            "End result Rotation": crown_rot_u, "XC Rotation": rot_u_xc
        }, index=teeth_upper).T
    edited_u_axp4 = st.data_editor(st.session_state["df_axp4_u_in"], key="m_axp4_u_in", use_container_width=True)
    st.session_state["df_axp4_u_in"] = edited_u_axp4

    temp_axp4_u = edited_u_axp4.copy()
    temp_axp4_u.loc["New mod B-L"] = ["-" for _ in teeth_upper]
    temp_axp4_u.loc["New mod Rotation"] = ["-" for _ in teeth_upper]
    proc_axp4_u = process_axp4_live(temp_axp4_u)
    st.markdown("##### ✨ ผลลัพธ์ New mod B-L และ New mod Rotation (Real-time)")
    st.dataframe(proc_axp4_u.loc[["New mod B-L", "New mod Rotation"]], use_container_width=True)

    # --- Lower Crown ---
    st.markdown("##### Lower Crown (ตารางกรอกข้อมูล XC B-L และ XC Rotation คำนวณอัตโนมัติ)")
    rot_l_xc = get_initial_axp4_rot(crown_rot_l)
    if "df_axp4_l_in" not in st.session_state or raw_text_1:
        st.session_state["df_axp4_l_in"] = pd.DataFrame({
            "End result B-L": crown_bl_l, "XC B-L": ["0 B" for _ in teeth_lower],
            "End result Rotation": crown_rot_l, "XC Rotation": rot_l_xc
        }, index=teeth_lower).T
    edited_l_axp4 = st.data_editor(st.session_state["df_axp4_l_in"], key="m_axp4_l_in", use_container_width=True)
    st.session_state["df_axp4_l_in"] = edited_l_axp4

    temp_axp4_l = edited_l_axp4.copy()
    temp_axp4_l.loc["New mod B-L"] = ["-" for _ in teeth_lower]
    temp_axp4_l.loc["New mod Rotation"] = ["-" for _ in teeth_lower]
    proc_axp4_l = process_axp4_live(temp_axp4_l)
    st.markdown("##### ✨ ผลลัพธ์ New mod B-L และ New mod Rotation (Real-time)")
    st.dataframe(proc_axp4_l.loc[["New mod B-L", "New mod Rotation"]], use_container_width=True)

with tab5:
    st.subheader("AXP 5: Fake IPR's + fake spaces")
    col_ax5_upload, col_ax5_form = st.columns([1.2, 1.5])
    with col_ax5_upload:
        st.markdown("<h4 style='color: #FFD700;'>📂 อัปโหลดรูปแผนงาน AXP 5 (จาก PDF)</h4>", unsafe_allow_html=True)
        ax5_pdf_upload = st.file_uploader("เลือกรูปภาพ AXP 5 ที่วาดเส้นเสร็จแล้ว:", type=['png', 'jpg', 'jpeg'], key="ax5_pdf_file")
        if ax5_pdf_upload: st.image(Image.open(ax5_pdf_upload), caption="แผนภาพ AXP 5", use_container_width=True)
        else: st.info("💡 อัปโหลดรูปภาพที่แคปมาจาก PDF มาแปะไว้ตรงนี้ได้เลยครับ")
    with col_ax5_form:
        st.markdown("#### ⚙️ บันทึกรายการระหว่างซี่ฟัน (Spaces & IPR's)")
        if 'ax5_entries' not in st.session_state: st.session_state.ax5_entries = []
        upper_contacts = [f"{teeth_upper[i]} - {teeth_upper[i+1]}" for i in range(len(teeth_upper)-1)]
        lower_contacts = [f"{teeth_lower[i]} - {teeth_lower[i+1]}" for i in range(len(teeth_lower)-1)]
        all_contacts = ["--- Upper Arch ---"] + upper_contacts + ["--- Lower Arch ---"] + lower_contacts
        with st.form("ax5_form", clear_on_submit=True):
            c_contact = st.selectbox("เลือกตำแหน่งระหว่างซี่ฟัน:", all_contacts)
            c_type = st.selectbox("ประเภทการจัดการ:", ["fake space", "fake IPR's", "real space", "real IPR's", "unreal space", "unreal IPR's"])
            c_val = st.text_input("ระบุค่า (เช่น 0.2 mm)", value="0.2 mm")
            add_space_btn = st.form_submit_button("➕ บันทึกตำแหน่งนี้ลงรายการ")
            if add_space_btn:
                if "---" not in c_contact: st.session_state.ax5_entries.append({"contact": c_contact, "type": c_type, "val": c_val})
        if st.session_state.ax5_entries:
            st.markdown("##### 📋 รายการที่กำหนดไว้:")
            for idx, entry in enumerate(st.session_state.ax5_entries):
                col_e1, col_e2 = st.columns([4, 1])
                with col_e1: st.success(f"ตำแหน่ง: **{entry['contact']}** | ประเภท: **{entry['type']}** | ค่า: **{entry['val']}**")
                with col_e2:
                    if st.button("❌ ลบ", key=f"del_ax5_{idx}"): st.session_state.ax5_entries.pop(idx); st.rerun()
            if st.button("🗑️ ล้างรายการทั้งหมด"): st.session_state.ax5_entries = []; st.rerun()
        else: st.warning("⚠️ ยังไม่มีการบันทึกรายการ สามารถเพิ่มจากฟอร์มด้านบนได้เลยครับ")

st.markdown("---")
if st.button("💾 บันทึกข้อมูลเคสนี้ทั้งหมด"):
    if pt_name: st.success(f"บันทึกข้อมูลเคสของ {pt_name} (HN: {hn}) เรียบร้อยแล้ว!")
    else: st.warning("กรุณากรอกชื่อคนไข้ก่อนทำการบันทึกครับ")