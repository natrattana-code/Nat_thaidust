"""สูตรพื้นฐาน (อ้างอิง references/formulas.md ของสกิล thaidust-system-design)"""
import math

# ---------------------------------------------------------------- ค่าคงที่
RHO_AIR = 1.2          # kg/m3
MU_AIR = 1.8e-5        # Pa.s
FRICTION_FACTOR = 0.025  # ท่อสังกะสี/เหล็กผิวเรียบทั่วไป
M3S_PER_CFM = 1 / 2118.9
PA_PER_INWG = 249.0
FPM_PER_MS = 196.85

# ความเร็วขนส่งขั้นต่ำ (m/s) ตามกลุ่มฝุ่น ACGIH
TRANSPORT_VELOCITY = {
    "vapor_gas_smoke": (5, 10),          # class 1
    "light_dry_dust": (10, 13),          # class 2: แป้ง สิ่งทอ ควันเชื่อม
    "general_industrial_dust": (15, 20), # class 3: ขี้เลื่อย ฝุ่นขัดกระดาษทราย ฝุ่นพลาสติก/ยาง
    "heavy_moist_dust": (20, 23),        # class 4: ฝุ่นเจียร ฝุ่นโลหะ
    "very_heavy_dust": (23, 30),         # class 5: ปูน ตะกั่ว ทราย
}

STANDARD_DUCT_MM = [100, 125, 150, 160, 200, 250, 300, 315, 350, 400,
                    450, 500, 560, 600, 630, 710, 800, 900, 1000, 1120, 1250,
                    1400, 1600, 1800, 2000]
STANDARD_DUCT_IN = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20,
                    22, 24, 26, 28, 30, 32, 34, 36, 40, 44, 48, 54, 60]

CYCLONE_RATIOS = {
    "lapple": {"H": 0.50, "W": 0.25, "De": 0.50, "Lc": 1.75, "Zc": 2.50,
               "Dd": 0.25, "S": 0.625, "k_area": 0.125, "K_pd": 8.0},
    "stairmand": {"H": 0.50, "W": 0.20, "De": 0.50, "Lc": 1.50, "Zc": 2.50,
                  "Dd": 0.375, "S": 0.50, "k_area": 0.10, "K_pd": 6.4},
}

__all__ = [
    "RHO_AIR", "MU_AIR", "FRICTION_FACTOR", "M3S_PER_CFM", "PA_PER_INWG",
    "FPM_PER_MS", "TRANSPORT_VELOCITY", "STANDARD_DUCT_MM", "STANDARD_DUCT_IN",
    "CYCLONE_RATIOS", "cfm_to_m3s", "m3s_to_cfm", "velocity_pressure",
    "standard_sizes_m", "select_round_duct", "rect_equivalent_diameter",
    "duct_loss", "cyclone_design", "bag_filter_design", "cartridge_filter_design",
    "blower_sizing", "CARTRIDGE_AIR_TO_CLOTH_M_MIN", "CARTRIDGE_AREA_M2",
]


def cfm_to_m3s(cfm):
    return cfm * M3S_PER_CFM


def m3s_to_cfm(q):
    return q / M3S_PER_CFM


def velocity_pressure(v_m_s, rho=RHO_AIR):
    """VP (Pa) = rho V^2 / 2"""
    return rho * v_m_s ** 2 / 2


def standard_sizes_m(standard="mm"):
    if standard == "inch":
        return [d * 0.0254 for d in STANDARD_DUCT_IN]
    return [d / 1000 for d in STANDARD_DUCT_MM]


def _round_area(d_m):
    return math.pi * d_m ** 2 / 4


