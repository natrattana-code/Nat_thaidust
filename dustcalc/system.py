"""คำนวณทั้งระบบจากไฟล์ config (YAML/JSON): จุดดูด -> ท่อสาขา -> ท่อเมน -> collector -> blower

โครงสร้างท่อรุ่นนี้เป็นแบบ "ท่อเมนเส้นเดียว": ท่อเมนเรียงจากปลายไกลสุดไปหา blower
จุดดูดแต่ละจุดต่อท่อสาขาเข้าท่อเมนช่วงที่ระบุใน `joins`
ลมในท่อเมนช่วงใดๆ = ผลรวม CFM ของจุดดูดที่เข้าช่วงนั้นและช่วงก่อนหน้า
"""
import json
import math
from pathlib import Path

from . import core as c


class ConfigError(ValueError):
    pass


def load_config(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        import yaml
        return yaml.safe_load(text)
    return json.loads(text)


# ---------------------------------------------------------------- helpers
def _fixed_size(spec):
    """อ่านขนาดท่อที่กำหนดเอง (ท่อเดิมหน้างาน) -> (area_m2, d_hyd_m, label) หรือ None"""
    if not spec:
        return None
    if "diameter_in" in spec:
        d = spec["diameter_in"] * 0.0254
        return math.pi * d ** 2 / 4, d, f'ø{spec["diameter_in"]}"'
    if "diameter_mm" in spec:
        d = spec["diameter_mm"] / 1000
        return math.pi * d ** 2 / 4, d, f'ø{spec["diameter_mm"]} mm'
    if "rect_in" in spec:
        a, b = (x * 0.0254 for x in spec["rect_in"])
        w, h = spec["rect_in"]
        return a * b, c.rect_equivalent_diameter(a, b), f'{w}x{h}"'
    if "rect_mm" in spec:
        a, b = (x / 1000 for x in spec["rect_mm"])
        w, h = spec["rect_mm"]
        return a * b, c.rect_equivalent_diameter(a, b), f"{w}x{h} mm"
    raise ConfigError(f"ไม่รู้จักขนาดท่อ: {spec}")


def _size_label(d_m, standard):
    if standard == "inch":
        return f'ø{round(d_m / 0.0254)}"'
    return f"ø{round(d_m * 1000)} mm"


def _segment(q_m3s, seg, v_min, g):
    """คำนวณท่อหนึ่งช่วง คืน dict ผลลัพธ์"""
    fixed = _fixed_size(seg.get("size"))
    if fixed:
        area, d_hyd, label = fixed
        v = q_m3s / area
        d_calc = None
        source = "existing"
    else:
        sel = c.select_round_duct(q_m3s, v_min, g["velocity_margin"], g["duct_standard"])
        d_hyd, v, d_calc = sel["d_m"], sel["v_actual_m_s"], sel["d_calc_m"]
        label = _size_label(d_hyd, g["duct_standard"])
        source = "calculated"
    length = seg.get("length_m", 0.0)
    k = seg.get("fittings_k", 0.0)
    fr, fit, vp = c.duct_loss(v, d_hyd, length, k, g["friction_factor"])
    return {
        "q_CFM": round(c.m3s_to_cfm(q_m3s)),
        "q_m3_h": round(q_m3s * 3600),
        "size": label,
        "size_source": source,
        "d_calc_mm": round(d_calc * 1000) if d_calc else None,
        "d_hydraulic_mm": round(d_hyd * 1000),
        "velocity_m_s": round(v, 2),
        "velocity_fpm": round(v * c.FPM_PER_MS),
        "v_min_m_s": v_min,
        "velocity_ok": v >= v_min - 1e-9,
        "vp_Pa": round(vp, 1),
        "length_m": length,
        "fittings_k": k,
        "friction_Pa": round(fr, 1),
        "fittings_Pa": round(fit, 1),
        "loss_Pa": round(fr + fit, 1),
    }


def _hood_cfm(h):
    """ลมของจุดดูด: cfm, m3_h หรือ face_size_mm [กว้าง, ยาว] x face_velocity_m_s"""
    if "cfm" in h:
        return h["cfm"]
    if "m3_h" in h:
        return c.m3s_to_cfm(h["m3_h"] / 3600)
    if "face_size_mm" in h and "face_velocity_m_s" in h:
        a, b = h["face_size_mm"]
        return c.m3s_to_cfm(a / 1000 * b / 1000 * h["face_velocity_m_s"])
    raise ConfigError(f'จุดดูด {h.get("id")}: ต้องระบุ cfm, m3_h หรือ face_size_mm + face_velocity_m_s')


def _expand_hoods(hoods):
    out = []
    for h in hoods:
        h = dict(h)
        h["cfm"] = _hood_cfm(h)
        qty = int(h.get("qty", 1))
        for i in range(qty):
            hh = dict(h)
            hh.pop("qty", None)
            if qty > 1:
                hh["id"] = f'{h["id"]}-{i + 1:02d}'
            out.append(hh)
    return out


# ---------------------------------------------------------------- main
def design_from_config(cfg):
    material = cfg.get("material_class", "general_industrial_dust")
    if material not in c.TRANSPORT_VELOCITY:
        raise ConfigError(f"material_class ต้องเป็นหนึ่งใน {list(c.TRANSPORT_VELOCITY)}")
    v_min = cfg.get("min_transport_velocity_m_s") or c.TRANSPORT_VELOCITY[material][0]
    g = {
        "duct_standard": cfg.get("duct_standard", "mm"),
        "velocity_margin": cfg.get("velocity_margin", 0.10),
        "friction_factor": cfg.get("friction_factor", c.FRICTION_FACTOR),
    }
    hoods = _expand_hoods(cfg.get("hoods") or [])
    mains = cfg.get("mains") or []
    if not hoods:
        raise ConfigError("ต้องมีจุดดูด (hoods) อย่างน้อย 1 จุด")
    main_ids = [m["id"] for m in mains]

    # --- ท่อเมน/ท่อรวม: โครงสร้างแบบต้นไม้
    # ถ้าไม่มีช่วงไหนระบุ `to` จะต่อกันเป็นเส้นเดียวตามลำดับ (ช่วงสุดท้ายเข้า collector)
    # ถ้าระบุ `to` ให้ใช้ id ของช่วงที่ไหลไปหา, ไม่ระบุ/null = เข้า collector
    explicit = any("to" in m for m in mains)
    down = {}
    for i, m in enumerate(mains):
        if explicit:
            down[m["id"]] = m.get("to")
        else:
            down[m["id"]] = mains[i + 1]["id"] if i + 1 < len(mains) else None
    for mid, nxt in down.items():
        if nxt is not None and nxt not in down:
            raise ConfigError(f'ท่อ {mid}: to "{nxt}" ไม่มีในรายการท่อ')

    def path(mid):
        seen = []
        while mid is not None:
            if mid in seen:
                raise ConfigError(f"ท่อวนเป็นวง: {' -> '.join(seen + [mid])}")
            seen.append(mid)
            mid = down[mid]
        return seen

    paths = {mid: path(mid) for mid in main_ids}
    q_by_main = {mid: 0.0 for mid in main_ids}
    for h in hoods:
        j = h.get("joins")
        if mains and j not in q_by_main:
            raise ConfigError(f'จุดดูด {h["id"]}: joins "{j}" ไม่มีในท่อเมน {main_ids}')
        if j in q_by_main:
            for mid in paths[j]:
                q_by_main[mid] += c.cfm_to_m3s(h["cfm"])
    main_results = []
    for m in mains:
        q = q_by_main[m["id"]]
        if q <= 0:
            raise ConfigError(f'ท่อ {m["id"]} ไม่มีลมไหลผ่าน (ยังไม่มีจุดดูดต่อเข้าก่อนหน้า)')
        r = _segment(q, m, v_min, g)
        r["id"] = m["id"]
        r["to"] = down[m["id"]]
        main_results.append(r)
    loss_by_id = {r["id"]: r["loss_Pa"] for r in main_results}
    loss_downstream = {mid: sum(loss_by_id[x] for x in paths[mid]) for mid in main_ids}

    # --- จุดดูด + ท่อสาขา
    hood_results = []
    for h in hoods:
        q = c.cfm_to_m3s(h["cfm"])
        r = _segment(q, h.get("branch") or {}, v_min, g)
        fh = h.get("hood_loss_coeff", 0.5)
        hood_sp = (1 + fh) * r["vp_Pa"] + h.get("extra_loss_pa", 0.0)
        path = hood_sp + r["loss_Pa"] + loss_downstream.get(h.get("joins"), 0.0)
        hood_results.append({
            "id": h["id"], "joins": h.get("joins"), "design_CFM": round(h["cfm"]),
            "design_m3_h": round(q * 3600),
            "branch": r, "hood_loss_coeff": fh,
            "extra_loss_Pa": h.get("extra_loss_pa", 0.0),
            "hood_SP_Pa": round(hood_sp, 1),
            "path_SP_Pa": round(path, 1),
        })

    gov = max(hood_results, key=lambda x: x["path_SP_Pa"])
    tol = cfg.get("balance_tolerance", 0.20)
    q_total_corr = 0.0
    for hr in hood_results:
        ratio = hr["path_SP_Pa"] / gov["path_SP_Pa"]
        hr["sp_ratio_to_governing"] = round(ratio, 3)
        # ถ้าไม่ใส่ damper ลมจะไหลเข้าทางที่ต้านน้อยกว่ามากขึ้น: Q' = Q sqrt(SPgov/SP)
        hr["flow_if_unbalanced_CFM"] = round(hr["design_CFM"] * math.sqrt(1 / ratio))
        hr["needs_balancing"] = ratio < 1 - tol
        q_total_corr += hr["flow_if_unbalanced_CFM"]

    q_total = sum(c.cfm_to_m3s(h["cfm"]) for h in hoods)

    # --- collector
    col = cfg.get("collector", {"type": "cartridge"})
    ctype = col.get("type", "cartridge")
    collector = {"type": ctype}
    collector_dp = 0.0
    if "cyclone" in ctype:
        cy = col.get("cyclone", {})
        collector["cyclone"] = c.cyclone_design(
            q_total, cy.get("inlet_velocity", 17.5), cfg.get("particle_density", 1500),
            cy.get("type", "lapple"), cy.get("effective_turns", 5.5), cy.get("n_parallel", 1))
        collector_dp += collector["cyclone"]["pressure_drop_Pa"]
    if "bag_filter" in ctype:
        bf = col.get("bag_filter", {})
        collector["bag_filter"] = c.bag_filter_design(
            q_total, bf.get("air_to_cloth_m_min", 1.2), bf.get("pressure_drop_pa", 1000),
            bf.get("bag_diameter_mm", 160), bf.get("bag_length_m", 2.5),
            bf.get("cartridge_area_m2"))
        collector_dp += collector["bag_filter"]["pressure_drop_Pa"]
    if "cartridge" in ctype:
        cf = col.get("cartridge", {})
        collector["cartridge"] = c.cartridge_filter_design(
            q_total, cf.get("air_to_cloth_m_min", c.CARTRIDGE_AIR_TO_CLOTH_M_MIN),
            cf.get("area_per_cartridge_m2", c.CARTRIDGE_AREA_M2),
            cf.get("pressure_drop_pa", 1000), tuple(cf.get("compare_air_to_cloth", [0.8])))
        collector_dp += collector["cartridge"]["pressure_drop_Pa"]
    valid = ("cyclone", "bag_filter", "cartridge", "cyclone+bag_filter", "cyclone+cartridge", "none")
    if ctype not in valid:
        raise ConfigError(f"collector.type ต้องเป็นหนึ่งใน {', '.join(valid)}")

    # --- ท่อหลัง collector -> blower -> ปล่อง/return
    outlet = None
    outlet_loss = 0.0
    if cfg.get("outlet"):
        o = cfg["outlet"]
        # หลัง filter เป็นลมสะอาด ไม่ต้องเช็กความเร็วขนส่ง
        n_par = int(o.get("parallel", 1))
        v_out = o.get("design_velocity_m_s", v_min) if o.get("size") is None else 0.0
        outlet = _segment(q_total / n_par, o, v_out, g)
        outlet["parallel"] = n_par
        outlet["extra_loss_Pa"] = o.get("extra_loss_pa", 0.0)
        outlet_loss = outlet["loss_Pa"] + outlet["extra_loss_Pa"]

    gov_hood_side = gov["hood_SP_Pa"] + gov["branch"]["loss_Pa"]
    gov_main = loss_downstream.get(gov["joins"], 0.0)
    breakdown = {
        "hood_entry_and_table_Pa": round(gov["hood_SP_Pa"], 1),
        "branch_duct_Pa": round(gov["branch"]["loss_Pa"], 1),
        "main_duct_Pa": round(gov_main, 1),
        "collector_Pa": round(collector_dp, 1),
        "outlet_Pa": round(outlet_loss, 1),
    }
    total_sp = gov_hood_side + gov_main + collector_dp + outlet_loss
    breakdown["total_Pa"] = round(total_sp, 1)

    b = cfg.get("blower", {})
    blower = c.blower_sizing(q_total, total_sp, b.get("fan_eff", 0.65),
                             b.get("motor_eff", 0.90), b.get("safety_factor", 0.15))
    if b.get("existing_CFM"):
        blower["existing_CFM"] = b["existing_CFM"]
        blower["existing_vs_required"] = round(b["existing_CFM"] / blower["airflow_CFM"], 2)

    warnings = []
    vmin_fpm = round(v_min * c.FPM_PER_MS)
    low = {}
    for hr in hood_results:
        b_ = hr["branch"]
        if not b_["velocity_ok"]:
            low.setdefault((b_["size"], b_["velocity_m_s"], b_["velocity_fpm"]), []).append(hr["id"])
    for (size, vms, fpm), ids in low.items():
        warnings.append(f'ท่อสาขา {size} ({len(ids)} จุด: {", ".join(ids)}): ความเร็ว {vms} m/s '
                        f'({fpm} fpm) ต่ำกว่าขั้นต่ำ {v_min} m/s ({vmin_fpm} fpm) ฝุ่นอาจตกค้าง')
    for r in main_results:
        if not r["velocity_ok"]:
            warnings.append(f'ท่อ {r["id"]} {r["size"]}: ความเร็ว {r["velocity_m_s"]} m/s '
                            f'({r["velocity_fpm"]} fpm) ต่ำกว่าขั้นต่ำ {v_min} m/s ({vmin_fpm} fpm) '
                            f'ฝุ่นอาจตกค้าง')
    unbalanced = [hr["id"] for hr in hood_results if hr["needs_balancing"]]
    if unbalanced:
        warnings.append(f'จุดดูดที่ SP ต่ำกว่าเส้นทางหลักเกิน {int(tol * 100)}% '
                        f'(ต้องใส่ damper หรือลดขนาดท่อสาขา): {", ".join(unbalanced)}')
    if total_sp > 4500:
        warnings.append(f"SP รวม {round(total_sp)} Pa สูงผิดปกติ ควรแบ่งระบบย่อยหรือทบทวนท่อ")

    return {
        "project": cfg.get("project", ""),
        "material_class": material,
        "min_transport_velocity_m_s": v_min,
        "min_transport_velocity_fpm": round(v_min * c.FPM_PER_MS),
        "n_hoods": len(hoods),
        "total_CFM": round(c.m3s_to_cfm(q_total)),
        "total_m3_h": round(q_total * 3600),
        "total_CFM_if_unbalanced": round(q_total_corr),
        "governing_hood": gov["id"],
        "hoods": hood_results,
        "mains": main_results,
        "collector": collector,
        "outlet": outlet,
        "sp_breakdown": breakdown,
        "blower": blower,
        "warnings": warnings,
    }
