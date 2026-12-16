"""แสดงผลเป็นตารางข้อความ และส่งออกไฟล์ Excel (.xlsx)"""
DISCLAIMER = ("ผลลัพธ์เป็นค่าประมาณทางวิศวกรรมเบื้องต้น (ACGIH, Lapple/Stairmand, fan laws) "
              "ไม่ใช่สเปกสินค้าจริงของไทยดัส อินดัสเทรียล ต้องให้วิศวกรตรวจทานและเทียบกับ "
              "fan curve/รุ่นสินค้าจริงก่อนเสนอราคาหรือสั่งผลิต")


def _table(headers, rows):
    rows = [[("" if v is None else str(v)) for v in r] for r in rows]
    w = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h))
         for i, h in enumerate(headers)]
    line = "  ".join(str(h).ljust(w[i]) for i, h in enumerate(headers))
    out = [line, "-" * len(line)]
    out += ["  ".join(r[i].ljust(w[i]) for i in range(len(headers))) for r in rows]
    return "\n".join(out)


def _hood_rows(res):
    for h in res["hoods"]:
        b = h["branch"]
        yield [h["id"], h["joins"], h["design_m3_h"], h["design_CFM"], b["size"], b["velocity_m_s"],
               "ผ่าน" if b["velocity_ok"] else "ต่ำ", h["hood_SP_Pa"], b["loss_Pa"],
               h["path_SP_Pa"], h["sp_ratio_to_governing"],
               "ต้องปรับ" if h["needs_balancing"] else "-"]


HOOD_HEADERS = ["จุดดูด", "เข้าท่อ", "m³/h", "CFM", "ท่อสาขา", "m/s", "ความเร็ว",
                "SP hood (Pa)", "SP ท่อสาขา (Pa)", "SP สะสมถึง collector (Pa)", "สัดส่วน SP", "balance"]
MAIN_HEADERS = ["ท่อ", "ไหลไป", "m³/h", "CFM", "ขนาด", "ที่มา", "m/s", "fpm", "ความเร็ว", "ยาว (m)",
                "ΣK", "friction (Pa)", "fittings (Pa)", "รวม (Pa)"]


def _main_rows(res):
    for m in res["mains"]:
        yield [m["id"], m["to"] or "collector", m["q_m3_h"], m["q_CFM"], m["size"],
               "กำหนด" if m["size_source"] == "existing" else "คำนวณ",
               m["velocity_m_s"], m["velocity_fpm"], "ผ่าน" if m["velocity_ok"] else "ต่ำ", m["length_m"],
               m["fittings_k"], m["friction_Pa"], m["fittings_Pa"], m["loss_Pa"]]


BREAKDOWN_TH = {
    "hood_entry_and_table_Pa": "Hood/โต๊ะ (entry + accel + grille)",
    "branch_duct_Pa": "ท่อย่อยจาก hood",
    "main_duct_Pa": "ท่อรวมรายแถว + ท่อเมน",
    "collector_Pa": "Collector (cyclone/filter)",
    "outlet_Pa": "ท่อหลัง collector / ปล่อง / return",
    "total_Pa": "รวม (ก่อน safety factor)",
}


