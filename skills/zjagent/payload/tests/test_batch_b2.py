# -*- coding: utf-8 -*-
"""B2 批次验收（判定卡扩编方案第七节：每批验收标准）— GB/T 50500-2024 应级条款 13 张

1) 检索命中率：每卡 2 个口语 query 实测 query_mandatory，必须 2/2 命中
2) 级别与断言联动：级别与卡一致；配了断言的卡，违规场景必须返回 ok=False
3) 词表对齐：断言层违规表述词表 ⊆ 对应卡 keywords（冷启动复验沉淀的死规矩）
4) 卡结构完整性：frontmatter 10 字段 + 六节齐全 + 提醒口径（无"停止"阻断）

运行: python tests/test_batch_b2.py
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
from memory.memory_io import query_mandatory  # noqa: E402
import assertions as A  # noqa: E402

DB = os.path.expanduser(r"~\.workbuddy\cost_agent\memory.db")
MAND = os.path.join(BASE, "references", "mandatory")

# (条号, 规范码, 期望level, [口语检索词×2], 断言演示(可选))
B2 = [
    ("3.1.8", "GBT50500-2024", "🔴", ["清单量算错了算谁的", "措施项目漏报了能补吗"], None),
    ("3.3.2", "GBT50500-2024", "🔴", ["变更增加的钱该谁出", "政策变了能调价吗"], None),
    ("3.3.3", "GBT50500-2024", "🔴", ["风险包干能不能调价", "措施项目漏算能补吗"], None),
    ("7.1.4", "GBT50500-2024", "🔴", ["临时设施能不能算量", "返工的活给不给计量"], None),
    ("7.1.5", "GBT50500-2024", "🔴", ["甲方一直不核对计量", "报送计量不回复"], None),
    ("7.6.1", "GBT50500-2024", "🔴", ["返工没办签证", "拆了重做不给钱"],
     lambda: A.assert_rework_claim_in_time(False)[0] is False),
    ("8.9.1", "GBT50500-2024", "🔴", ["变更项目怎么定价", "能不能直接套原单价"],
     lambda: A.assert_quantity_change_pricing(0.10, price_adjusted=True)[0] is False),
    ("8.9.2", "GBT50500-2024", "🔴", ["工程量增加太多要降价吗", "量砍了一半能涨价吗"],
     lambda: A.assert_quantity_change_pricing(0.32, price_adjusted=False)[0] is False),
    ("8.11.3", "GBT50500-2024", "🔴", ["索赔过期了还行吗", "28天没报索赔"],
     lambda: A.assert_claim_timeliness(intent_days=35, report_days=10)[0] is False),
    ("10.2.4", "GBT50500-2024", "🔴", ["过程结算付多少", "进度款只给70%"],
     lambda: A.assert_process_settlement_ratio(0.7)[0] is False),
    ("10.3.2", "GBT50500-2024", "⚠️", ["结算书怎么列项", "结算漏算了什么"], None),
    ("10.3.8", "GBT50500-2024", "🔴", ["甲方拖着不审结算", "结算报上去不回复"], None),
    ("10.3.13", "GBT50500-2024", "🔴", ["质量不合格扣钱", "结算扣修复费"], None),
]

# 词表对齐：断言违规表述词表 ⊆ 卡 keywords
ALIGN = {
    "GBT50500-2024-8.9.1": ["工程量变化", "15%", "综合单价", "合同单价", "项目特征", "施工条件"],
    "GBT50500-2024-8.9.2": ["超出15%", "合理下调", "合理上调", "采购优惠", "失去优惠"],
    "GBT50500-2024-8.11.3": ["索赔意向", "索赔报告", "28天", "逾期索赔"],
    "GBT50500-2024-10.2.4": ["施工过程结算", "支付比例", "80%"],
    "GBT50500-2024-7.6.1": ["返工确认", "书面提出", "约定时间", "报损", "报废", "返工不补偿"],
}

FM_KEYS = ["clause_no", "spec_code", "spec_name", "clause_type", "profession",
           "stage", "level", "keywords", "logic_status", "source"]
SECTIONS = ["## 1. 条文原文", "## 2. 触发场景", "## 3. 判定逻辑",
            "## 4. 违规动作", "## 5. 主体差异", "## 6. 出处"]


def read_card(card_key):
    p = os.path.join(MAND, card_key + ".md")
    if not os.path.exists(p):
        return None
    return open(p, encoding="utf-8").read()


def load_keywords(card_key):
    txt = read_card(card_key)
    if txt is None:
        return None
    for line in txt.split("\n"):
        if line.startswith("keywords:"):
            return line.split(":", 1)[1].strip().strip('"')
    return ""


def main():
    npass = nfail = 0

    def t(name, cond, extra=""):
        nonlocal npass, nfail
        print(("  [PASS] " if cond else "  [FAIL] ") + name + ((" | " + extra) if extra else ""))
        if cond:
            npass += 1
        else:
            nfail += 1

    print("== 1) 检索命中率（每卡 2 个口语 query）==")
    for clause, spec, level, queries, _demo in B2:
        for q in queries:
            rows = query_mandatory(db_path=DB, keyword=q)
            got = [(r["spec_code"], r["clause_no"]) for r in rows]
            t(f"{spec} {clause} <- '{q}'", (spec, clause) in got,
              "" if (spec, clause) in got else f"实际命中 {got}")

    print("\n== 2) 级别与断言联动 ==")
    for clause, spec, level, _q, demo in B2:
        rows = query_mandatory(db_path=DB, keyword=clause)
        hit = next((r for r in rows if r["spec_code"] == spec and r["clause_no"] == clause), None)
        if hit is None:
            t(f"{spec} {clause} 级别校验", False, "索引查无此卡")
            continue
        t(f"{spec} {clause} level={hit['level']}", hit["level"] == level,
          "" if hit["level"] == level else f"期望 {level}")
        if demo:
            t(f"{spec} {clause} 断言联动", demo())

    print("\n== 3) 词表对齐（断言违规表述 ⊆ 卡 keywords）==")
    for card_key, words in ALIGN.items():
        kw = load_keywords(card_key)
        if kw is None:
            t(f"{card_key} 卡存在", False, "文件缺失")
            continue
        missing = [w for w in words if w not in kw]
        t(f"{card_key} 词表对齐", not missing, "" if not missing else f"缺 {missing}")

    print("\n== 4) 卡结构完整性（frontmatter + 六节 + 提醒口径）==")
    for clause, spec, level, _q, _demo in B2:
        key = f"{spec}-{clause}"
        txt = read_card(key)
        if txt is None:
            t(f"{key} 卡存在", False, "文件缺失")
            continue
        fm = dict(re.findall(r"^([a-z_]+): (.*)$", txt.split("---")[1] if "---" in txt else "", re.M))
        missing_fm = [k for k in FM_KEYS if k not in fm]
        t(f"{key} frontmatter 10 字段", not missing_fm,
          "" if not missing_fm else f"缺 {missing_fm}")
        missing_sec = [s for s in SECTIONS if s not in txt]
        t(f"{key} 六节齐全", not missing_sec, "" if not missing_sec else f"缺 {missing_sec}")
        # 提醒口径：违规动作不得出现"停止/阻断"，必须含"提醒"与"留痕"
        sec4 = txt.split("## 4. 违规动作")[1].split("## 5.")[0] if "## 4. 违规动作" in txt else ""
        t(f"{key} 提醒口径", ("提醒" in sec4 and "留痕" in sec4 and "停止" not in sec4),
          "" if ("提醒" in sec4 and "留痕" in sec4 and "停止" not in sec4) else f"动作节={sec4.strip()[:80]}")
        # 出处须标注应级条款（不得冒充强条）
        sec6 = txt.split("## 6. 出处")[1] if "## 6. 出处" in txt else ""
        t(f"{key} 出处标应级条款", ("应级条款" in sec6 and "强条" not in sec6),
          "" if ("应级条款" in sec6 and "强条" not in sec6) else f"出处={sec6.strip()[:80]}")

    print(f"\nB2 验收 PASS={npass} FAIL={nfail}")
    print("ALL PASS" if nfail == 0 else "HAS FAILURES")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