def select_round_duct(q_m3s, v_min, safety_margin=0.10, standard="mm"):
    """เลือกท่อกลมขนาดมาตรฐาน

    คำนวณ D ที่ความเร็วออกแบบ v_min*(1+margin) แล้วปัดขึ้นเป็นขนาดมาตรฐาน
    ถ้าปัดขึ้นแล้วความเร็วจริงต่ำกว่า v_min ให้ใช้ขนาดเล็กลงหนึ่งขั้น
    (ฝุ่นห้ามตกค้างในท่อ — ความเร็วสำคัญกว่า SP)
    """
    v_design = v_min * (1 + safety_margin)
    d_calc = math.sqrt(4 * q_m3s / (math.pi * v_design))
    sizes = standard_sizes_m(standard)
    idx = next((i for i, s in enumerate(sizes) if s >= d_calc - 1e-9), len(sizes) - 1)
    d = sizes[idx]
    if q_m3s / _round_area(d) < v_min and idx > 0:
        d = sizes[idx - 1]
    return {"d_calc_m": d_calc, "d_m": d, "v_design_m_s": v_design,
            "v_actual_m_s": q_m3s / _round_area(d)}


def rect_equivalent_diameter(a_m, b_m):
    """เส้นผ่านศูนย์กลางเทียบเท่าของท่อสี่เหลี่ยมสำหรับ friction (Huebscher/ASHRAE)
    De = 1.30 (ab)^0.625 / (a+b)^0.25"""
    return 1.30 * (a_m * b_m) ** 0.625 / (a_m + b_m) ** 0.25


def duct_loss(v_m_s, d_hyd_m, length_m, fittings_k_sum=0.0, friction_factor=FRICTION_FACTOR):
    """แรงเสียดทานท่อตรง (Darcy-Weisbach) + fittings, คืน (friction_pa, fittings_pa, vp)"""
    vp = velocity_pressure(v_m_s)
    return friction_factor * (length_m / d_hyd_m) * vp, fittings_k_sum * vp, vp


def cyclone_design(q_m3s, inlet_velocity=17.5, particle_density=1500,
                   cyclone_type="lapple", effective_turns=5.5, n_parallel=1):
    """ออกแบบ cyclone ตามสัดส่วน Lapple/Stairmand (รองรับหลายลูกขนาน)"""
    r = CYCLONE_RATIOS[cyclone_type]
    q_each = q_m3s / n_parallel
    dc = math.sqrt(q_each / inlet_velocity / r["k_area"])
    keys = {"Dc_body_diameter": 1.0, "H_inlet_height": r["H"], "W_inlet_width": r["W"],
            "De_outlet_diameter": r["De"], "Lc_cylinder_length": r["Lc"],
            "Zc_cone_length": r["Zc"], "Dd_dust_outlet_diameter": r["Dd"],
            "S_outlet_duct_depth": r["S"]}
    dims_mm = {k: round(f * dc * 1000, 1) for k, f in keys.items()}
    w = r["W"] * dc
    d50 = math.sqrt(9 * MU_AIR * w / (2 * math.pi * effective_turns * inlet_velocity
                                      * (particle_density - RHO_AIR)))
    return {
        "type": cyclone_type,
        "n_parallel": n_parallel,
        "q_each_CFM": round(m3s_to_cfm(q_each)),
        "inlet_velocity_m_s": inlet_velocity,
        "dimensions_mm": dims_mm,
        "cut_diameter_d50_micron": round(d50 * 1e6, 2),
        "pressure_drop_Pa": round(r["K_pd"] * velocity_pressure(inlet_velocity), 1),
    }


def bag_filter_design(q_m3s, air_to_cloth_m_min=1.2, pressure_drop_pa=1000,
                      bag_diameter_mm=160, bag_length_m=2.5, cartridge_area_m2=None):
    """ขนาด bag filter / cartridge จาก air-to-cloth ratio

    air_to_cloth_m_min: ความเร็วผ่านผ้า (m³/min ต่อ m²) — pulse-jet ฝุ่นละเอียด
    ทั่วไป 0.9–1.5 (≈3–5 fpm). ฝุ่นขัดพลาสติก/สีละเอียดควรใช้ค่าต่ำ
    pressure_drop_pa: ค่าออกแบบเมื่อผ้าเริ่มสกปรก (ปกติ 750–1500 Pa)
    """
    area = q_m3s * 60 / air_to_cloth_m_min
    if cartridge_area_m2:
        per_elem = cartridge_area_m2
        kind = "cartridge"
    else:
        per_elem = math.pi * bag_diameter_mm / 1000 * bag_length_m
        kind = "bag"
    n = math.ceil(area / per_elem)
    return {
        "element": kind,
        "air_to_cloth_m_min": air_to_cloth_m_min,
        "air_to_cloth_fpm": round(air_to_cloth_m_min * 3.281, 2),
        "cloth_area_required_m2": round(area, 1),
        "area_per_element_m2": round(per_elem, 3),
        "elements_required": n,
        "bag_diameter_mm": None if cartridge_area_m2 else bag_diameter_mm,
        "bag_length_m": None if cartridge_area_m2 else bag_length_m,
        "pressure_drop_Pa": pressure_drop_pa,
    }


