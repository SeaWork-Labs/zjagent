# -*- coding: utf-8 -*-
"""
断言有效性「三态对照」验收器（v1.15.1 新增）。

【为什么必须有这个测试】
v1.15.0 端到端闭环验收发现：A1~A5 的「✅ 通过」有三种来源 ——
  ① 真检查通过
  ② **缺输入静默跳过**（如旧版 A5：缺 price 则不打印任何东西，末尾照报「阻断 0 条」）
  ③ **自述字段自证**（如旧版 A1：只查 volume 填没填，声明 C1「随便填」也一律 ✅）
而三者在输出上**完全不可区分**。这不是"某条规则写错了"，是"规则只生效了一半"。

【三态定义】每条断言都必须能被三种输入分别触发到**可区分**的结果：
  违规态  输入构造为违规 → 必须拦（rc=1）或警告（rc=2），且输出含该断言的判据串
  合规态  输入构造为合规 → 必须放行（rc=0），且输出**不含**该断言的任何报错/留痕串
  缺输入态 该项必填数据缺失 → 必须留痕（阻断或警告皆可），**不得静默通过**

【本测试自带的两道元断言（防测试自己变成死规则）】
  元1「防恒真」：违规态/缺输入态的判据串，**不得出现在合规态输出里** ——
      否则该判据串是输出模板里必然出现的字样，t() 恒真，等于没测。
  元2「防静默」：缺输入态的返回码必须非 0 —— 静默通过（rc=0 且无留痕）即 FAIL。

【覆盖率守卫】五条断言每条都必须有三态用例，缺一即 FAIL（防"新加断言没写三态"）。

用法: python tests/test_assert_effectiveness.py
"""
import json
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# AEC_SCRIPT 仅供"反向验证"用：指向一份被故意回退了修复的副本，
# 目的是证明本验收器真的会 FAIL（否则它自己也是死规则）。
# 副本必须放在 scripts/ 下（脚本靠 __file__ 定位定额库），跑完即删。
SCRIPT = os.environ.get("AEC_SCRIPT") or os.path.join(BASE, "scripts", "assert_pricing.py")
TMP = tempfile.mkdtemp(prefix="aec_")

n_pass = 0
n_fail = 0


def t(desc, cond, extra=""):
    global n_pass, n_fail
    if cond:
        n_pass += 1
        print("[PASS] %s" % desc)
    else:
        n_fail += 1
        print("[FAIL] %s%s" % (desc, ("  | " + str(extra)) if extra else ""))


def run(items, tag):
    p = os.path.join(TMP, tag + ".json")
    obj = items if isinstance(items, list) else {"items": items}
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False))
    r = subprocess.run([sys.executable, SCRIPT, "check", "--input", p],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=BASE)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# ---------- 基础清单项（回源实查：10-164 室内给排水镀锌钢管螺纹 DN50，
#            unit_price 393.03，volume_id JS14-C10；正确综合单价 40.48476 元/m）----------
def base(**kw):
    d = {
        "name": "热镀锌涂塑钢管 DN50 螺纹连接",
        "volume": 10,
        "volume_evidence": "清单所属表=「2 给排水工程」→第10册；连接形式=螺纹连接",
        "quota_codes": ["10-164"],
        "qty": 100.0, "qty_unit": "m",
        "price": 40.48476, "price_unit": "m",
    }
    d.update(kw)
    for k in [k for k, v in d.items() if v is _MISSING]:
        d.pop(k)
    return d


class _M:
    """哨兵：显式表示「该字段缺失」，用于构造缺输入态。"""
    def __repr__(self):
        return "<MISSING>"


_MISSING = _M()


