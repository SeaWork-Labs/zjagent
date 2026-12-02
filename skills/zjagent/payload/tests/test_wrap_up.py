# -*- coding: utf-8 -*-
"""
纠错沉淀三岔口验收（v1.13.0 / A4）

【为什么需要它】
"用户纠正了内容"这件事，在本框架里原本只有一个去向：凭 agent 自觉。
而规则换载体的四类映射（模型常识→删 / 反常识事实→Gotchas / 脆弱必固定顺序→断言脚本 /
口径偏好→记忆库）**写错地方等于没写**：
  · 把"口径偏好"写进 Gotchas，会污染"反常识事实"这一节的信噪比；
  · 把"可判定规则"只写进 MEMORY.md，就没有任何代码会去检查它；
  · 把"反常识事实"只写进断言脚本，模型读不到，下次照样猜错。

所以 A4 把三岔口做成**强制的**：`--correction 内容@目标`，目标只能是
gotchas / script / memory，写不出来就报错 —— 逼着当场分类，而不是"先记着以后再说"。

【为什么是草稿而不是直接写正文】
运行流水（用了什么卡）写错无害；**改 SKILL.md / 断言 / 记忆库是全局规则变更**，
自动改 = 无人复核的静默漂移。所以走草稿区（JSONL，不进库，保持"记忆库只有三表"的约定），
`--commit` 只标记状态 + 打印落地目标，**不代替人去改正文**。

用法: python tests/test_wrap_up.py
"""
import json
import os
import shutil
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


def drafts(path):
    if not os.path.exists(path):
        return []
    out = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            try:
                out.append(json.loads(ln))
            except Exception:
                out.append({"status": "broken"})
    return out


def main():
    print("=" * 68)
    print("纠错沉淀三岔口验收（gotchas / script / memory）")
    print("=" * 68)

    t(os.path.exists(WRAP), "scripts/wrap_up.py 存在")
    if not os.path.exists(WRAP):
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    tmp = tempfile.mkdtemp(prefix="v113_fork_")
    db = os.path.join(tmp, "memory.db")
    draft = os.path.join(tmp, "wrap_up_draft.jsonl")
    try:
        # ---- 三岔口：三条各走一遍 ----
        cases = [("镀锌钢管必须按册定价@script", "script"),
                 ("定额基价不是综合单价@gotchas", "gotchas"),
                 ("江苏项目一律按江苏2014定额@memory", "memory")]
        for raw, tgt in cases:
            rc, out = run(["--session", "验收-三岔口", "--correction", raw], db, draft)
            t(rc == 0, "目标 %s 收下（退出码 %d）" % (tgt, rc))
        ds = drafts(draft)
        got = {d.get("target") for d in ds if d.get("status") == "draft"}
        t(got == {"script", "gotchas", "memory"}, "三条纠错分别落到三个岔口（实际 %s）" % got)
        t(all(d.get("session") == "验收-三岔口" and d.get("created_at") for d in ds),
          "草稿带任务名与时间戳（可追溯）")

        # ---- status 必须看得见 ----
        rc, out = run(["--status"], db, draft)
        t(rc == 0 and "3" in out and "待" not in out.split("【纠错沉淀草稿区】")[0], "--status 正常返回")
        t(out.count("⏳") == 3, "status 列出 3 条待合入（实际 %d）" % out.count("⏳"))
        t("合入目标" in out, "status 给出每条的人工合入目标文件")

        # ---- commit：只标记，不改正文 ----
        skill_before = open(SKILL, encoding="utf-8").read()
        rc, out = run(["--commit"], db, draft)
        t(rc == 0, "commit 退出码 0")
        ds2 = drafts(draft)
        t(all(d.get("status") == "committed" for d in ds2), "commit 后全部标记为 committed")
        t(all(d.get("committed_at") for d in ds2), "committed 带时间戳")
        rc, out = run(["--status"], db, draft)
        t(out.count("⏳") == 0, "commit 后无待合入项")
        t(open(SKILL, encoding="utf-8").read() == skill_before,
          "commit **没有**自动改 SKILL.md（全局规则变更必须人看 diff）")

        # ---- 反向哨兵 ----
        rc, out = run(["--session", "验收-反向", "--correction", "没有目标的纠正"], db, draft)
        t(rc != 0 and "@" in out, "反向：缺 @目标 必须失败并说明")
        rc, out = run(["--session", "验收-反向", "--correction", "内容@随便写"], db, draft)
        t(rc != 0 and "不合法" in out, "反向：非法目标必须失败并列出合法值")
        rc, out = run(["--session", "验收-反向", "--correction", "@gotchas"], db, draft)
        t(rc != 0, "反向：空内容必须失败")
        n_before = len([d for d in drafts(draft) if d.get("status") == "draft"])
        t(n_before == 0, "反向：三条非法输入一条都没进草稿区（实际新增 %d）" % n_before)

        # ---- 反向哨兵自身可信度 ----
        rc_ok, _ = run(["--session", "验收-反向", "--correction", "合法内容@gotchas"], db, draft)
        t(rc_ok == 0 and rc != 0, "反向哨兵自身可信：合法通过 / 非法失败（t() 未写反）")

        # ---- 词表对齐：文档三落点 与 工具三岔口 逐词对应 ----
        s = open(SKILL, encoding="utf-8").read()
        t("纠错沉淀" in s, "SKILL.md 第 7 步标题含「纠错沉淀」")
        t("易错点（Gotchas）" in s, "落点① 易错点（Gotchas）在文档中")
        t("断言脚本" in s, "落点② 断言脚本在文档中")
        t("MEMORY.md" in s, "落点③ MEMORY.md 在文档中")
        src = open(WRAP, encoding="utf-8").read()
        for k in ("gotchas", "script", "memory"):
            t('"%s":' % k in src, "工具三岔口含目标 `%s`" % k)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
