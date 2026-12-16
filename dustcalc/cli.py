"""ใช้งาน: python -m dustcalc examples/site_blower1_design.yaml [--xlsx out.xlsx] [--json out.json]"""
import argparse
import json
import sys

from .balance import natural_split
from .report import split_text, to_text, to_xlsx
from .system import ConfigError, design_from_config, load_config


def main(argv=None):
    p = argparse.ArgumentParser(prog="dustcalc", description="เครื่องคำนวณระบบดูดฝุ่นงานขัด")
    p.add_argument("config", help="ไฟล์ข้อมูลระบบ (.yaml / .json)")
    p.add_argument("--xlsx", help="ส่งออกผลเป็นไฟล์ Excel")
    p.add_argument("--json", help="ส่งออกผลเป็นไฟล์ JSON")
    p.add_argument("--quiet", action="store_true", help="ไม่พิมพ์ตารางบนจอ")
    p.add_argument("--split", nargs="?", const=0, type=float, metavar="CFM",
                   help="คำนวณลมแบ่งตามธรรมชาติ (ไม่มี damper) ที่ลมรวม CFM (ไม่ใส่ = ลมออกแบบ)"
                        " ใช้กับระบบที่กำหนดขนาดท่อครบ")
    a = p.parse_args(argv)
    split = None
    try:
        cfg = load_config(a.config)
        if a.split is not None:
            split = natural_split(cfg, a.split or None)
            res = split["result"]
        else:
            res = design_from_config(cfg)
    except ConfigError as e:
        print(f"ข้อมูลไม่ถูกต้อง: {e}", file=sys.stderr)
        return 2
    if not a.quiet:
        if split:
            print(split_text(split))
        print(to_text(res))
    if a.xlsx:
        to_xlsx(res, a.xlsx, split)
        print(f"\nบันทึก Excel: {a.xlsx}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"split": split, **res} if split else res, f, ensure_ascii=False, indent=2)
        print(f"บันทึก JSON: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