# ---------- 三态用例：(断言, 态) -> (构造, 期望 rc 集合, 判据串) ----------
CASES = {
    "A1": {
        "name": "跨册分流（含 v1.15.1 子目真身册交叉核验）",
        "violate": (base(volume=1, volume_evidence="随便填"), {1}, "A1 跨册核验"),
        "ok":      (base(), {0}, None),
        "missing": (base(volume=_MISSING), {1}, "A1 跨册分流: 未定册号"),
    },
    "A2": {
        "name": "成对子目完整性",
        # 10-382「制作」单位价 537.24；price 用 600 以免同时触发 A5
        "violate": (base(quota_codes=["10-382"], price=600.0, price_unit="m"),
                    {1}, "A2 成对子目"),
        "ok":      (base(quota_codes=["10-382", "10-383"], price=600.0, price_unit="m"),
                    {0}, None),
        "missing": (base(quota_codes=_MISSING), {1}, "A2 缺数据"),
    },
    "A3": {
        "name": "系数按册分档",
        "violate": (base(coefficients=[{"name": "超高费", "value": 1.10}]), {1}, "A3 系数分档"),
        "ok":      (base(coefficients=[{"name": "超高费", "volume": 10, "range": "3.6~12m",
                                        "value": 1.10, "source": "第10册册说明"}]), {0}, None),
        "missing": (base(coefficients=_MISSING), {0}, "A3 未使用系数"),
    },
    "A4": {
        "name": "计量单位换算",
        "violate": (base(price=600.0, price_unit="10m", qty_unit="m"), {1}, "A4 单位换算"),
        "ok":      (base(), {0}, None),
        "missing": (base(qty_unit=_MISSING), {2}, "A4 缺 price_unit 或 qty_unit"),
    },
    "A5": {
        "name": "基价≠综合单价",
        "violate": (base(price=393.03, price_unit="10m"), {1}, "A5 基价≠综合单价"),
        "ok":      (base(), {0}, None),
        "missing": (base(price=_MISSING), {2}, "A5 未校验"),
    },
}

ASSERT_IDS = ("A1", "A2", "A3", "A4", "A5")


