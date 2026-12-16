import math
from pathlib import Path

import pytest

from dustcalc import core as c
from dustcalc.report import to_text, to_xlsx
from dustcalc.system import ConfigError, design_from_config, load_config

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_unit_conversions():
    assert c.m3s_to_cfm(1) == pytest.approx(2118.9)
    assert c.cfm_to_m3s(2118.9) == pytest.approx(1)
    assert c.velocity_pressure(20) == pytest.approx(240)


def test_round_duct_keeps_min_velocity():
    # 1000 CFM, v_min 15 m/s: ø8" ได้ 2865 fpm (<15 m/s) จึงต้องลดเป็น ø7"
    sel = c.select_round_duct(c.cfm_to_m3s(1000), 15, standard="inch")
    assert sel["d_m"] == pytest.approx(7 * 0.0254)
    assert sel["v_actual_m_s"] >= 15


def test_round_duct_mm_rounds_up_when_ok():
    sel = c.select_round_duct(0.5, 15, standard="mm")
    assert sel["d_m"] * 1000 in c.STANDARD_DUCT_MM
    assert sel["v_actual_m_s"] >= 15


def test_rect_equivalent_diameter_square():
    # สี่เหลี่ยมจัตุรัสด้าน a: De ≈ 1.093a
    assert c.rect_equivalent_diameter(1, 1) == pytest.approx(1.30 / 2 ** 0.25, rel=1e-6)


def test_duct_loss_darcy():
    fr, fit, vp = c.duct_loss(20, 0.2, 10, 0.5)
    assert vp == pytest.approx(240)
    assert fr == pytest.approx(0.025 * 50 * 240)
    assert fit == pytest.approx(120)


def test_cyclone_matches_skill_formula():
    cy = c.cyclone_design(0.5, 17.5, 700, "lapple")
    dc = math.sqrt(0.5 / 17.5 / 0.125)
    assert cy["dimensions_mm"]["Dc_body_diameter"] == pytest.approx(dc * 1000, abs=0.1)
    assert cy["pressure_drop_Pa"] == pytest.approx(8 * 1.2 * 17.5 ** 2 / 2, abs=0.1)
    # 2 ลูกขนาน: พื้นที่ต่อลูกครึ่งหนึ่ง
    cy2 = c.cyclone_design(0.5, 17.5, 700, "lapple", n_parallel=2)
    assert cy2["dimensions_mm"]["Dc_body_diameter"] == pytest.approx(dc / math.sqrt(2) * 1000, abs=0.1)


def test_bag_filter_area():
    bf = c.bag_filter_design(1.0, air_to_cloth_m_min=1.2, bag_diameter_mm=160, bag_length_m=2.5)
    assert bf["cloth_area_required_m2"] == pytest.approx(50.0)
    assert bf["elements_required"] == math.ceil(50 / (math.pi * 0.16 * 2.5))


def test_cartridge_count_20m2():
    # 15,000 CFM = 424.75 m3/min / 0.6 = 707.9 m2 / 20 = 35.4 -> 36 ลูก
    cf = c.cartridge_filter_design(c.cfm_to_m3s(15000), 0.6, 20)
    assert cf["cloth_area_required_m2"] == pytest.approx(707.9, abs=0.1)
    assert cf["elements_required"] == 36
    assert cf["compare"][0]["elements_required"] == 27     # ที่ 0.8 m/min
    assert c.cartridge_filter_design(c.cfm_to_m3s(22500))["elements_required"] == 54


def test_cartridge_exact_multiple_not_rounded_up():
    q = 20 * 0.6 * 10 / 60     # พอดี 10 ลูก
    assert c.cartridge_filter_design(q, 0.6, 20)["elements_required"] == 10


def test_blower_imperial_and_si_agree():
    b = c.blower_sizing(c.cfm_to_m3s(10000), 2000, fan_eff=0.65, safety_factor=0.0)
    assert b["required_BHP_hp"] == pytest.approx(b["required_BHP_kW"] * 1.341, rel=0.01)
    assert b["required_BHP_hp"] == pytest.approx(10000 * (2000 / 249) / (6356 * 0.65), rel=1e-3)


