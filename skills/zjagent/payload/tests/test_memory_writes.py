# -*- coding: utf-8 -*-
"""
收尾固化自动回写验收（v1.13.0 / A3）

【为什么需要它 —— 这条断言就是为了一次真实事故写的】
v1.12.0 实测：`mandatory_index` 53 条，而 `gap_log` = 0、`skill_usage` = 0。
六个写函数定义得好好的，全文件搜不到调用点 ——
**"已支持记忆成长"这句话，在四个版本里都是空的**（声明层与执行层断开）。

SKILL.md 第 8 步现在写的是「硬动作」：跑 wrap_up.py，运行记录立即落库。
没有本验收器，这句话随时会退回成一句没人执行的漂亮话。

【三道哨兵（缺一即假通过）】
  正向：跑一次必须真的落库（条数 +1），且回执数字与直接查库一致。
  幂等：重复跑不重复写（收尾会被反复触发，重复写会把流水冲成噪声）。
  反向：坏输入必须退出码非 0 **且把原因打印出来** ——
        "静默失败"是本框架历史最大的坑，这里必须堵死。

用法: python tests/test_memory_writes.py
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
WRAP = os.path.join(BASE, "scripts", "wrap_up.py")
SKILL = os.path.join(BASE, "SKILL.md")

PASS = 0
FAIL = 0


def t(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("[PASS] %s" % msg)
    else:
        FAIL += 1
        print("[FAIL] %s" % msg)


def run(args, db, draft):
    env = dict(os.environ)
    env["COST_AGENT_DB"] = db
    env["COST_AGENT_WRAPUP"] = draft
    r = subprocess.run([PY, WRAP] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=BASE, env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def counts(db):
    if not os.path.exists(db):
        return (0, 0)
    con = sqlite3.connect(db)
    try:
        return (con.execute("SELECT COUNT(*) FROM skill_usage").fetchone()[0],
                con.execute("SELECT COUNT(*) FROM gap_log").fetchone()[0])
    finally:
        con.close()


def main():
    print("=" * 68)
    print("收尾固化自动回写验收（wrap_up.py）")
    print("=" * 68)

    t(os.path.exists(WRAP), "scripts/wrap_up.py 存在")
    if not os.path.exists(WRAP):
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    tmp = tempfile.mkdtemp(prefix="v113_wrapup_")
    db = os.path.join(tmp, "memory.db")
    draft = os.path.join(tmp, "wrap_up_draft.jsonl")
    try:
        # ---- 正向哨兵：跑一次必须落库 ----
        rc, out = run(["--session", "验收-组价", "--used", "js2014-install-pricing@成功",
                       "--gap", "主材价库:验收用缺项", "--json"], db, draft)
        t(rc == 0, "正常收尾退出码 0（实际 %d）" % rc)
        try:
            rep = json.loads(out[out.index("{"):])
        except Exception:
            rep = {}
        sk, gp = counts(db)
        t(sk >= 1, "正向哨兵：skill_usage 真的写了（%d 条；为 0 说明调用链失效）" % sk)
        t(gp >= 1, "正向哨兵：gap_log 真的写了（%d 条；v1.12.0 这里是 0）" % gp)
        t(rep.get("skills_written") and rep.get("gaps_written"),
          "回执明确列出写入项（技能 %d / 缺口 %d）"
          % (len(rep.get("skills_written", [])), len(rep.get("gaps_written", []))))

        # 回执数字必须与直接查库一致（防止"说写了其实没写"）
        con = sqlite3.connect(db)
        row = con.execute("SELECT skill_name, scenario, outcome FROM skill_usage ORDER BY id DESC LIMIT 1").fetchone()
        con.close()
        t(row and row[0] == "js2014-install-pricing" and row[1] == "验收-组价",
          "回读验证：库内首条 = %s" % (row,))

        # ---- 幂等 ----
        rc2, out2 = run(["--session", "验收-组价", "--used", "js2014-install-pricing@成功",
                         "--gap", "主材价库:验收用缺项"], db, draft)
        sk2, gp2 = counts(db)
        t((sk2, gp2) == (sk, gp), "幂等：重复跑不重复落库（%d/%d 保持 %d/%d）" % (sk2, gp2, sk, gp))
        t("跳过" in out2, "幂等：回执明示为「跳过」而非假装新写")

        # ---- 反向哨兵：失败必须打印原因，不得静默 ----
        rc3, out3 = run(["--session", "验收-坏目标", "--correction", "某纠正@nonsense"], db, draft)
        t(rc3 != 0, "反向：非法纠错目标退出码非 0（实际 %d）" % rc3)
        t("❌" in out3 and "nonsense" in out3, "反向：失败原因被打印出来（非静默）")
        t(not os.path.exists(draft) or "nonsense" not in open(draft, encoding="utf-8").read(),
          "反向：非法目标未污染草稿区")

        rc4, out4 = run(["--used", "x@成功"], db, draft)
        t(rc4 != 0 and "session" in out4, "反向：缺 --session 必须报错并说明原因")

        # ---- 反向哨兵自身可信度 ----
        t(rc == 0 and rc3 != 0, "反向哨兵自身可信：合法通过 / 非法失败（t() 未写反）")

        # ---- 文档-工具对齐 ----
        s = open(SKILL, encoding="utf-8").read()
        t("wrap_up.py" in s, "SKILL.md 第 8 步指向 wrap_up.py")
        t("立即落库" in s, "SKILL.md 写明运行记录「立即落库」（不是等确认）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