def collector_rows(res):
    rows = []
    col = res["collector"]
    if "cyclone" in col:
        cy = col["cyclone"]
        rows.append(["Cyclone", "แบบ", cy["type"]])
        rows.append(["Cyclone", "จำนวนลูก (ขนาน)", cy["n_parallel"]])
        rows.append(["Cyclone", "CFM ต่อลูก", cy["q_each_CFM"]])
        rows.append(["Cyclone", "Inlet velocity (m/s)", cy["inlet_velocity_m_s"]])
        for k, v in cy["dimensions_mm"].items():
            rows.append(["Cyclone", f"{k} (mm)", v])
        rows.append(["Cyclone", "d50 (micron)", cy["cut_diameter_d50_micron"]])
        rows.append(["Cyclone", "ΔP (Pa)", cy["pressure_drop_Pa"]])
    if "bag_filter" in col:
        bf = col["bag_filter"]
        rows.append(["Filter", "ชนิด", bf["element"]])
        rows.append(["Filter", "Air-to-cloth (m/min)", bf["air_to_cloth_m_min"]])
        rows.append(["Filter", "Air-to-cloth (fpm)", bf["air_to_cloth_fpm"]])
        rows.append(["Filter", "พื้นที่ผ้าที่ต้องการ (m²)", bf["cloth_area_required_m2"]])
        if bf["bag_diameter_mm"]:
            rows.append(["Filter", "ขนาดถุง", f'ø{bf["bag_diameter_mm"]} mm x {bf["bag_length_m"]} m'])
        rows.append(["Filter", "พื้นที่ต่อชิ้น (m²)", bf["area_per_element_m2"]])
        rows.append(["Filter", "จำนวนชิ้นขั้นต่ำ", bf["elements_required"]])
        rows.append(["Filter", "ΔP ออกแบบ (Pa)", bf["pressure_drop_Pa"]])
    if "cartridge" in col:
        cf = col["cartridge"]
        rows.append(["Cartridge", "Air-to-cloth ออกแบบ (m/min)", cf["air_to_cloth_m_min"]])
        rows.append(["Cartridge", "Air-to-cloth ออกแบบ (fpm)", cf["air_to_cloth_fpm"]])
        rows.append(["Cartridge", "พื้นที่กรองที่ต้องการ (m²)", cf["cloth_area_required_m2"]])
        rows.append(["Cartridge", "พื้นที่กรองต่อลูก (m²)", cf["area_per_element_m2"]])
        rows.append(["Cartridge", "จำนวน cartridge ขั้นต่ำ", cf["elements_required"]])
        rows.append(["Cartridge", "พื้นที่กรองติดตั้งจริง (m²)", cf["installed_area_m2"]])
        rows.append(["Cartridge", "Air-to-cloth จริง (m/min)", cf["actual_air_to_cloth_m_min"]])
        rows.append(["Cartridge", "ΔP ออกแบบ (Pa)", cf["pressure_drop_Pa"]])
        for alt in cf["compare"]:
            rows.append(["Cartridge", f'เทียบ: ถ้าใช้ {alt["air_to_cloth_m_min"]} m/min '
                         f'({alt["air_to_cloth_fpm"]} fpm)', f'{alt["elements_required"]} ลูก'])
    if not rows:
        rows.append(["-", "ไม่มี collector", "-"])
    return rows


def blower_rows(res):
    b = res["blower"]
    rows = [
        ["ปริมาณลมรวม (m³/h)", b["airflow_m3_h"]],
        ["ปริมาณลมรวม (CFM)", b["airflow_CFM"]],
        ["SP ระบบ (Pa)", b["system_SP_Pa"]],
        ["Safety factor", b["safety_factor"]],
        ["SP ออกแบบ (Pa)", b["design_SP_Pa"]],
        ["SP ออกแบบ (in.wg)", b["design_SP_inWG"]],
        ["SP ออกแบบ (mmH2O)", b["design_SP_mmH2O"]],
        ["ประสิทธิภาพพัดลม", b["fan_efficiency"]],
        ["BHP ที่ต้องการ (hp)", b["required_BHP_hp"]],
        ["BHP ที่ต้องการ (kW)", b["required_BHP_kW"]],
        ["มอเตอร์ขั้นต่ำ (hp)", b["motor_hp_min"]],
        ["มอเตอร์ขั้นต่ำ (kW)", b["motor_kW_min"]],
    ]
    if "existing_CFM" in b:
        rows.append(["Blower เดิม (CFM)", b["existing_CFM"]])
        rows.append(["Blower เดิม / ที่ต้องการ", b["existing_vs_required"]])
    return rows


SPLIT_HEADERS = ["จุดดูด", "ลมออกแบบ (m³/h)", "ลมจริง (m³/h)", "% ของออกแบบ", "ท่อย่อย m/s"]


def _split_rows(split):
    for s in split["split"]:
        yield [s["id"], s["design_m3_h"], s["actual_m3_h"], s["percent_of_design"],
               s["branch_velocity_m_s"]]


def split_text(split):
    rows = split["split"]
    lo = min(rows, key=lambda r: r["actual_m3_h"])
    hi = max(rows, key=lambda r: r["actual_m3_h"])
    o = ["=== ลมแบ่งตามธรรมชาติ (ไม่มี damper) ===",
         f'ลมรวม {split["total_m3_h"]} m³/h  แรงดูดที่ปากเข้า collector/blower '
         f'≈ {split["inlet_suction_Pa"]} Pa',
         f'ต่ำสุด {lo["id"]} {lo["actual_m3_h"]} m³/h ({lo["percent_of_design"]}%)  '
         f'สูงสุด {hi["id"]} {hi["actual_m3_h"]} m³/h ({hi["percent_of_design"]}%)',
         _table(SPLIT_HEADERS, list(_split_rows(split))), ""]
    return "\n".join(o)


