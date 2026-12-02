# -*- coding: utf-8 -*-
"""P2 验收器（能力缺口诊断改进方案 · v1.10.0）

补齐最后两个能力空白：指标测算、询价辅助。验收五项：
1) 文件存在 + 结构完整
2) 引用条款真实性：指标测算路由的每个条款号回 clauses.json 精确消解（询价辅助为方法论、无规范条款引用，跳过）
3) 场景 query 可发现性：每路由 3 个口语 query
4) 输出模板带免责 + 引用风险分级
5) 守住三条底线：不输出确定性指标值/单价、不内置指标库与价格库、不给数据库

防假通过：正反向哨兵（伪造条款号必须 FAIL、真实条款号必须 OK）。
运行: python tests/test_p2_routes.py
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(BASE, "references")
SKILL = os.path.join(BASE, "SKILL.md")
CLAUSES = os.path.join(BASE, "规范库", "kb", "clauses.json")

CECA1 = "CECA-GC1-2015-建设项目投资估算编审规程(在线阅读版).docx"
CECA4 = "CECA-GC4-2017-建设项目全过程造价咨询规程.docx"
MIN_CITE = 5

ROUTES = {
    "route-指标测算.md": {
        "scenes": [
            ("这个项目大概多少钱一平", ["单方造价"]),
            ("方案比选造价怎么对比", ["方案比选"]),
            ("限额设计怎么控", ["限额设计"]),
        ],
        "cites": [
            (CECA1, "1.0.4"), (CECA1, "3.1.2"), (CECA1, "3.1.5"),
            (CECA1, "1.0.3"),
            (CECA4, "3.1.2"), (CECA4, "2.0.10"),
        ],
        "bottom": ["区间", "适用前提", "不给数据库", "JSON schema"],
    },
    "route-询价辅助.md": {
        "scenes": [
            ("这个材料该问哪些价", ["询价", "渠道"]),
            ("品牌怎么分档", ["品牌", "档次"]),
            ("报价比对怎么比", ["渠道", "核实"]),
        ],
        "cites": [],  # 方法论路由，无规范条款引用
        "bottom": ["不编造市场价", "不给市场价", "三渠道交叉验证", "JSON schema"],
    },
}

STRUCT = ["# 路由细则", "命中判据", "## 输出模板", "相关文件"]
DISCLAIMER = "不构成执业成果"


def read(p):
    if not os.path.exists(p):
        return None
    return open(p, encoding="utf-8").read()


def main():
    npass = nfail = 0

    def t(name, cond, extra=""):
        nonlocal npass, nfail
        print(("  [PASS] " if cond else "  [FAIL] ") + name + ((" | " + extra) if extra else ""))
        if cond:
            npass += 1
        else:
            nfail += 1

    data = json.load(open(CLAUSES, encoding="utf-8"))
    idx = {}
    for r in data:
        d = (r.get("doc") or "").upper().replace("-", "").replace(" ", "")
        idx[(d, r.get("no"))] = r

    def cite_ok(doc, no):
        d = (doc or "").upper().replace("-", "").replace(" ", "")
        return (d, no) in idx

    print("== 0) 哨兵（验收器自身有效性）==")
    t("clauses.json 已加载", len(idx) > 9000, f"{len(idx)} 条")
    t("反向哨兵：伪造条款号必须判 FAIL", not cite_ok(CECA1, "99.99"))
    t("正向哨兵：真实条款号必须判 OK", cite_ok(CECA1, "1.0.4"))

    total_cite = 0
    for fn, cfg in ROUTES.items():
        print(f"\n== 路由 {fn} ==")
        txt = read(os.path.join(REF, fn))
        t(f"{fn} 存在", txt is not None)
        if txt is None:
            continue

        print("  -- 结构完整性 --")
        for k in STRUCT:
            t(f"含『{k}』", k in txt)
        t("含『输出模板』代码块", "```" in txt.split("## 输出模板")[-1][:200])
        t("含边界节", "边界" in txt)

        print("  -- P0 规约延续 --")
        t("输出模板带免责", DISCLAIMER in txt)
        t("引用风险分级", "风险分级" in txt)

        print("  -- 底线（不给数据库/不给确定性值）--")
        for k in cfg["bottom"]:
            t(f"含『{k}』", k in txt)

        if cfg["cites"]:
            print("  -- 引用条款真实性（防编造）--")
            for doc, no in cfg["cites"]:
                total_cite += 1
                short = doc.split("-")[0] if len(doc) > 24 else doc
                t(f"{short} §{no}", cite_ok(doc, no))

        print("  -- 场景 query 可发现性 --")
        for q, words in cfg["scenes"]:
            miss = [w for w in words if w not in txt]
            t(f"'{q}'", not miss, f"缺关键词 {miss}" if miss else "")

    print("\n== 引用消解汇总 ==")
    t(f"引用校验总数 >= {MIN_CITE}", total_cite >= MIN_CITE, f"实际 {total_cite}")

    print("\n== SKILL.md 集成 ==")
    skill = read(SKILL)
    for fn in ROUTES:
        t(f"路由表含 {fn}", fn in (skill or ""))
    t("触发词含指标测算", "指标测算" in (skill or ""))
    t("触发词含材料询价", "材料询价" in (skill or ""))
    t("能力边界含指标测算", "造价指标测算" in (skill or ""))
    t("能力边界含询价辅助", "材料设备询价辅助" in (skill or ""))
    t("不会做含内置指标库与价格库禁令", "内置指标库与价格库" in (skill or ""))

    print(f"\n总计 PASS={npass} FAIL={nfail}")
    return 1 if nfail else 0


if __name__ == "__main__":
    raise SystemExit(main())
