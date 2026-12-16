# Nat_thaidust — เครื่องคำนวณระบบดูดฝุ่นงานขัด

ใส่รายการจุดดูด (hood/โต๊ะขัด) และ CFM แต่ละจุด แล้วโปรแกรมคำนวณให้:

1. **ขนาดท่อ** สาขาและท่อเมน (เลือกขนาดมาตรฐานนิ้วหรือ mm ที่ยังได้ความเร็วขนส่งขั้นต่ำ)
2. **Collector**: cyclone (Lapple/Stairmand), cartridge (จำนวนลูกจากพื้นที่กรองต่อลูก), bag filter หรือ cyclone + filter
3. **Static pressure รวม** ตามเส้นทางที่ต้านมากที่สุด พร้อมเช็ก balance ของแต่ละจุด
4. **Blower**: CFM, SP ออกแบบ (Pa / in.wg / mmH2O), BHP และมอเตอร์ขั้นต่ำ
5. ส่งออกเป็น **Excel (.xlsx)** มีชีตสรุป จุดดูด ท่อเมน collector และกราฟ SP breakdown

สูตรตามสกิล `thaidust-system-design` (ACGIH Industrial Ventilation, Lapple/Stairmand, fan laws)

> ⚠️ ผลลัพธ์เป็นค่าประมาณทางวิศวกรรมเบื้องต้น ไม่ใช่สเปกสินค้าจริง ต้องให้วิศวกรตรวจทาน
> และเทียบกับ fan curve/รุ่นสินค้าจริงก่อนเสนอราคาหรือสั่งผลิต

## ติดตั้ง

```bash
pip install -r requirements.txt      # pyyaml, openpyxl
```

## ใช้งาน

```bash
python -m dustcalc examples/site_blower1_design.yaml
python -m dustcalc examples/site_blower1_design.yaml --xlsx ผลคำนวณ.xlsx
python -m dustcalc examples/site_blower1_existing.yaml --json result.json
```

ตัวอย่างไซต์ (ความยาวท่อวัดจากแบบ LAY-OUT DUCT EXHAUST ROUTE AT 3RD FLOOR PLAN):

- `site_blower1_existing.yaml` ห้อง Sanding ตรวจท่อเดิม (30 โต๊ะ x 500 CFM ตามแบบ)
- `site_blower2_existing.yaml` ห้อง Dry Sanding ตรวจท่อเดิม (45 โต๊ะ x 500 CFM ตามแบบ)
- `site_blower1_design.yaml` / `site_blower2_design.yaml` ออกแบบใหม่สำหรับโต๊ะใหม่ ดูด 2 จุดต่อโต๊ะ:
  hood หลัง 500 x 300 mm ที่ 2.7 m/s + ช่องบนโต๊ะ 800 x 400 mm ที่ 1.3 m/s ท่อ ø150 ทั้งคู่ รวมใต้โต๊ะ
  เป็น ø250 ลงพื้นไปท่อใต้พื้นตามแนวเดิม ≈2,956 m³/h ต่อโต๊ะ (รวม ≈88,670 / 133,000 m³/h)
  ท่อเมน 2 เส้น (X, Y) แยกกันเข้า Blower 2

จำนวน hood และ CFM อ่านจากแบบ (ยังไม่ยืนยัน) ส่วนความยาวท่อและข้องอเป็นค่าสมมติ ต้องแทนด้วยข้อมูลหน้างานจริง

## รูปแบบไฟล์ข้อมูล (YAML)

```yaml
project: "ชื่องาน"
material_class: general_industrial_dust  # vapor_gas_smoke | light_dry_dust | general_industrial_dust
                                         # | heavy_moist_dust | very_heavy_dust
particle_density: 1200     # kg/m3 (ใช้คำนวณ d50 ของ cyclone)
duct_standard: inch        # inch | mm
velocity_margin: 0.10      # ความเร็วออกแบบ = ขั้นต่ำ x (1 + margin)
balance_tolerance: 0.20    # จุดที่ SP ต่ำกว่าเส้นทางหลักเกินนี้ จะถูกเตือนให้ใส่ damper

hoods:                     # จุดดูด
  - id: T1
    cfm: 1000              # ลมต่อจุด: ใส่ cfm หรือ m3_h หรือ face_size_mm + face_velocity_m_s
    # m3_h: 1944
    # face_size_mm: [1200, 250]    # ขนาดช่องเจาะรูหน้าโต๊ะ
    # face_velocity_m_s: 1.8       # ความเร็วลมหน้า hood -> Q = A x V
    qty: 5                 # (ไม่บังคับ) จุดที่เหมือนกันหลายจุด
    joins: M1              # เข้าท่อเมนช่วงไหน
    hood_loss_coeff: 0.5   # Fh: 0.25 ปากบาน, 0.5-1.0 ปากตรง/สี่เหลี่ยม
    extra_loss_pa: 125     # (ไม่บังคับ) grille/plenum ของโต๊ะ downdraft
    branch: {length_m: 4, fittings_k: 0.85}
    # branch: {..., size: {diameter_in: 8}}   ใส่เมื่อต้องการใช้ขนาดท่อเดิม

mains:                     # ท่อรวม/ท่อเมน
  # แบบง่าย: ไม่ใส่ `to` เลย = ต่อกันเป็นเส้นเดียวตามลำดับ ช่วงสุดท้ายเข้า collector
  # แบบแตกกิ่ง: ใส่ `to` ทุกช่วง = id ของช่วงที่ไหลไปหา, null = เข้า collector
  - {id: R1L1, to: M1, length_m: 3.0, fittings_k: 0.1}                    # ท่อรวมรายแถว
  - {id: M1, to: M2, length_m: 12, fittings_k: 0.0}
  - {id: M2, to: null, length_m: 15, fittings_k: 0.7, size: {rect_in: [40, 16]}}  # ท่อสี่เหลี่ยมเดิม

collector:
  type: cartridge          # cyclone | cartridge | bag_filter | cyclone+cartridge | cyclone+bag_filter | none
  cartridge: {area_per_cartridge_m2: 20, air_to_cloth_m_min: 0.6, pressure_drop_pa: 1000,
              compare_air_to_cloth: [0.8]}            # เทียบจำนวนลูกที่ค่าอื่น
  cyclone: {type: lapple, inlet_velocity: 17.5, n_parallel: 1}
  bag_filter: {air_to_cloth_m_min: 1.0, pressure_drop_pa: 1000,
               bag_diameter_mm: 160, bag_length_m: 2.5}

outlet: {length_m: 8, fittings_k: 0.6, extra_loss_pa: 50,  # ท่อหลัง collector/ปล่อง/return
         parallel: 2,                  # (ไม่บังคับ) แยกกี่เส้น แต่ละเส้นรับลม Q/n
         design_velocity_m_s: 12}      # (ไม่บังคับ) ความเร็วออกแบบเมื่อไม่ใส่ size (ลมสะอาด)

blower: {fan_eff: 0.65, motor_eff: 0.90, safety_factor: 0.15, existing_CFM: 15000}
```

