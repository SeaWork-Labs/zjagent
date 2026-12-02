# -*- coding: utf-8 -*-
"""
A5「基价≠综合单价」单位归一回归测试（P0 修复锁定）。

【为什么必须有这个测试】
A5 原实现只做 `abs(price - unit_price) < 0.01` 数值直比。
定额普遍按 10m / 100m / 10m² 计量、清单按 m / m²，此时
"把库内基价 529.15 元/10m 直接 ÷10 = 52.92 元/m 当综合单价"
因为 52.92 与 529.15 相差十几倍，断言判定"不相等"而**静默放行**——
单位不一致恰恰是最容易犯该错的场景，原实现在该场景下 100% 失效。

修复：先归一到定额单位再比较（52.92 × 10 = 529.2 ≈ 529.15 → 报警）。
本测试锁定该修复，防止后续重构把"单位归一"这一步又弄丢。

用法: python tests/test_a5_unit_norm.py
"""
import json
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(BASE, "scripts", "assert_pricing.py")

# 真实数据：江苏2014安装定额 C10 子目 10-167
# 室内给排水镀锌钢管(螺纹连接) DN100｜单位 10m｜基价 529.15（人工254.56/材料119.35/机械20.32）
QUOTA_CODE = "10-167"
UNIT_PRICE_10M = 529.15          # 定额基价（元/10m）
BASE_PRICE_PER_M = 52.92         # 错误做法：基价 ÷10 当综合单价（元/m）
RIGHT_PRICE_PER_M = 55.37        # 正确：按锁定口径 (人工+机械)×44%/14% 算出 553.66 元/10m ÷10


def _run(price, price_unit, qty=250.0, qty_unit="m"):
    item = {
        "name": "镀锌钢管 DN100 螺纹连接（室内给水）",
        "boq_code": "031001001001",
        "volume": 10,
        "volume_evidence": "清单编码前9位 031001001 属 GB50856 附录K 给排水",
        "quota_codes": [QUOTA_CODE],
        "quota_names": {QUOTA_CODE: [
            "室内给排水、采暖管道1.2.1镀锌钢管(螺纹连接) 公称直径(mm以内) 100"]},
        "qty": qty, "qty_unit": qty_unit,
        "price": price, "price_unit": price_unit,
        "conversion": ("定额单位 10m → 清单单位 m" if price_unit == "m" else None),
        "citations": [{"doc": "GBT50500-2024", "no": "3.1.6"}],
    }
    d = tempfile.mkdtemp()
    p = os.path.join(d, "case.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps({"items": [item]}, ensure_ascii=False))
    r = subprocess.run([sys.executable, SCRIPT, "check", "--input", p],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main():
    fails = 0

    # 用例1：单位不一致 + 基价÷倍数当综合单价 —— 必须拦（本次修复的核心场景）
    rc, out = _run(BASE_PRICE_PER_M, "m")
    if rc != 0 and "A5" in out:
        print("[PASS] 单位不一致(10m vs m)：基价÷10 当综合单价 -> 已拦截")
    else:
        print("[FAIL] 单位不一致(10m vs m)：基价÷10 当综合单价 -> 未拦截（A5 失效！）")
        print("       " + "\n       ".join(out.splitlines()[-6:]))
        fails += 1

    # 用例2：单位一致 + 数值与基价完全相同 —— 原路径仍须拦
    rc, out = _run(UNIT_PRICE_10M, "10m", qty=25.0, qty_unit="10m")
    if rc != 0 and "A5" in out:
        print("[PASS] 单位一致(10m)：数值等于基价 -> 已拦截")
    else:
        print("[FAIL] 单位一致(10m)：数值等于基价 -> 未拦截")
        print("       " + "\n       ".join(out.splitlines()[-6:]))
        fails += 1

    # 用例3：正确组价（按锁定口径另算）—— 必须放行，不能误伤
    rc, out = _run(RIGHT_PRICE_PER_M, "m")
    if rc == 0:
        print("[PASS] 正确组价(55.37 元/m) -> 放行，无误伤")
    else:
        print("[FAIL] 正确组价(55.37 元/m) -> 被误拦（A5 误报！）")
        print("       " + "\n       ".join(out.splitlines()[-6:]))
        fails += 1

    print()
    if fails:
        print("A5 单位归一回归 FAIL=%d" % fails)
        return 1
    print("A5 单位归一回归 ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