def _simple_cfg(**kw):
    cfg = {
        "material_class": "general_industrial_dust",
        "hoods": [{"id": "H1", "cfm": 800, "joins": "M1", "branch": {"length_m": 5, "fittings_k": 0.5}},
                  {"id": "H2", "cfm": 800, "joins": "M2", "branch": {"length_m": 5, "fittings_k": 0.5}}],
        "mains": [{"id": "M1", "length_m": 10}, {"id": "M2", "length_m": 10}],
        "collector": {"type": "cyclone+bag_filter"},  # ทดสอบ bag filter ด้วย
    }
    cfg.update(kw)
    return cfg


def test_main_flow_accumulates_and_governing_path():
    res = design_from_config(_simple_cfg())
    assert [m["q_CFM"] for m in res["mains"]] == [800, 1600]
    assert res["total_CFM"] == 1600
    assert res["governing_hood"] == "H1"      # ไกลสุด ผ่านท่อเมนสองช่วง
    bd = res["sp_breakdown"]
    parts = sum(v for k, v in bd.items() if k != "total_Pa")
    assert bd["total_Pa"] == pytest.approx(parts, abs=0.2)
    assert bd["collector_Pa"] == pytest.approx(
        res["collector"]["cyclone"]["pressure_drop_Pa"] + res["collector"]["bag_filter"]["pressure_drop_Pa"])


def test_existing_size_flags_low_velocity():
    cfg = _simple_cfg()
    cfg["hoods"][0]["branch"]["size"] = {"diameter_in": 10}
    res = design_from_config(cfg)
    assert res["hoods"][0]["branch"]["size_source"] == "existing"
    assert not res["hoods"][0]["branch"]["velocity_ok"]
    assert any("H1" in w for w in res["warnings"])


def test_qty_expands_hoods():
    cfg = _simple_cfg()
    cfg["hoods"][0]["qty"] = 3
    res = design_from_config(cfg)
    assert res["n_hoods"] == 4
    assert {"H1-01", "H1-02", "H1-03"} <= {h["id"] for h in res["hoods"]}


def test_bad_join_raises():
    cfg = _simple_cfg()
    cfg["hoods"][0]["joins"] = "X9"
    with pytest.raises(ConfigError):
        design_from_config(cfg)


@pytest.mark.parametrize("name,cfm,carts", [("site_blower1_design.yaml", 52189, 124),
                                             ("site_blower1_existing.yaml", 15000, None),
                                             ("site_blower2_design.yaml", 78283, 185),
                                             ("site_blower2_existing.yaml", 22500, None)])
def test_examples_run_and_export(name, cfm, carts, tmp_path):
    res = design_from_config(load_config(EXAMPLES / name))
    assert res["total_CFM"] == cfm
    if carts is None:
        assert res["collector"]["type"] == "none"       # ระบบเดิมตามแบบไม่มี filter
    else:
        assert res["collector"]["cartridge"]["elements_required"] == carts
    assert "Blower" in to_text(res)
    out = to_xlsx(res, tmp_path / "out.xlsx")
    assert Path(out).stat().st_size > 0


def test_example_design_meets_velocity():
    res = design_from_config(load_config(EXAMPLES / "site_blower1_design.yaml"))
    assert all(h["branch"]["velocity_ok"] for h in res["hoods"])
    assert all(m["velocity_ok"] for m in res["mains"])


