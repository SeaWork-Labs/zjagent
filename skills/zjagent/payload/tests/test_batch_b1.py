# -*- coding: utf-8 -*-
"""B1 批次验收（判定卡扩编方案第七节：每批验收标准）

1) 检索命中率：每卡 2 个口语 query 实测 mfind，必须 2/2 命中
2) 词表对齐：断言层违规表述词表 ⊆ 对应卡 keywords（冷启动复验沉淀的死规矩）
3) 断言联动：配了断言的卡，违规场景必须返回 ok=False
运行: python tests/test_batch_b1.py
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
from memory.memory_io import query_mandatory  # noqa: E402
import assertions as A  # noqa: E402

DB = os.path.expanduser(r"~\.workbuddy\cost_agent\memory.db")

# (卡号, 规范码, 期望level, [口语检索词×2], 断言演示(可选))
B1 = [
    ("2.0.5", "GB55032-2022", "🔴", ["口头指令改做法", "先斩后奏变更"],
     lambda: A.assert_change_doc_complete(True, False, True)[0] is False),
    ("2.0.7", "GB55032-2022", "⚠️", ["资料不全", "后补资料"], None),
    ("3.2.1", "GB55032-2022", "🔴", ["材料没报验", "进场没复验"], None),
    ("3.4.5", "GB55032-2022", "🔴", ["假报告", "检测造假"], None),
    ("4.1.2", "GB55032-2022", "🔴", ["检验批怎么划分", "验收单元划分方案"], None),
    ("4.2.2", "GB55032-2022", "🔴", ["主控项目不合格", "检验批验收记录"], None),
    ("5.0.4", "GB55032-2022", "⚠️", ["保修期严重缺陷", "返修方案谁出"], None),
    ("2.0.8", "GB55024-2022", "🔴", ["非标线缆", "设备没有合格证"], None),
    ("9.2.1", "GB55024-2022", "🔴", ["高压交接试验", "送电前试验"], None),
    ("9.4.1", "GB55024-2022", "🔴", ["绝缘测试", "回路绝缘"], None),
    ("9.5.4", "GB55024-2022", "⚠️", ["过程验收", "中间验收记录"], None),
    ("9.5.5", "GB55024-2022", "⚠️", ["竣工资料清单", "结算资料"], None),
    ("8.1.2", "GB55020-2021", "🔴", ["材料没有中文合格证", "进场验收"], None),
    ("8.1.6", "GB55020-2021", "🔴", ["隐蔽验收", "埋地管道覆盖前"],
     lambda: A.assert_hidden_work_acceptance(False, covered=True)[0] is False),
    ("8.3.2", "GB55020-2021", "🔴", ["试压", "打压记录"], None),
    ("8.3.7", "GB55020-2021", "🔴", ["冲洗消毒", "水质检验"],
     lambda: A.assert_material_cert_chain(False, True, True)[0] is False),
]

# 词表对齐：断言违规表述词表 ⊆ 卡 keywords
ALIGN = {
    "GB55032-2022-2.0.5": ["设计变更", "变更文件", "变更手续", "口头指令", "先斩后奏"],
    "GB55020-2021-8.1.6": ["隐蔽工程", "隐蔽验收", "隐蔽前", "验收记录", "覆盖"],
    "GB55020-2021-8.1.2": ["质量证明文件", "性能检测报告", "进场验收", "中文"],
    "GBT50500-2024-3.3.1": ["无限风险", "所有风险", "一切风险", "任何风险", "全部风险"],
    "GBT50500-2024-10.5.1": ["质量保证金", "质保金", "保证金"],
}


def load_keywords(card_key):
    p = os.path.join(BASE, "references", "mandatory", card_key + ".md")
    if not os.path.exists(p):
        return None
    for line in open(p, encoding="utf-8"):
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
    for clause, spec, level, queries, _demo in B1:
        for q in queries:
            rows = query_mandatory(db_path=DB, keyword=q)
            got = [(r["spec_code"], r["clause_no"]) for r in rows]
            t(f"{spec} {clause} ← '{q}'", (spec, clause) in got,
              "" if (spec, clause) in got else f"实际命中 {got}")

    print("\n== 2) 级别与断言联动 ==")
    for clause, spec, level, _q, demo in B1:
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

    print(f"\nB1 验收 PASS={npass} FAIL={nfail}")
    print("ALL PASS" if nfail == 0 else "HAS FAILURES")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
