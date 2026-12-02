# -*- coding: utf-8 -*-
"""
高危幻觉引用拦截 + 输出顺序（原文在前/结论在后）验收（v1.15.3 · F10+F11）

【这道验收器要拦住什么】

用户给出的两个**真实**幻觉样例 —— 特征一致：**总编号真实存在，子条款号与条文内容是编的**。

    样例1  GB50303-2015 第 12.3.7 条（母线槽穿越防火分区须单独防火封堵、支架单独计量）
    样例2  GB50261-2017 第 7.2.11 条（管道变更>2m 须单独编制现场签证）
    正对照  GB/T 50500-2024 第 3.1.6 条（真实存在，必须命中）

为什么这种幻觉杀伤力最强（用户原话）：编号真实 ⇒ 造价/审计看到 GB 号默认规范为真，
**不逐条翻原文**；写进签证/变更/造价争议回复提交审计时，逐条核对即翻车。

【旧版为什么拦不住 —— 不是"没拦"，是"拦了但分不清"】
旧版 `query_kb.py` 落空只打印一句「（无命中）」+「请换关键词」，对三种**性质完全不同**的
情形输出**逐字相同**：

    L1 标准在库 + 条文已抽  → 是词没对上，换词**有用**
    L2 标准在库 + 条文未抽  → 换词**完全无用**，得先补原件做抽取
    L3 标准**不在库**       → 换词**完全无用**，得先取得标准

对 L2/L3 说"你再去试试"是纯浪费；更糟的是，那句"再去试试"的暗示正是把人推向
**"试累了，就编一个看上去像真的"** 的最后一环 —— 也就是本框架立身之本那条根因链的终点。

【反向验证（新验收器写完必做，本仓库惯例）】
把 `AEC_KB` 指向**去掉 diagnose_miss 的旧版** `query_kb.py` 副本，本验收器必须 FAIL。
不 FAIL 就说明它自己也是死规则。
副本须放 `scripts/` 下（脚本靠 `__file__` 定位规范库），跑完即删。

【为什么"输出顺序"也进验收器】
"编的规范"和"真的规范"从外面看一模一样，靠的就是 **结论先出现、依据排后面、读者不再回头核**。
所以原文前置不是文风偏好，是防线；写进文档就必须能验。
⚠️ 断言一律写成**结构比对**（模板块内「📖 原文」必须出现在「✅ 结论 / ⚖️ 判定」之前），
**不用「先给结论」这类关键词** —— 解释性文字里恰恰会引用这句旧话作反例，
本仓库已两次因关键词锚点误判（v2.1 附录 C、v2.2 手册）。锚点要么完整原句，要么比结构。

用法: python tests/test_hallucination_cite.py
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
SKILL = BASE

# 可指向回退副本做反向验证（默认即正式文件）
Q_KB = os.environ.get("AEC_KB") or os.path.join(BASE, "scripts", "query_kb.py")

PASS = 0
FAIL = 0

# 用户给出的三个样例（前两个是幻觉，第三个是正对照）
SAMPLE_L2 = ("GB50303-2015", "12.3.7")     # 标准在库但 pending_ocr → L2
SAMPLE_L3 = ("GB50261-2017", "7.2.11")     # 标准不在库 → L3
SAMPLE_L1 = ("GBT51262-2017", "99.99.9")   # 标准在库且已抽 564 条 → L1
SAMPLE_HIT = ("GBT50500-2024", "3.1.6")    # 正对照，真条

EXPECT_LEVELS = {"L0", "L1", "L2", "L3"}   # 覆盖率守卫


def t(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("[PASS] %s" % msg)
    else:
        FAIL += 1
        print("[FAIL] %s" % msg)


def run(args, db=None, extra_env=None):
    env = dict(os.environ)
    if db:
        env["COST_AGENT_DB"] = db
    env.update(extra_env or {})
    r = subprocess.run([PY] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=BASE, env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def cite(doc, no, db=None, extra_env=None):
    return run([Q_KB, "clause", no, "--doc", doc, "--no", no], db, extra_env)


def gap_rows(db):
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(db)
    try:
        return con.execute(
            "SELECT asset_type, missing_item FROM gap_log ORDER BY id").fetchall()
    finally:
        con.close()


def read(rel):
    with open(os.path.join(SKILL, rel), encoding="utf-8") as f:
        return f.read()


def fenced_blocks(md):
    """取文内全部 ``` 围栏块内容（用于模板结构比对，不依赖关键词）。"""
    return re.findall(r"```[^\n]*\n(.*?)```", md, re.S)


def main():
    global PASS, FAIL
    print("=" * 72)
    print("高危幻觉引用拦截 + 输出顺序验收（v1.15.3）")
    print("=" * 72)
    t(os.path.exists(Q_KB), "query_kb.py 存在（%s）" % os.path.basename(Q_KB))
    if FAIL:
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    tmp = tempfile.mkdtemp(prefix="v1153_hal_")
    db = os.path.join(tmp, "memory.db")
    try:
        # ============================================================
        print("\n" + "-" * 72)
        print("T1 · 两个真实幻觉样例必须被拦（且退出码可程序化判定）")
        print("-" * 72)
        rc2, out2 = cite(*SAMPLE_L2, db)
        rc3, out3 = cite(*SAMPLE_L3, db)
        rc_ok, out_ok = cite(*SAMPLE_HIT, db)

        t(rc2 == 2, "样例1 %s §%s → 退出码 2（检索落空，可程序化判定；rc=%d）" % (SAMPLE_L2 + (rc2,)))
        t(rc3 == 2, "样例2 %s §%s → 退出码 2（rc=%d）" % (SAMPLE_L3 + (rc3,)))
        t(rc_ok == 0, "正对照 %s §%s → 退出码 0（**证明不是把一切都判落空**；rc=%d）"
          % (SAMPLE_HIT + (rc_ok,)))
        t("3.1.6" in out_ok and "税前全费用" in out_ok,
          "正对照命中并贴出原文（不是只回一个编号就算命中）")
        t("（无命中）" in out2 and "（无命中）" in out3,
          "两个幻觉样例都不是静默跳过，明示『（无命中）』")

        # ============================================================
        print("\n" + "-" * 72)
        print("T2 · 三级互斥：L1/L2/L3 **互不可区分即 FAIL**（这是本次改动的核心）")
        print("-" * 72)
        rc1, out1 = cite(*SAMPLE_L1, db)
        rc0, out0 = run([Q_KB, "clause", "ZZZ本库没有的条款ZZZ", "--no", "999.999.999"], db)
        t(rc1 == 2 and rc0 == 2, "L1 与 L0 两路也都落空（rc=%d / %d）" % (rc1, rc0))

        marks = {"L0": (out0, "🔎 诊断 L0"), "L1": (out1, "🔎 诊断 L1"),
                 "L2": (out2, "🔎 诊断 L2"), "L3": (out3, "🔎 诊断 L3")}
        seen = set()
        for lvl, (out, mark) in marks.items():
            if mark in out:
                seen.add(lvl)
            others = [m for k, (o, m) in marks.items() if k != lvl]
            t(mark in out, "%s：输出含判词『%s』" % (lvl, mark))
            t(all(v not in out for v in others),
              "%s：输出里**没有**其他级别的判词（否则两态在读者眼里一样）" % lvl)
        t(EXPECT_LEVELS <= seen,
          "覆盖率守卫：L0/L1/L2/L3 四级全部被测到（缺 %s）" % (sorted(EXPECT_LEVELS - seen) or "无"))

        # ============================================================
        print("\n" + "-" * 72)
        print("T3 · L2/L3 必须**明说换词没用**（不许写成『建议换个说法再试』）")
        print("-" * 72)
        t("标准在库，但条文尚未抽取" in out2, "L2：判词为『标准在库，但条文尚未抽取』")
        t("pending_ocr" in out2, "L2：把库内状态（pending_ocr）摊出来，不让人猜")
        t("已抽条款：0 条" in out2, "L2：明示已抽 0 条（『没有』与『没抽』可区分）")
        t("不在库内" in out3, "L3：判词为『该标准不在库内』")
        t("documents.json" in out3, "L3：指明判据来源（documents.json 里查无此标准号）")

        t("换关键词**没有用**" in out2 and "换关键词**没有用**" in out3,
          "L2/L3：**明说『换关键词没有用』** —— 这是掐断『试累了就编』的关键一句")
        t("换同义词" in out1, "L1：反过来，明说**换词有用**（换同义词 / 精确定位）")
        t("换关键词**没有用**" not in out1,
          "L1：不得出现『换关键词没有用』（否则 L1 被误判成无救，白劝退）")
        t("换同义词" not in out2 and "换同义词" not in out3,
          "L2/L3：不得出现『换同义词』（那是 L1 的处方，用错即浪费一轮）")

        # ============================================================
        print("\n" + "-" * 72)
        print("T4 · 落空必须给三条替代路径 + 明令禁止补条款号")
        print("-" * 72)
        for lvl, out in (("L1", out1), ("L2", out2), ("L3", out3)):
            t("不得凭印象补一个条款号" in out,
              "%s：明令『此处不得凭印象补一个条款号』（三铁律·拿不准就停）" % lvl)
            t(all(x in out for x in ("①", "②", "③")),
              "%s：给出三条替代路径（①②③ 齐备）" % lvl)
            t("无规范依据可溯" in out,
              "%s：第③条要求写明『无规范依据可溯』（降级也要留痕，不许含糊）" % lvl)
            t("等效标准" in out, "%s：第②条给『改引已入库等效标准』这条路" % lvl)
        t("先补库" in out2 and "先补库" in out3,
          "L2/L3：第①条是『先补库』（这两类的正解是补资产，不是改词）")
        t("规范库/raw/" in out2 and "没有**原文可查" in out2,
          "L2/L3：点明 `规范库/raw/` 当前为空 —— 不许让 agent 以为框架内有原文可查")
        t("已按 🔴 缺口入台账" in out2 and "已按 🔴 缺口入台账" in out3,
          "L2/L3：落空即入台账（信号在发生的那一秒就被留住，不留到收尾）")

        # ============================================================
        print("\n" + "-" * 72)
        print("T5 · 落空入台账（幻觉引用必须留下可回查的记录）")
        print("-" * 72)
        rows = gap_rows(db)
        items = ["%s %s" % (d, n) for d, n in (SAMPLE_L2, SAMPLE_L3, SAMPLE_L1)]
        for it in items:
            t(any(r[1] == it for r in rows), "台账含缺口项『%s』" % it)
        t(all(r[0] == "kb" for r in rows), "台账 asset_type 全为 `kb`（补齐后可按类型回查）")
        t("📝 缺口已自动入库" in out2, "落空就地打印入库留痕（记了没记，输出上看得见）")
        n_before = len(rows)
        cite(*SAMPLE_L2, db)
        t(len(gap_rows(db)) == n_before,
          "幂等：同一幻觉引用再查一次 → 不重复写（%d 保持 %d）" % (n_before, len(gap_rows(db))))
        cite(*SAMPLE_HIT, db)
        t(len(gap_rows(db)) == n_before,
          "**零副作用**：命中路径一条缺口都不写（只读工具不许留噪声）")

        # ============================================================
        print("\n" + "-" * 72)
        print("T6 · 退出码分层（幻觉与用法错误不可互冒）")
        print("-" * 72)
        codes = {
            "命中": cite(*SAMPLE_HIT, db)[0],
            "落空": cite(*SAMPLE_L2, db)[0],
            "用法错误": run([Q_KB, "clause"], db)[0],
        }
        print("     实查退出码：%s" % codes)
        t(codes["命中"] == 0 and codes["落空"] == 2, "命中=0 / 落空=2")
        t(codes["用法错误"] == 3,
          "用法错误=3（**不得**沿用 argparse 默认的 2 —— 那会与『落空』撞车）")
        t(len(set(codes.values())) == 3, "三态退出码两两不同（可区分）")

        # ============================================================
        print("\n" + "-" * 72)
        print("T7 · 输出顺序：**原文在前、结论在后**（结构比对，非关键词匹配）")
        print("-" * 72)
        order_checks = [
            ("references/route-规范咨询.md", "📖 原文", "✅ 结论"),
            ("references/route-红线.md", "📖 原文", "⚖️ 判定"),
        ]
        for rel, first, later in order_checks:
            md = read(rel)
            blocks = [b for b in fenced_blocks(md) if first in b and later in b]
            t(len(blocks) >= 1,
              "%s：存在同时含『%s』与『%s』的输出模板块（实查 %d 个）"
              % (rel, first, later, len(blocks)))
            bad = [i for i, b in enumerate(blocks) if b.index(first) > b.index(later)]
            t(not bad,
              "%s：每个模板块里『%s』都排在『%s』**之前**（违序块 %s）"
              % (rel, first, later, bad or "无"))

        # 完整原句锚点（不用关键词 —— 解释性文字里会引用旧说法作反例）
        anchors = [
            ("SKILL.md", "**并且依据必须排在结论前面**"),
            ("SKILL.md", "**不得先抛结论、再补依据**"),
            ("references/route-规范咨询.md", "## 答法四层（v1.15.3 改：**原文在前，结论在后**）"),
            ("references/route-规范咨询.md", "**不得先抛结论再补依据**"),
            ("references/route-规范咨询.md", "📖 原文：未取到"),
            ("规范库/cards/使用说明.md", "**先贴卡内原文与出处，再给判定**"),
            ("操作使用说明书.md", "先把库里的条文原文贴给你"),
        ]
        for rel, s in anchors:
            t(s in read(rel), "%s 含『%s』" % (rel, s))

        t("回流防线" in read("references/route-规范咨询.md") or "必须回头撤掉那句结论"
          in read("references/route-规范咨询.md"),
          "route-规范咨询.md：写入了『先说了结论就得回头撤掉』的回流防线")

        # ============================================================
        print("\n" + "-" * 72)
        print("T8 · 元断言（防恒真 / 防误伤 —— 本项目最大的缺陷来源）")
        print("-" * 72)
        src = open(os.path.abspath(__file__), encoding="utf-8").read()
        lit = re.findall(r"(?m)^\s*t\(\s*(?:True|False)\s*,", src)
        t(not lit, "防恒真：本文件无 `t(True/False, ...)` 字面量判据（实查 %d 处）" % len(lit))

        NEEDLES = ["诊断 L0", "诊断 L1", "诊断 L2", "诊断 L3",
                   "换关键词**没有用**", "不得凭印象补一个条款号", "缺口已自动入库"]
        leak = [n for n in NEEDLES if n in out_ok]
        t(not leak, "防恒真：落空类判据串不出现在**命中态**输出里（漏 %s）" % (leak or "无"))

        t(rc_ok == 0 and rc2 == 2 and rc1 == 2 and rc0 == 2,
          "反向哨兵自身可信：命中放行 / 各类落空拦截（t() 未写反）")

        # 三种落空的输出**必须两两不同** —— 不可区分即 FAIL（本次改动的立身之本）
        trio = {lvl: marks[lvl][0] for lvl in ("L1", "L2", "L3")}
        t(len(set(trio.values())) == 3,
          "L1/L2/L3 三份输出逐字不同（不是同一句话换个词）")

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 72)
    print("总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    print("=" * 72)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