### ลมแบ่งตามธรรมชาติ (ระบบเดิม ไม่มี damper)

```bash
python -m dustcalc examples/site_blower1_existing.yaml --split          # ที่ลมรวมตามออกแบบ
python -m dustcalc examples/site_blower2_existing.yaml --split 22500    # ที่ลมรวม 22,500 CFM
```

หาลมจริงของแต่ละจุดที่ทำให้ทุกเส้นทางมีแรงดันตกเท่ากัน (จุดใกล้ blower/ท่อโล่งได้ลมมากกว่า)
คิดความดันตกทุกส่วนแปรตาม Q² ใช้ได้เมื่อกำหนดขนาดท่อครบทุกช่วง ผลใน Excel อยู่ชีต "ลมจริงต่อจุด"

ขนาดท่อที่ใส่เองได้: `diameter_in`, `diameter_mm`, `rect_in: [w, h]`, `rect_mm: [w, h]`
(ท่อสี่เหลี่ยมใช้เส้นผ่านศูนย์กลางเทียบเท่า De = 1.30(ab)^0.625/(a+b)^0.25 สำหรับ friction)

## วิธีคำนวณโดยย่อ

| ส่วน | สูตร |
|---|---|
| ความเร็วขนส่งขั้นต่ำ | ตาราง ACGIH ตามชนิดฝุ่น (ฝุ่นขัด/พลาสติก = class 3, 15 m/s ≈ 2,950 fpm) |
| ขนาดท่อ | D = √(4Q/πV) ปัดเป็นขนาดมาตรฐาน ถ้าปัดขึ้นแล้วความเร็วต่ำกว่าขั้นต่ำ ใช้ขนาดเล็กลงหนึ่งขั้น |
| Hood | SP = (1 + Fh)·VP + grille/plenum |
| ท่อ | Darcy-Weisbach λ(L/D)·VP + ΣK·VP, λ = 0.025 |
| Cyclone | Dc = √(Q/Vi/k), ΔP = K·VP_inlet (Lapple K=8, Stairmand K=6.4), d50 ตาม Lapple |
| Cartridge | จำนวนลูก = ⌈ Q[m³/min] / air-to-cloth / พื้นที่ต่อลูก ⌉ ค่าเริ่มต้น 0.6 m/min (≈2.0 fpm), 20 m²/ลูก, ΔP 1,000 Pa |
| Bag filter | พื้นที่ผ้า = Q / (air-to-cloth) |
| SP รวม | เส้นทางจุดดูดที่ต้านมากสุด (hood → ท่อย่อย → ท่อรวม → ท่อเมน) + collector + ท่อขาออก |
| Blower | BHP = CFM × SP(in.wg) / (6356 × η_fan), มอเตอร์ = BHP / η_motor, เผื่อ SP 15% |
| Balance | ถ้า SP เส้นทางใดต่ำกว่าเส้นหลัก > 20% ต้องใส่ damper; ลมจริงถ้าไม่ปรับ ≈ Q·√(SPหลัก/SP) |

### ค่า air-to-cloth ของ cartridge

ฝุ่นขัดพลาสติกละเอียด ใช้ค่าเริ่มต้น 0.6 m/min (≈2.0 fpm) อยู่ระหว่างสองแหล่งนี้:

- [Processing Magazine: Filter selection criteria for dry dust collection systems](https://www.processingmagazine.com/material-handling-dry-wet/dust-control/article/55308442/filter-selection-criteria-for-dry-dust-collection-systems) ระบุว่า cartridge collector ควรใช้ ≤ 1.5 fpm และฝุ่นที่กรองยากมาก ≤ 1.0 fpm
- [Camfil APC: Air to Cloth Ratio](https://camfilapc.com/?p=49879) ระบุว่างานเชื่อมมือ (ฟูมละเอียด) ใช้ 2.5–3.5 fpm

ควรยืนยันค่ากับผู้ผลิต cartridge ที่จะใช้จริง โปรแกรมแสดงจำนวนลูกที่ 0.8 m/min เทียบไว้ด้วย

ผลแสดงเป็น m³/h และ m/s เป็นหลัก พร้อม CFM/fpm กำกับ

ข้อจำกัดรุ่นนี้: ไม่รวมความสูงจากระดับน้ำทะเล/อุณหภูมิ, ค่า K ของข้อต่อต้องใส่เอง

## ทดสอบ

```bash
pip install pytest
python -m pytest
```