def to_text(res):
    o = []
    o.append(f'=== {res["project"]} ===')
    o.append(f'ชนิดฝุ่น: {res["material_class"]}  ความเร็วขนส่งขั้นต่ำ '
             f'{res["min_transport_velocity_m_s"]} m/s ({res["min_transport_velocity_fpm"]} fpm)')
    o.append(f'จุดดูด {res["n_hoods"]} จุด  ลมรวม {res["total_m3_h"]} m³/h ({res["total_CFM"]} CFM)  '
             f'เส้นทางที่ SP สูงสุด: {res["governing_hood"]}')
    o.append("\n[1] จุดดูดและท่อสาขา")
    o.append(_table(HOOD_HEADERS, list(_hood_rows(res))))
    if res["mains"]:
        o.append("\n[2] ท่อรวม/ท่อเมน")
        o.append(_table(MAIN_HEADERS, list(_main_rows(res))))
    o.append("\n[3] Collector")
    o.append(_table(["ส่วน", "รายการ", "ค่า"], collector_rows(res)))
    o.append("\n[4] Static pressure (เส้นทางที่ SP สูงสุด)")
    o.append(_table(["ส่วน", "Pa", "in.wg"],
                    [[BREAKDOWN_TH[k], v, round(v / 249, 2)] for k, v in res["sp_breakdown"].items()]))
    o.append("\n[5] Blower")
    o.append(_table(["รายการ", "ค่า"], blower_rows(res)))
    if res["warnings"]:
        o.append("\nข้อสังเกต")
        o += [f"- {w}" for w in res["warnings"]]
    o.append(f"\nหมายเหตุ: {DISCLAIMER}")
    return "\n".join(o)


def to_xlsx(res, path, split=None):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill

    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="1F4E78")
    warn_fill = PatternFill("solid", fgColor="FCE4D6")

    def sheet(wb, title, headers, rows, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = head_font, head_fill
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for r in rows:
            ws.append(list(r))
        for col in ws.columns:
            width = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
        ws.freeze_panes = "A2"
        return ws

    wb = Workbook()
    summary = [
        ["โครงการ", res["project"]],
        ["ชนิดฝุ่น", res["material_class"]],
        ["ความเร็วขนส่งขั้นต่ำ (m/s)", res["min_transport_velocity_m_s"]],
        ["ความเร็วขนส่งขั้นต่ำ (fpm)", res["min_transport_velocity_fpm"]],
        ["จำนวนจุดดูด", res["n_hoods"]],
        ["ลมรวมออกแบบ (m³/h)", res["total_m3_h"]],
        ["ลมรวมออกแบบ (CFM)", res["total_CFM"]],
        ["ลมรวมถ้าไม่ balance (CFM)", res["total_CFM_if_unbalanced"]],
        ["เส้นทางที่ SP สูงสุด", res["governing_hood"]],
        ["Collector", res["collector"]["type"]],
    ] + blower_rows(res)
    ws = sheet(wb, "สรุป", ["รายการ", "ค่า"], summary, first=True)
    r0 = ws.max_row + 2
    ws.cell(r0, 1, "ข้อสังเกต").font = Font(bold=True)
    for i, w in enumerate(res["warnings"] or ["-"], 1):
        cell = ws.cell(r0 + i, 1, w)
        if res["warnings"]:
            cell.fill = warn_fill
    ws.cell(r0 + len(res["warnings"] or ["-"]) + 2, 1, DISCLAIMER).alignment = Alignment(wrap_text=True)

    if split:
        sheet(wb, "ลมจริงต่อจุด", SPLIT_HEADERS, _split_rows(split))
    sheet(wb, "จุดดูด", HOOD_HEADERS, _hood_rows(res))
    if res["mains"]:
        sheet(wb, "ท่อรวม-ท่อเมน", MAIN_HEADERS, _main_rows(res))
    sheet(wb, "Collector", ["ส่วน", "รายการ", "ค่า"], collector_rows(res))

    ws = sheet(wb, "SP breakdown", ["ส่วน", "Pa", "in.wg"],
               [[BREAKDOWN_TH[k], v, round(v / 249, 2)]
                for k, v in res["sp_breakdown"].items() if k != "total_Pa"]
               + [[BREAKDOWN_TH["total_Pa"], res["sp_breakdown"]["total_Pa"],
                   round(res["sp_breakdown"]["total_Pa"] / 249, 2)]])
    chart = BarChart()
    chart.type = "bar"
    chart.title = "Static pressure แต่ละส่วน (Pa)"
    chart.legend = None
    n = len(res["sp_breakdown"]) - 1
    chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=n + 1), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=n + 1))
    chart.width, chart.height = 18, 8
    ws.add_chart(chart, "E2")

    wb.save(path)
    return path