def main():
    print("=" * 88)
    print("断言有效性三态对照验收（违规必拦 / 合规必放行 / 缺输入必留痕）")
    print("=" * 88)

    outs = {}
    rcs = {}

    for aid in ASSERT_IDS:
        c = CASES.get(aid)
        if not c:
            t("%s 有三态用例" % aid, False, "CASES 里缺该断言")
            continue
        print("\n--- %s · %s ---" % (aid, c["name"]))
        for phase in ("violate", "ok", "missing"):
            items, want_rc, needle = c[phase]
            rc, out = run([items], "%s_%s" % (aid, phase))
            outs[(aid, phase)] = out
            rcs[(aid, phase)] = rc

            if phase == "violate":
                t("%s 违规态 → 拦（rc ∈ %s，实际 %d）" % (aid, sorted(want_rc), rc),
                  rc in want_rc, out.splitlines()[-1][:90])
                t("%s 违规态输出含判据串『%s』" % (aid, needle), needle in out,
                  "输出里找不到该判据串")
            elif phase == "ok":
                t("%s 合规态 → 放行（rc=0，实际 %d）" % (aid, rc), rc == 0,
                  out.splitlines()[-1][:90])
            else:
                t("%s 缺输入态 → 必须留痕且不得静默（rc=%d，期望 %s）"
                  % (aid, rc, sorted(want_rc)), rc in want_rc,
                  out.splitlines()[-1][:90])
                t("%s 缺输入态输出含留痕串『%s』" % (aid, needle), needle in out,
                  "缺输入被静默吞掉")

    print()
    print("=" * 88)
    print("元断言 1 · 防恒真：违规/缺输入的判据串，不得出现在合规态输出里")
    print("=" * 88)
    for aid in ASSERT_IDS:
        c = CASES.get(aid)
        if not c:
            continue
        ok_out = outs.get((aid, "ok"), "")
        for phase in ("violate", "missing"):
            needle = c[phase][2]
            if not needle:
                continue
            t("%s.%s 判据串『%s』不在合规态输出中（否则该断言恒真）"
              % (aid, phase, needle), needle not in ok_out,
              "该串在合规态也出现 ⇒ 判据串选错，t() 恒真，等于没测")

    print()
    print("=" * 88)
    print("元断言 2 · 防静默：缺输入态必须留下本断言的痕迹（阻断 / 警告 / 明确说明未使用）")
    print("=" * 88)
    for aid in ASSERT_IDS:
        if (aid, "missing") not in rcs:
            continue
        rc = rcs[(aid, "missing")]
        needle = CASES[aid]["missing"][2]
        out = outs[(aid, "missing")]
        # 「不静默」的正确口径：rc 非 0（阻断/警告），**或** 输出里明确写了这条没参与
        # （A3「未使用系数」属正常情形，rc=0 但必须打印；A5「未校验」属警告，rc=2）。
        # 判据不能写死成 rc!=0 —— 那会把 A3 这种合规的"未使用"误判为缺陷。
        t("%s 缺输入态不静默（rc=%d，留痕串『%s』）" % (aid, rc, needle),
          rc != 0 or needle in out,
          "缺输入被静默吞掉：rc=0 且输出里没有任何本断言的痕迹")

    print()
    print("=" * 88)
    print("元断言 3 · 三态可区分：违规态与合规态的返回码必须不同")
    print("=" * 88)
    for aid in ASSERT_IDS:
        if (aid, "violate") not in rcs:
            continue
        rv, ro = rcs[(aid, "violate")], rcs[(aid, "ok")]
        t("%s 违规态 rc(%d) ≠ 合规态 rc(%d)" % (aid, rv, ro), rv != ro,
          "两态返回码相同 ⇒ 调用方无法从退出码区分，只能靠人读输出")

    print()
    print("=" * 88)
    print("覆盖率守卫 · 五条断言必须都有三态用例")
    print("=" * 88)
    miss = [a for a in ASSERT_IDS if a not in CASES]
    t("五条红线断言全部登记三态用例（缺 %s）" % (miss or "无"), not miss)
    incomplete = [a for a in ASSERT_IDS
                  if a in CASES and any(p not in CASES[a] for p in ("violate", "ok", "missing"))]
    t("每条断言三态齐全（违规/合规/缺输入）（缺态 %s）" % (incomplete or "无"), not incomplete)
    no_needle = [a for a in ASSERT_IDS
                 if a in CASES and not CASES[a]["violate"][2]]
    t("每条断言的违规态都有明确判据串（缺 %s）" % (no_needle or "无"), not no_needle)

    print()
    print("=" * 88)
    print("退出码分层哨兵（v1.15.1：0/1/2 业务 · 3 用法 · 4 自崩）")
    print("=" * 88)

    r = subprocess.run([sys.executable, SCRIPT, "check"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=BASE)
    t("用法错误（漏 --input）→ rc=3（不与『仅警告=2』撞车）", r.returncode == 3,
      "rc=%d" % r.returncode)

    r = subprocess.run([sys.executable, SCRIPT], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=BASE)
    t("用法错误（无子命令）→ rc=3", r.returncode == 3, "rc=%d" % r.returncode)

    p = os.path.join(TMP, "crash.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"items": "abc"}')
    r = subprocess.run([sys.executable, SCRIPT, "check", "--input", p],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=BASE)
    t("断言自崩（items 为字符串）→ rc=4（不与『有阻断=1』撞车）",
      r.returncode == 4 and "断言执行异常" in (r.stdout or "") + (r.stderr or ""),
      "rc=%d" % r.returncode)

    p = os.path.join(TMP, "raw.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps([base()], ensure_ascii=False))
    r = subprocess.run([sys.executable, SCRIPT, "check", "--input", p],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=BASE)
    out = (r.stdout or "") + (r.stderr or "")
    t("裸数组输入 → 正常判定（rc=0），不 AttributeError",
      r.returncode == 0 and "AttributeError" not in out, "rc=%d" % r.returncode)
    t("裸数组输入也能跑完五条断言（A1~A5 全部留痕）",
      all(k + " " in out for k in ASSERT_IDS),
      "缺 %s" % [k for k in ASSERT_IDS if k + " " not in out])

    print()
    print("-" * 88)
    print("总计 PASS=%d FAIL=%d" % (n_pass, n_fail))
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
