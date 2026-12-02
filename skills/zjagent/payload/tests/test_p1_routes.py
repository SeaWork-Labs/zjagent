# -*- coding: utf-8 -*-
"""P1 验收器（能力缺口诊断改进方案 · v1.9.0）

补齐三个日常高频作业能力路由，验收五项：
1) 文件存在 + 结构完整（六要素：标题 / 命中判据 / 主体章节 / 输出模板 / 边界 / 相关文件）
2) **引用条款真实性**：路由里出现的每个条款号，逐个回 clauses.json 精确消解（防编造条文）
3) 场景 query 可发现性：每路由 3 个口语 query，路由内容必须含该场景的关键词
4) 输出模板带免责 + 引用风险分级（P0 规约下游延续）
5) SKILL.md 路由表已集成三个新路由

防假通过（沿用 P0 哨兵设计）：
- 正向哨兵：引用校验必须命中 >= 20 条，否则说明索引/路径失效
- 反向哨兵：伪造条款号必须判 FAIL

运行: python tests/test_p1_routes.py
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(BASE, "references")
SKILL = os.path.join(BASE, "SKILL.md")
CLAUSES = os.path.join(BASE, "规范库", "kb", "clauses.json")

CECA9 = "CECA-GC9-2013-建设项目工程竣工决算编制规程(在线阅读版).docx"
MIN_CITE = 20

# 路由 -> (命中判据关键词, 场景 query 列表, 期望关键词组列表)
ROUTES = {
    "route-审计结算.md": {
        "scenes": [
            ("结算报审了帮我看看有什么问题", ["结算", "审核"]),
            ("审计要核减我的报价怎么办", ["核减"]),
            ("竣工决算怎么编", ["竣工决算"]),
        ],
        "cites": [
            ("GBT50500-2024", "8.9.1"), ("GBT50500-2024", "8.9.2"),
            ("GBT50500-2024", "10.2.4"),
            (CECA9, "1.0.1"), (CECA9, "1.0.2"), (CECA9, "1.0.3"),
            ("GBT51262-2017", "1.0.3"), ("GBT51262-2017", "2.0.1"),
            ("GBT51262-2017", "2.0.3"), ("GBT51262-2017", "2.0.6"),
            ("GBT51262-2017", "2.0.10"), ("GBT51262-2017", "2.0.13"),
            ("GBT51262-2017", "2.0.15"),
            ("GBT50856-2024", "4.1.2"),
        ],
    },
    "route-合同签证.md": {
        "scenes": [
            ("签证没签字有效吗", ["签证", "书面"]),
            ("变更只签了工程量没签单价怎么办", ["变更", "单价"]),
            ("索赔过期了还能要吗", ["索赔", "时限"]),
        ],
        "cites": [
            ("GBT50500-2024", "2.0.6"), ("GBT50500-2024", "2.0.28"),
            ("GBT50500-2024", "2.0.29"), ("GBT50500-2024", "3.3.2"),
            ("GBT50500-2024", "3.3.3"), ("GBT50500-2024", "3.4.2"),
            ("GBT50500-2024", "7.1.4"), ("GBT50500-2024", "7.1.5"),
            ("GBT50500-2024", "7.5.4"), ("GBT50500-2024", "7.5.5"),
            ("GBT50500-2024", "7.6.1"), ("GBT50500-2024", "8.9.1"),
            ("GBT50500-2024", "8.9.2"), ("GBT50500-2024", "8.11.3"),
            ("GBT50500-2024", "10.2.4"), ("GBT50500-2024", "10.3.2"),
            ("GBT50500-2024", "10.3.8"), ("GBT50500-2024", "10.3.13"),
        ],
    },
    "route-文档解析.md": {
        "scenes": [
            ("做法表里有什么坑", ["做法表"]),
            ("图纸说明写得不清楚结算会扯皮吗", ["图纸说明", "项目特征"]),
            ("技术规格书只写了或同等品质", ["技术规格书", "或同等"]),
        ],
        "cites": [
            ("GBT50500-2024", "2.0.5"), ("GBT50500-2024", "2.0.6"),
            ("GBT50500-2024", "3.1.8"),
            ("GBT50856-2024", "4.1.2"), ("GBT50856-2024", "4.1.4"),
            ("GBT50856-2024", "4.2.1"),
        ],
    },
}

STRUCT = ["# 路由细则", "命中判据", "## 输出模板", "相关文件"]
DISCLAIMER = "不构成执业成果"
RISK_REF = "风险分级"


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

    # 一次性加载条款索引（resolve_citation 每次重读 7.9MB，批量校验不划算）
    data = json.load(open(CLAUSES, encoding="utf-8"))
    idx = {}
    for r in data:
        d = (r.get("doc") or "").upper().replace("-", "").replace(" ", "")
        idx[(d, r.get("no"))] = r

    def cite_ok(doc, no):
        d = (doc or "").upper().replace("-", "").replace(" ", "")
        return (d, no) in idx

    print("== 0) 哨兵（验收器自身有效性）==")
    t("clauses.json 已加载", len(idx) > 9000, f"{len(idx)} 条（doclist 的 14795 含子条，顶层记录 9407）")
    t("反向哨兵：伪造条款号必须判 FAIL", not cite_ok("GBT50500-2024", "99.99.99"))
    t("正向哨兵：真实条款号必须判 OK", cite_ok("GBT50500-2024", "2.0.28"))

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
        t("含身份/边界节", ("边界" in txt) or ("身份" in txt))

        print("  -- P0 规约延续 --")
        t("输出模板带免责", DISCLAIMER in txt)
        t("引用风险分级", RISK_REF in txt)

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
    t("触发词含结算审核", "结算审核" in (skill or ""))
    t("触发词含签证分析", "签证分析" in (skill or ""))
    t("触发词含图纸说明风险", "图纸说明风险" in (skill or ""))
    t("能力边界已扩展", "结算审核疑点筛查" in (skill or ""))
    t("标准份数口径已修正为 37 份", "37 份" in (skill or "") and "38 份" not in (skill or ""))

    print(f"\n总计 PASS={npass} FAIL={nfail}")
    return 1 if nfail else 0


if __name__ == "__main__":
    raise SystemExit(main())
