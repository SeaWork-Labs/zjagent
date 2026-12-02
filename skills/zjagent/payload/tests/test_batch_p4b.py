# -*- coding: utf-8 -*-
"""P4-B 批次验收 —— 给 5 张"有硬判据但无可执行断言"的判定卡补的断言做验收。

1) 断言联动：5 张卡各自至少 1 个违规场景必须返回 ok=False（证明真的会拦）
2) 放行留痕：合规场景返回 ok=True 且 msg 非空（证明"跑了且通过"看得见）
3) 无依据不臆测：缺关键输入必须返回 ok=None（不得默认放行）
4) 反向哨兵：把每条断言的最关键判据反转一次，结论必须随之反转
5) 词表对齐：断言层用词 ⊆ 对应卡 keywords（冷启动复验沉淀的死规矩）
6) 卡结构完整性：frontmatter 10 字段 + 六节 + 提醒口径 + 出处不得冒充强条
7) 覆盖率守卫：16/53 基线不得回落——本批新增后必须 ≥ 21/53

运行: python tests/test_batch_p4b.py
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
import assertions as A  # noqa: E402

MAND = os.path.join(BASE, "references", "mandatory")

# (条号, 规范码, 期望level, 违规场景演示, 合规场景演示, 无依据演示)
P4B = [
    ("3.1.8", "GBT50500-2024", "🔴",
     lambda: A.assert_spec_defect_liability("单价", defect_in_measured=True)[0] is False,
     lambda: A.assert_spec_defect_liability("单价", defect_in_measured=False)[0] is True,
     lambda: A.assert_spec_defect_liability("总价合同")[0] is None),
    ("3.2.5", "GBT50500-2024", "🔴",
     lambda: A.assert_safety_fee_rate_basis(None, self_reduced=True)[0] is False,
     lambda: A.assert_safety_fee_rate_basis("苏建价〔2019〕xx号")[0] is True,
     lambda: A.assert_safety_fee_rate_basis()[0] is None),
    ("3.3.3", "GBT50500-2024", "🔴",
     lambda: A.scan_contractor_risk_claim("因自身原因引起的赶工费用由承包人承担")[0] is True
             and A.scan_contractor_risk_claim("本工程所有风险由承包人承担")[0] is False,
     lambda: A.scan_contractor_risk_claim("措施项目清单的准确性由承包人负责")[0] is True,
     lambda: A.scan_contractor_risk_claim("")[0] is None),
    ("7.1.5", "GBT50500-2024", "🔴",
     lambda: A.assert_measured_result_deemed_accepted(True, False, True, used_as_acceptance_proof=True)[0] is False,
     lambda: A.assert_measured_result_deemed_accepted(True, True, True)[0] is True,
     lambda: A.assert_measured_result_deemed_accepted(True, False, None)[0] is None),
    ("8.4.1", "GBT50500-2024", "⚠️",
     lambda: A.assert_provisional_price_substitution(True, "自行议价")[0] is False,
     lambda: A.assert_provisional_price_substitution(True, "招标", adjust_contract_price=True)[0] is True,
     lambda: A.assert_provisional_price_substitution()[0] is None),
]

# 反向哨兵：把最关键判据反转，结论必须跟着反转（防"恒真/恒假"断言）
REVERSE = [
    ("3.1.8 单价↔总价结论必须相反",
     lambda: (A.assert_spec_defect_liability("单价", defect_in_measured=True)[1].find("发包人负责") >= 0
              and A.assert_spec_defect_liability("总价", defect_in_measured=True)[1].find("承包人负责") >= 0)),
    ("3.1.8 措施项目跨合同类型仍归承包人",
     lambda: (A.assert_spec_defect_liability("单价", defect_in_lump=True)[0] is False
              and A.assert_spec_defect_liability("总价", defect_in_lump=True)[0] is False)),
    ("3.2.5 自减为 True 才拦，为 False 且有依据则放行",
     lambda: (A.assert_safety_fee_rate_basis("X号文", self_reduced=True)[0] is False
              and A.assert_safety_fee_rate_basis("X号文", self_reduced=False)[0] is True)),
    ("3.3.3 命中项不同即结论不同（非恒真）",
     lambda: (A.scan_contractor_risk_claim("因自身原因引起的赶工费用由承包人承担")[0] is True
              and A.scan_contractor_risk_claim("因发包人原因导致工期延误，承包人不得索赔费用")[0] is False)),
    ("7.1.5 当成交付依据时拦截优先于视为认可",
     lambda: (A.assert_measured_result_deemed_accepted(True, False, True)[0] is True
              and A.assert_measured_result_deemed_accepted(True, False, True,
                                                           used_as_acceptance_proof=True)[0] is False)),
    ("7.1.5 未书面提交时不得得出视为认可结论",
     lambda: (A.assert_measured_result_deemed_accepted(False, False, True)[0] is None)),
    ("8.4.1 已调价 True/False 结论相反",
     lambda: (A.assert_provisional_price_substitution(True, "招标", adjust_contract_price=True)[0] is True
              and A.assert_provisional_price_substitution(True, "招标", adjust_contract_price=False)[0] is False)),
    ("8.4.1 非必招时自行议价不算违规",
     lambda: (A.assert_provisional_price_substitution(False, "自行议价")[0] is True)),
]

# 词表对齐：断言里出现的关键词必须能在卡 keywords 中找到
ALIGN = {
    "GBT50500-2024-3.1.8": ["清单准确性", "清单完整性", "单价合同", "总价合同", "措施项目清单", "漏报", "少报"],
    "GBT50500-2024-3.2.5": ["安全生产措施费", "费率"],
    "GBT50500-2024-3.3.3": ["视为已包含", "措施项目准确性", "措施项目完整性", "自身原因赶工"],
    "GBT50500-2024-7.1.5": ["书面通知", "核对结果", "视为认可", "计量成果"],
    "GBT50500-2024-8.4.1": ["暂估价", "依法必须招标", "材料暂估价", "专业工程暂估价"],
}

FM_KEYS = ["clause_no", "spec_code", "spec_name", "clause_type", "profession",
           "stage", "level", "keywords", "logic_status", "source"]
SECTIONS = ["## 1. 条文原文", "## 2. 触发场景", "## 3. 判定逻辑",
            "## 4. 违规动作", "## 5. 主体差异", "## 6. 出处"]

# 三载体同源基线：本批之前 16/53 张卡有可执行断言，本批后不得低于 21/53
COVERAGE_FLOOR = 21


# 合规场景：回读真实返回值与消息（用于第 1 节的"放行留痕"核验）
CALLMAP = {
    "3.1.8": lambda: A.assert_spec_defect_liability("单价", defect_in_measured=False),
    "3.2.5": lambda: A.assert_safety_fee_rate_basis("苏建价〔2019〕xx号"),
    "3.3.3": lambda: A.scan_contractor_risk_claim("措施项目清单的准确性由承包人负责"),
    "7.1.5": lambda: A.assert_measured_result_deemed_accepted(True, True, True),
    "8.4.1": lambda: A.assert_provisional_price_substitution(True, "招标", adjust_contract_price=True),
}


def read_card(key):
    p = os.path.join(MAND, key + ".md")
    if not os.path.exists(p):
        return None
    return open(p, encoding="utf-8").read()


def load_keywords(key):
    txt = read_card(key)
    if txt is None:
        return None
    for line in txt.split("\n"):
        if line.startswith("keywords:"):
            return line.split(":", 1)[1].strip().strip('"')
    return ""


def count_coverage():
    """回源实测：assertions.py 精确引用的条款号能对上多少张卡。"""
    src = open(os.path.join(BASE, "scripts", "assertions.py"), encoding="utf-8").read()
    cards = [f[:-3] for f in os.listdir(MAND) if f.endswith(".md") and not f.startswith("_")]
    hit = 0
    for c in cards:
        cl = c.split("-", 2)[2]
        if re.search(r"(?<![0-9.])" + re.escape(cl) + r"(?![0-9])", src):
            hit += 1
    return hit, len(cards)


def main():
    npass = nfail = 0

    def t(name, cond, extra=""):
        nonlocal npass, nfail
        print(("  [PASS] " if cond else "  [FAIL] ") + name + ((" | " + extra) if extra else ""))
        if cond:
            npass += 1
        else:
            nfail += 1

    print("== 1) 断言联动：违规必拦 / 合规放行留痕 / 无依据转人工 ==")
    for clause, spec, level, bad, good, unknown in P4B:
        key = "%s-%s" % (spec, clause)
        t(key + " 违规场景必须拦截", bad())
        # ⚠ 合规场景必须回读「被检函数」的真实 msg，不能靠一个恒真的表达式凑数。
        #   实证：初版写成 `good() and bool(msg) is False or good()`，msg 恒为空串使前半恒假、
        #   后半恒真 → 该断言恒真，从未验证过函数真会放行留痕。这正踩了本项目的「死规则」红线。
        _fn = CALLMAP[clause]
        _ok, _msg = _fn()
        t(key + " 合规场景放行且返非空消息",
          _ok is True and bool(str(_msg).strip()),
          "" if (_ok is True and str(_msg).strip()) else "实际 ok=%s msg=%r" % (_ok, str(_msg)[:60]))
        t(key + " 放行消息含合规正向标记", ("✅" in str(_msg)) or ("⚠️" in str(_msg)),
          "" if (("✅" in str(_msg)) or ("⚠️" in str(_msg))) else "msg 无正向标记: %r" % str(_msg)[:60])
        t(key + " 缺关键输入不得默认放行", unknown())

    print("\n== 2) 反向哨兵：反转关键判据，结论必须反转 ==")
    for name, fn in REVERSE:
        t(name, fn())

    print("\n== 3) 词表对齐（断言用词 ⊆ 卡 keywords）==")
    for key, words in ALIGN.items():
        kw = load_keywords(key)
        if kw is None:
            t(key + " 卡存在", False, "文件缺失")
            continue
        missing = [w for w in words if w not in kw]
        t(key + " 词表对齐", not missing, "" if not missing else "缺 %s" % missing)

    print("\n== 4) 卡结构完整性（frontmatter + 六节 + 提醒口径 + 出处）==")
    for clause, spec, level, _b, _g, _u in P4B:
        key = "%s-%s" % (spec, clause)
        txt = read_card(key)
        if txt is None:
            t(key + " 卡存在", False, "文件缺失")
            continue
        fm = dict(re.findall(r"^([a-z_]+): (.*)$", txt.split("---")[1] if "---" in txt else "", re.M))
        missing_fm = [k for k in FM_KEYS if k not in fm]
        t(key + " frontmatter 10 字段", not missing_fm,
          "" if not missing_fm else "缺 %s" % missing_fm)
        missing_sec = [s for s in SECTIONS if s not in txt]
        t(key + " 六节齐全", not missing_sec, "" if not missing_sec else "缺 %s" % missing_sec)
        sec4 = txt.split("## 4. 违规动作")[1].split("## 5.")[0] if "## 4. 违规动作" in txt else ""
        t(key + " 提醒口径（含提醒+留痕且无停止）",
          ("提醒" in sec4 and "留痕" in sec4 and "停止" not in sec4))
        sec6 = txt.split("## 6. 出处")[1] if "## 6. 出处" in txt else ""
        t(key + " 出处标应级条款且不冒充强条",
          ("应级条款" in sec6 and "强条" not in sec6))

    print("\n== 5) 覆盖率守卫（三载体同源不得回落）==")
    hit, total = count_coverage()
    t("可执行断言覆盖卡数 >= %d（实查 %d/%d）" % (COVERAGE_FLOOR, hit, total),
      hit >= COVERAGE_FLOOR, "" if hit >= COVERAGE_FLOOR else "覆盖率回落，疑有断言被静默移除")
    t("注册表条目数 >= 20（实查 %d）" % len(A.ASSERTIONS), len(A.ASSERTIONS) >= 20)
    missing_reg = ["%s-%s" % (s, c) for c, s, _l, _b, _g, _u in P4B
                   if "%s-%s" % (s, c) not in A.ASSERTIONS]
    t("P4-B 五张卡全部注册（缺 %s）" % (missing_reg or "无"), not missing_reg)

    print("\nP4-B 验收 PASS=%d FAIL=%d" % (npass, nfail))
    print("ALL PASS" if nfail == 0 else "HAS FAILURES")
    return 0 if nfail == 0 else 1


def key_of(spec, clause):
    return "%s-%s" % (spec, clause)


if __name__ == "__main__":
    sys.exit(main())