# Cartridge (pleated) สำหรับฝุ่นขัดพลาสติกละเอียด
# - Processing Magazine, "Filter selection criteria for dry dust collection systems":
#   cartridge collector ควรใช้ filter velocity <= 1.5 fpm (≈0.46 m/min), ฝุ่นยากมาก <= 1.0 fpm
# - Camfil APC, "Air to Cloth Ratio": งานเชื่อมมือ (ฝุ่น/ฟูมละเอียด) 2.5–3.5 fpm
# ใช้ค่ากลาง 2.0 fpm ≈ 0.6 m/min เป็นค่าเริ่มต้น ควรยืนยันกับผู้ผลิต cartridge
CARTRIDGE_AIR_TO_CLOTH_M_MIN = 0.6
CARTRIDGE_AREA_M2 = 20.0


def cartridge_filter_design(q_m3s, air_to_cloth_m_min=CARTRIDGE_AIR_TO_CLOTH_M_MIN,
                            area_per_cartridge_m2=CARTRIDGE_AREA_M2, pressure_drop_pa=1000,
                            compare_air_to_cloth=(0.8,)):
    """จำนวน cartridge = ceil( Q[m³/min] / air-to-cloth / พื้นที่ต่อลูก )

    compare_air_to_cloth: ค่า air-to-cloth อื่นที่ต้องการเทียบจำนวนลูก
    """
    q_min = q_m3s * 60

    def count(ac):
        return math.ceil(round(q_min / ac / area_per_cartridge_m2, 6))

    area = q_min / air_to_cloth_m_min
    n = count(air_to_cloth_m_min)
    return {
        "element": "cartridge",
        "air_to_cloth_m_min": air_to_cloth_m_min,
        "air_to_cloth_fpm": round(air_to_cloth_m_min * 3.281, 2),
        "cloth_area_required_m2": round(area, 1),
        "area_per_element_m2": area_per_cartridge_m2,
        "elements_required": n,
        "installed_area_m2": round(n * area_per_cartridge_m2, 1),
        "actual_air_to_cloth_m_min": round(q_min / (n * area_per_cartridge_m2), 3),
        "bag_diameter_mm": None,
        "bag_length_m": None,
        "pressure_drop_Pa": pressure_drop_pa,
        "compare": [{"air_to_cloth_m_min": ac, "air_to_cloth_fpm": round(ac * 3.281, 2),
                     "elements_required": count(ac)} for ac in compare_air_to_cloth],
    }


def blower_sizing(q_m3s, total_sp_pa, fan_eff=0.65, motor_eff=0.90, safety_factor=0.15):
    """กำลัง blower: BHP = CFM × SP(inWG) / (6356 × η_fan)"""
    sp = total_sp_pa * (1 + safety_factor)
    cfm = m3s_to_cfm(q_m3s)
    sp_in = sp / PA_PER_INWG
    bhp_hp = cfm * sp_in / (6356 * fan_eff)
    bhp_kw = q_m3s * sp / 1000 / fan_eff
    return {
        "airflow_CFM": round(cfm),
        "airflow_m3_h": round(q_m3s * 3600),
        "system_SP_Pa": round(total_sp_pa, 1),
        "safety_factor": safety_factor,
        "design_SP_Pa": round(sp, 1),
        "design_SP_inWG": round(sp_in, 2),
        "design_SP_mmH2O": round(sp / 9.80665, 1),
        "fan_efficiency": fan_eff,
        "required_BHP_kW": round(bhp_kw, 2),
        "required_BHP_hp": round(bhp_hp, 2),
        "motor_kW_min": round(bhp_kw / motor_eff, 2),
        "motor_hp_min": round(bhp_hp / motor_eff, 2),
    }
