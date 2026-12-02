# -*- coding: utf-8 -*-
"""
P3 缺口扩编回归测试（锁定盲区一已堵）。
防止"其他项目清单/暂估价"盲区被回归悄然打回：代表真实场景（来自杭政储出104号
真实招标工程量清单）必须能被新卡命中；4 张新卡结构须完整。
用法: python tests/test_p3_gap.py
"""
import sys, os, re
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))
import p3_gap_scan as P

MAND = os.path.join(BASE, "references", "mandatory")
FRONTMATTER_RE = P.FRONTMATTER_RE
sec_re = re.compile(r"^##\s*([1-6])\.", re.M)

cards = P.load_cards(MAND)
assert len(cards) >= 53, "判定卡应≥53张，实际 %d" % len(cards)

# 代表真实场景（来自真实招标工程量清单，P3 实测原缺口）
reps = [
    ("暂列金额：标化工地增加费（暂定费用）", "其他项目-暂列金额"),
    ("暂列金额：优质工程增加费（暂定费用）", "其他项目-暂列金额"),
    ("暂列金额：其他暂列金额（暂定费用）", "其他项目-暂列金额"),
    ("石材蜂窝铝复合板AL20（5-8mm厚天然大理石+1.2铝面板），石材暂估主材价700元/m2", "材料暂估主材价"),
    ("石材蜂窝铝复合板弧形墙面，石材暂估主材价1100元/m2", "材料暂估主材价"),
]
for s, label in reps:
    hits = P.match_scenario(s, cards)
    assert hits, "回归失败：真实场景[%s]零卡命中（P3 盲区一应已堵）" % label
    print("[PASS] %s -> %s" % (label, hits[0]))

# 4 张新卡结构完整性
NEW = ["GBT50500-2024-4.2.6.md", "GBT50500-2024-8.3.5.md",
       "GBT50500-2024-8.4.6.md", "GBT50500-2024-8.5.4.md"]
req = ["clause_no", "spec_code", "spec_name", "clause_type", "profession",
       "stage", "level", "keywords", "logic_status", "source"]
for fn in NEW:
    p = os.path.join(MAND, fn)
    assert os.path.exists(p), "新卡缺失: %s" % fn
    t = open(p, encoding="utf-8").read()
    m = FRONTMATTER_RE.match(t)
    assert m, "frontmatter 缺失: %s" % fn
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    miss = [k for k in req if k not in fm]
    assert not miss, "%s 缺 frontmatter 字段: %s" % (fn, miss)
    body = t.split("---", 2)[-1]
    secs = set(sec_re.findall(body))
    assert secs == {"1", "2", "3", "4", "5", "6"}, "%s 六节不全: %s" % (fn, secs)
    assert ("提醒" in body) and ("留痕" in body), "%s 违规动作缺 提醒/留痕" % fn
    assert "停止" not in body, "%s 出现 停止（违规）" % fn
    assert "应级条款" in fm.get("clause_type", ""), "%s 出处未标 应级条款" % fn
    print("[PASS] 结构完整 %s" % fn)

print("\nP3 gap 回归 ALL PASS")
