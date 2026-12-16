"""dustcalc — เครื่องคำนวณระบบดูดฝุ่นงานขัด (Thai Dust Industrial)

คำนวณขนาดท่อ, cyclone หรือ bag filter, static pressure รวม และ blower/BHP
จากรายการจุดดูดและ CFM แต่ละจุด ตามวิธีในสกิล thaidust-system-design
(ACGIH Industrial Ventilation, Lapple/Stairmand cyclone, fan laws)

ผลลัพธ์เป็นค่าประมาณทางวิศวกรรมเบื้องต้น ไม่ใช่สเปกสินค้าจริง
ต้องให้วิศวกรตรวจทานก่อนเสนอราคาหรือสั่งผลิต
"""
from .core import *  # noqa: F401,F403
from .system import design_from_config, load_config  # noqa: F401

__version__ = "0.1.0"
