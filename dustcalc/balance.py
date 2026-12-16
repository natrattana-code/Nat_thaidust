"""ลมแบ่งตามธรรมชาติ (natural balance) เมื่อไม่มี damper ปรับ

ระบบจริงไม่ได้แบ่งลมตาม CFM ที่ออกแบบ: ทุกเส้นทางจากจุดดูดไปถึงปาก collector/blower
ต้องมีแรงดันตกเท่ากัน ลมจึงไหลเข้าทางที่ต้านน้อยมากกว่า
ฟังก์ชันนี้หาลมของแต่ละจุดที่ลมรวมเท่ากับค่าที่กำหนด (เช่น ลมตามป้าย blower)
โดยถือว่าความดันตกทุกส่วนแปรตาม Q² (λ คงที่, ΣK คงที่, grille/plenum ก็คิดแบบ Q²)

ใช้ได้เฉพาะเมื่อทุกท่อกำหนดขนาดไว้ (size:) เช่น ตรวจระบบเดิม
"""
import copy
import math

from . import core as c
from .system import ConfigError, _expand_hoods, design_from_config


def natural_split(cfg, total_cfm=None, iterations=200, tol=1e-5):
    hoods0 = _expand_hoods(cfg.get("hoods") or [])
    for h in hoods0:
        if not (h.get("branch") or {}).get("size"):
            raise ConfigError(f'จุดดูด {h["id"]}: natural split ต้องกำหนดขนาดท่อย่อย (branch.size)')
    for m in cfg.get("mains") or []:
        if not m.get("size"):
            raise ConfigError(f'ท่อ {m["id"]}: natural split ต้องกำหนดขนาดท่อ (size)')
    q_design = [h["cfm"] for h in hoods0]
    total = total_cfm or sum(q_design)
    scale = total / sum(q_design)
    q = [x * scale for x in q_design]

    def run(qs):
        c2 = copy.deepcopy(cfg)
        hs = []
        for h, qi, q0 in zip(hoods0, qs, q_design):
            hh = copy.deepcopy(h)
            for k in ("m3_h", "face_size_mm", "face_velocity_m_s"):
                hh.pop(k, None)
            hh["cfm"] = qi
            hh["extra_loss_pa"] = h.get("extra_loss_pa", 0.0) * (qi / q0) ** 2
            hs.append(hh)
        c2["hoods"] = hs
        return design_from_config(c2)

    for _ in range(iterations):
        res = run(q)
        sp = [h["path_SP_Pa"] for h in res["hoods"]]
        target = sum(s * qi for s, qi in zip(sp, q)) / sum(q)   # ถ่วงด้วยลม
        new = [qi * math.sqrt(target / s) for qi, s in zip(q, sp)]
        k = total / sum(new)
        new = [x * k for x in new]
        err = max(abs(a - b) / b for a, b in zip(new, q))
        q = new
        if err < tol:
            break
    res = run(q)
    sp = [h["path_SP_Pa"] for h in res["hoods"]]
    split = []
    for h, q0, qi in zip(res["hoods"], q_design, q):
        split.append({
            "id": h["id"],
            "design_m3_h": round(c.cfm_to_m3s(q0) * 3600),
            "actual_m3_h": round(c.cfm_to_m3s(qi) * 3600),
            "percent_of_design": round(qi / q0 * 100, 1),
            "branch_velocity_m_s": h["branch"]["velocity_m_s"],
        })
    return {
        "result": res,
        "split": split,
        "total_m3_h": round(c.cfm_to_m3s(total) * 3600),
        "inlet_suction_Pa": round(sum(sp) / len(sp), 1),
        "spread_Pa": round(max(sp) - min(sp), 2),
    }