def test_tree_two_mains_into_collector():
    cfg = {
        "hoods": [{"id": "A", "cfm": 1000, "joins": "XA"}, {"id": "B", "cfm": 600, "joins": "YA"},
                  {"id": "C", "cfm": 400, "joins": "YB"}],
        "mains": [{"id": "XA", "to": None, "length_m": 20},
                  {"id": "YA", "to": "YB", "length_m": 5},
                  {"id": "YB", "to": None, "length_m": 20}],
    }
    res = design_from_config(cfg)
    q = {m["id"]: m["q_CFM"] for m in res["mains"]}
    assert q == {"XA": 1000, "YA": 600, "YB": 1000}
    assert res["total_CFM"] == 2000
    b = next(h for h in res["hoods"] if h["id"] == "B")
    ya, yb = (next(m for m in res["mains"] if m["id"] == i) for i in ("YA", "YB"))
    assert b["path_SP_Pa"] == pytest.approx(b["hood_SP_Pa"] + b["branch"]["loss_Pa"]
                                            + ya["loss_Pa"] + yb["loss_Pa"], abs=0.3)


def test_tree_cycle_raises():
    cfg = {"hoods": [{"id": "A", "cfm": 500, "joins": "M1"}],
           "mains": [{"id": "M1", "to": "M2", "length_m": 1}, {"id": "M2", "to": "M1", "length_m": 1}]}
    with pytest.raises(ConfigError):
        design_from_config(cfg)


def test_outlet_parallel_splits_flow():
    cfg = _simple_cfg(outlet={"parallel": 2, "length_m": 3, "size": {"rect_in": [28, 28]}})
    res = design_from_config(cfg)
    assert res["outlet"]["q_CFM"] == 800


def test_hood_flow_from_face_size_and_m3h():
    # ช่องเจาะรู 1,200 x 250 mm x 1.8 m/s = 0.54 m3/s = 1,944 m3/h
    base = {"id": "T", "joins": "M1"}
    for extra in ({"face_size_mm": [1200, 250], "face_velocity_m_s": 1.8}, {"m3_h": 1944}):
        res = design_from_config({"hoods": [base | extra], "mains": [{"id": "M1", "length_m": 5}]})
        assert res["total_m3_h"] == 1944
        assert res["hoods"][0]["design_m3_h"] == 1944


def test_hood_without_flow_raises():
    with pytest.raises(ConfigError):
        design_from_config({"hoods": [{"id": "T", "joins": "M1"}], "mains": [{"id": "M1", "length_m": 5}]})


def _fixed_cfg():
    return {
        "hoods": [{"id": "Near", "cfm": 500, "joins": "M2", "extra_loss_pa": 100,
                   "branch": {"length_m": 2, "size": {"diameter_in": 6}}},
                  {"id": "Far", "cfm": 500, "joins": "M1", "extra_loss_pa": 100,
                   "branch": {"length_m": 2, "size": {"diameter_in": 6}}}],
        "mains": [{"id": "M1", "length_m": 20, "size": {"diameter_in": 8}},
                  {"id": "M2", "length_m": 5, "size": {"diameter_in": 10}}],
        "collector": {"type": "none"},
    }


def test_natural_split_equalises_paths_and_keeps_total():
    from dustcalc.balance import natural_split
    out = natural_split(_fixed_cfg(), total_cfm=1200)
    sp = [h["path_SP_Pa"] for h in out["result"]["hoods"]]
    assert max(sp) - min(sp) < 0.5
    assert out["result"]["total_CFM"] == 1200
    near, far = out["split"]
    assert near["actual_m3_h"] > far["actual_m3_h"]      # จุดใกล้ blower ได้ลมมากกว่า


def test_natural_split_needs_fixed_sizes():
    from dustcalc.balance import natural_split
    cfg = _fixed_cfg()
    del cfg["mains"][0]["size"]
    with pytest.raises(ConfigError):
        natural_split(cfg)


@pytest.mark.parametrize("name", ["site_blower1_existing.yaml", "site_blower2_existing.yaml"])
def test_existing_sites_natural_split(name, tmp_path):
    from dustcalc.balance import natural_split
    out = natural_split(load_config(EXAMPLES / name))
    assert out["spread_Pa"] < 1.0
    to_xlsx(out["result"], tmp_path / "s.xlsx", out)
