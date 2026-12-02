# -*- coding: utf-8 -*-
"""
检索落空自动落库 / 编码形态分流 / 缺口台账 三态对照验收（v1.15.2 · F8-1 F8-2 F9-1 F9-3）

【这道验收器要拦住什么】

F8 与 F9 原本被当成两件事，实查后确认是**同一个缺陷的两面**：

> **「检索落空」这个信号，在它发生的那一刻被丢弃了。**

  · F8 侧：`volmap 2010` 落空 → 只打印「（无匹配）」+ 重复列 12 条标准映射，
    **不告诉 agent 下一步干什么**，也不记录"这个前缀不认识"；
  · F9 侧：`mfind` 落空时打印了「请按 gap 子命令记录缺口」，
    但要求 agent **再手动跑一条命令**，两道手 ⇒ 实测从不执行。
  · 共同结果：`gap_log` 探针前 **0 条**（连续 5 周），而 `mandatory_index` 有 9/53 张卡
    留下命中记录 —— **"命中"有人调，"落空"没人管。**

根因一句话：**观察器不该挂在"需要养成新习惯"的位置（收尾），
应挂在"本来就会被调用"的位置（检索）。**

【三态对照（v1.15.1 起的新交付门槛，本验收器沿用）】
每一组行为都必须可区分，任一态不可区分即 FAIL：

    违规/异常态 —— 必拦 / 必记 / 必明示
    合规态     —— 必放行 / **零副作用**
    缺输入态   —— 必留痕（不得静默）

【为什么必须测"零副作用"】
F9-1 把**只读工具**变成了有副作用的工具。命中路径多写一条就是噪声，
而噪声会让人不再看台账 —— 那就等于又回到了"没人管"。

【反向验证（新验收器写完必做）】
设环境变量把本验收器指向**回退副本**即可：

    AEC_QUOTA=<回退版 query_quota.py>  AEC_KB=<回退版 query_kb.py>  AEC_MEMIO=<回退版 memory_io.py>

副本必须放 `scripts/` 或 `memory/` 下（脚本靠 `__file__` 定位定额库/规范库/记忆库），跑完即删。
**把修复临时回退后跑本验收器必须 FAIL** —— 不 FAIL 就说明它自己也是死规则。

用法: python tests/test_gap_auto.py
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

# 可指向回退副本做反向验证（默认即正式文件）
Q_QUOTA = os.environ.get("AEC_QUOTA") or os.path.join(BASE, "scripts", "query_quota.py")
Q_KB = os.environ.get("AEC_KB") or os.path.join(BASE, "scripts", "query_kb.py")
MEMIO = os.environ.get("AEC_MEMIO") or os.path.join(BASE, "memory", "memory_io.py")

PASS = 0
FAIL = 0

# 四条落空路径各自的缺口类型 —— 覆盖率守卫按它核对
EXPECT_ASSET_TYPES = {"quota", "boq_prefix", "card", "kb"}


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


def gap_rows(db):
    """返回 gap_log 的 (asset_type, missing_item, filled_at) 列表。"""
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(db)
    try:
        return con.execute(
            "SELECT asset_type, missing_item, filled_at FROM gap_log ORDER BY id").fetchall()
    finally:
        con.close()


def n_gap(db):
    return len(gap_rows(db))


def main():
    global PASS, FAIL
    print("=" * 72)
    print("检索落空自动落库 / 形态分流 / 缺口台账 三态对照验收（v1.15.2）")
    print("=" * 72)
    for p, label in ((Q_QUOTA, "query_quota"), (Q_KB, "query_kb"), (MEMIO, "memory_io")):
        t(os.path.exists(p), "%s 存在（%s）" % (label, os.path.basename(p)))
    if FAIL:
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    tmp = tempfile.mkdtemp(prefix="v1152_gap_")
    db = os.path.join(tmp, "memory.db")
    try:
        # ============================================================
        print("\n" + "-" * 72)
        print("T1 · F8-2 形态识别：三种形态必须**互不可替代**（不可区分即 FAIL）")
        print("-" * 72)
        rc_std, out_std = run([Q_QUOTA, "volmap", "0309"], db)          # 标准 → 命中
        rc_cus, out_cus = run([Q_QUOTA, "volmap", "2010"], db)          # 项目自编 → 兜底
        rc_mis, out_mis = run([Q_QUOTA, "volmap", "0313"], db)          # 疑似标准但表缺 → 补表

        t(rc_std == 0 and "第9册" in out_std, "合规态：标准前缀 0309 → 直接给册号（rc=%d）" % rc_std)
        t(rc_cus == 2, "违规态：项目自编 2010 → 退出码 2（旧版是 0，与'查到'不可区分；rc=%d）" % rc_cus)
        t(rc_mis == 2, "违规态：疑似标准但表缺 0313 → 退出码 2（rc=%d）" % rc_mis)

        t("项目自编编码" in out_cus, "自编态：明判为『项目自编编码』")
        t("映射表收录不全" in out_mis and "补表" in out_mis,
          "表缺态：明判为『表收录不全 → 该补表』（两种情形不混成同一句）")
        # —— 互斥性：这是"不可区分即 FAIL"的直接落地 ——
        t("映射表收录不全" not in out_cus and "补表" not in out_cus,
          "互斥①：自编态输出里**没有**『补表』字样（否则两态在读者眼里一样）")
        t("项目自编编码" not in out_mis,
          "互斥②：表缺态输出里**没有**『项目自编』字样")
        t("项目自编编码" not in out_std and "映射表收录不全" not in out_std,
          "互斥③：命中态输出里两种落空判词都不出现")

        print("\n" + "-" * 72)
        print("T2 · F8-1 落空给结构化降级指引（不是一句『无匹配』）")
        print("-" * 72)
        t("形态判定" in out_cus, "自编态：给出『形态判定』及依据（凭什么说不标准）")
        for k in ("工作表名", "专业信号词", "连接方式反推"):
            t(k in out_cus, "自编态：给出替代判据『%s』（按可靠性排序）" % k)
        t("volume_evidence" in out_cus, "自编态：指明依据要写进 `volume_evidence`（不凭感觉填）")
        t("现停在定册" in out_cus and "不猜" in out_cus, "自编态：明示『停在定册、不猜』（三铁律·拿不准就停）")
        t("回问用户" in out_cus and "一次一问" in out_cus, "自编态：兜底路径是回问用户且一次一问")

        print("\n" + "-" * 72)
        print("T3 · F8-2 整条编码兜底：旧版对 9/12 位编码必然落空")
        print("-" * 72)
        rc, out = run([Q_QUOTA, "volmap", "030901001"], db)
        t(rc == 0 and "第9册" in out, "整条 9 位编码 030901001（消防）→ 按前 4 位兜底命中（rc=%d）" % rc)
        t("前 4 位" in out, "……并明说匹配方式是『前 4 位专业码』（不假装原样命中）")
        rc, out = run([Q_QUOTA, "volmap", "03.01.09.001"], db)
        t(rc == 0 and "第1册" in out, "带点的 12 位写法 03.01.09.001 → 去非数字后同样命中第1册（rc=%d）" % rc)
        rc, out = run([Q_QUOTA, "volmap", "abc"], db)
        t(rc == 2 and "不含数字" in out, "缺输入态：无数字前缀 → 落空且说明原因（不静默）")

        print("\n" + "-" * 72)
        print("T4 · F9-1 落空即记（不是『再手动跑一条命令』）")
        print("-" * 72)
        # ⚠ 用 2011 而不是 2010：T1 已经跑过 2010，同 (asset_type, missing_item)
        #   再次落空**本来就该幂等跳过**（那是 T5 要测的行为）。这里要测的是"首次记录"。
        n0 = n_gap(db)
        rc, out = run([Q_QUOTA, "volmap", "2011"], db)
        n1 = n_gap(db)
        t(n1 == n0 + 1, "volmap 落空 → gap_log +1（%d → %d）" % (n0, n1))
        t("缺口已自动入库" in out, "……并打印入库留痕（记了没记，输出上看得见）")

        rc, out = run([Q_QUOTA, "search", "ZZZ本库没有的工艺ZZZ"], db)
        n2 = n_gap(db)
        t(rc == 2 and n2 == n1 + 1, "search 落空 → rc=2 且 +1（%d → %d）" % (n1, n2))
        rc, out = run([Q_QUOTA, "code", "99-999"], db)
        n3 = n_gap(db)
        t(rc == 2 and n3 == n2 + 1, "code 查无此码 → rc=2 且 +1（%d → %d）" % (n2, n3))
        rc, out = run([Q_KB, "clause", "ZZZ本库没有的条款ZZZ"], db)
        n4 = n_gap(db)
        t(rc == 2 and n4 == n3 + 1, "query_kb 落空 → rc=2 且 +1（%d → %d）" % (n3, n4))
        rc, out = run([MEMIO, "mfind", "--keyword", "ZZZ本库没有的卡ZZZ", "--db", db])
        n5 = n_gap(db)
        t(rc == 1 and n5 == n4 + 1,
          "mfind 落空 → rc=1（既有约定，test_memory_cli 已固化）且 +1（%d → %d）" % (n4, n5))
        t("缺口已自动入库" in out, "mfind 落空也自动入库（不再要求 agent 补跑一条命令）")

        print("\n" + "-" * 72)
        print("T5 · 幂等与零副作用（只读工具变有副作用后最关键的一条）")
        print("-" * 72)
        n6 = n_gap(db)
        rc, out = run([Q_QUOTA, "volmap", "2010"], db)
        n7 = n_gap(db)
        t(n7 == n6, "幂等：同一落空再跑 → **不重复写**（%d 保持 %d）" % (n7, n6))
        t("未重复写入" in out, "幂等：明示『未重复写入』而非假装新写")

        n8 = n_gap(db)
        rc, out_hit = run([Q_QUOTA, "search", "镀锌钢管", "100", "--vol", "10"], db)
        n9 = n_gap(db)
        t(rc == 0 and "10-167" in out_hit, "合规态：命中路径 rc=0（未被退出码改造波及）")
        t(n9 == n8, "**零副作用**：命中路径一条缺口都不写（%d 保持 %d）" % (n9, n8))
        rc, out_kb_hit = run([Q_KB, "clause", "综合单价", "风险", "-n", "3"], db)
        t(rc == 0 and n_gap(db) == n9, "**零副作用**：query_kb 命中路径同样不写")

        print("\n" + "-" * 72)
        print("T6 · 开关与失败隔离（旁路挂掉不能把主流程带走）")
        print("-" * 72)
        n10 = n_gap(db)
        rc, out = run([Q_QUOTA, "volmap", "2010"], db, {"COST_GAP_AUTO": "0"})
        n11 = n_gap(db)
        t(n11 == n10, "关开关：COST_GAP_AUTO=0 → 不写库（%d 保持 %d）" % (n11, n10))
        t(rc == 2 and "自动记录已关闭" in out,
          "关开关：**必须留痕**（否则『关着』与『正常记了』输出上不可区分）")
        t("现停在定册" in out, "关开关不影响检索结论本身（降级指引照常给出）")

        # 库不可写 → 检索照常
        bad = os.path.join(tmp, "not_a_db_dir")
        os.makedirs(bad, exist_ok=True)
        rc, out = run([Q_QUOTA, "volmap", "2010"], bad)
        t(rc == 2 and "项目自编编码" in out,
          "库不可写：检索结论照常返回（rc 仍为 2、指引仍在）—— 旁路失败不带走主流程")
        t("缺口自动记录失败" in out or "无法" in out,
          "库不可写：失败原因在 stderr 可见（不静默）")

        print("\n" + "-" * 72)
        print("T7 · F9-3 缺口台账必须常显（0 条态也要显示条数）")
        print("-" * 72)
        rc, out = run([MEMIO, "--db", db])
        t(rc == 0, "盘点退出码 0")
        t("【缺口台账】" in out, "盘点输出含『【缺口台账】』段")
        t(("未补齐 %d 条" % n_gap(db)) in out,
          "……且条数与库内实查一致（%d 条）" % n_gap(db))
        t("已补齐" in out, "……同时给出已补齐条数")
        empty_db = os.path.join(tmp, "empty.db")
        run([MEMIO, "mindex", "--db", empty_db, "--clause", "1.1", "--spec", "X"], empty_db)
        rc, out = run([MEMIO, "--db", empty_db])
        t("【缺口台账】未补齐 0 条" in out,
          "**0 条态也必须显示条数** —— 旧版这里一行不显示，「缺口为 0」与「观测项不存在」不可区分")

        print("\n" + "-" * 72)
        print("T8 · 退出码分层哨兵（业务码不得与框架/语言层默认码撞车）")
        print("-" * 72)
        codes = {}
        codes["q_ok"] = run([Q_QUOTA, "volmap", "0309"], db)[0]
        codes["q_miss"] = run([Q_QUOTA, "volmap", "2010"], db)[0]
        codes["q_usage"] = run([Q_QUOTA, "volmap"], db)[0]
        codes["k_ok"] = run([Q_KB, "clause", "综合单价", "风险"], db)[0]
        codes["k_miss"] = run([Q_KB, "clause", "ZZZ没有ZZZ"], db)[0]
        codes["k_usage"] = run([Q_KB, "clause"], db)[0]
        codes["m_miss"] = run([MEMIO, "mfind", "--keyword", "ZZZ没有ZZZ", "--db", db])[0]
        print("     实查退出码：%s" % codes)
        t(codes["q_ok"] == 0 and codes["k_ok"] == 0, "命中 = 0")
        t(codes["q_miss"] == 2 and codes["k_miss"] == 2, "落空 = 2")
        t(codes["q_usage"] == 3 and codes["k_usage"] == 3,
          "用法错误 = 3（**不得**沿用 argparse 默认的 2 —— 那会与'落空'撞车）")
        t(codes["m_miss"] == 1, "mfind 落空保持 1（既有约定，不改）")
        t(len({codes["q_ok"], codes["q_miss"], codes["q_usage"]}) == 3,
          "三态退出码两两不同（可区分）")

        print("\n" + "-" * 72)
        print("T9 · 覆盖率守卫：四条落空路径必须**全部**被本验收器跑过")
        print("-" * 72)
        seen = {r[0] for r in gap_rows(db) if r[0]}
        print("     实查入库的 asset_type：%s" % sorted(seen))
        t(EXPECT_ASSET_TYPES <= seen,
          "四条落空路径全覆盖（缺 %s）" % (sorted(EXPECT_ASSET_TYPES - seen) or "无"))
        # 幂等键必须含 filled_at：补齐之后，同一个缺口应当能**重新**记下来
        # （否则"补过的缺口以后再缺"就永远进不了台账）
        rc, out = run([MEMIO, "gap-fill", "--item", "2011", "--db", db])
        t(rc == 0 and "已标记补齐" in out, "gap-fill --item 通道可用（自动入库的缺口不知道 id）")
        n_before = n_gap(db)
        rc, out = run([Q_QUOTA, "volmap", "2011"], db)
        t(n_gap(db) == n_before + 1,
          "幂等只约束**未补齐**记录：补齐后同一缺口可重新入库（%d → %d）"
          % (n_before, n_gap(db)))

        print("\n" + "-" * 72)
        print("T10 · 元断言（防恒真 / 防误伤 —— 本项目最大的缺陷来源）")
        print("-" * 72)
        # 元断言 1：不许把判据写成字面量 True/False
        src = open(os.path.abspath(__file__), encoding="utf-8").read()
        lit = re.findall(r"(?m)^\s*t\(\s*(?:True|False)\s*,", src)
        t(not lit, "防恒真：本文件无 `t(True/False, ...)` 字面量判据（实查 %d 处）" % len(lit))
        # 元断言 2：判据串不得是输出模板里必然出现的字样
        NEEDLES = ["项目自编编码", "映射表收录不全", "缺口已自动入库",
                   "未重复写入", "自动记录已关闭"]
        leak = [n for n in NEEDLES if n in out_hit or n in out_kb_hit or n in out_std]
        t(not leak,
          "防恒真：落空类判据串不出现在命中态输出里（漏 %s）" % (leak or "无"))
        # 元断言 3：反向哨兵自身可信 —— 合规输入必须被判为合规
        t(rc_std == 0 and rc_cus == 2 and rc_mis == 2,
          "反向哨兵自身可信：合规放行 / 违规拦截（t() 未写反）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 72)
    print("总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    print("=" * 72)
    return 1 if FAIL else 0


def still_open(db):
    if not os.path.exists(db):
        return 0
    con = sqlite3.connect(db)
    try:
        return con.execute("SELECT COUNT(*) FROM gap_log WHERE filled_at IS NULL").fetchone()[0]
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
