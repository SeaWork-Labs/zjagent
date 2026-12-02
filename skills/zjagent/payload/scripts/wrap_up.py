#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 收尾固化 wrap_up（v1.13.0 / A3 + A4）

【为什么需要它 —— 这是被实测数据逼出来的一个脚本】
v1.12.0 实测：`mandatory_index` 有 53 条，而 `gap_log` = **0 条**、`skill_usage` = **0 条**。
不是函数没写，是**没人调用**：SKILL.md 第 7 步写的是"收尾固化：用户确认的才长期固化"——
一道依赖人确认的软门 + 没有触发器 = 永远不写。四个版本下来，记忆库一行运行数据都没有。

业界经验（Loop Engineering）：**没有观察器的循环只能瞎转**。
记忆库就是本框架的观察器，它必须是**自动的**，不能靠"记得去记"。

【两类写入，走两条路（关键区分）】
  · 运行记录（--used / --gap）→ **立即落库**，不问、不等确认。
    理由：这些是"发生了什么事"的事实流水，写错也不影响全局，不写则观察器永远瞎。
  · 纠错沉淀（--correction）→ **默认写草稿**，确认后才合入正文。
    理由：它会改动 SKILL.md / 断言脚本 / 记忆库，属**全局规则变更**，
    自动改自己的全局规则 = 无人复核的静默漂移，比不写更危险。

【A4 纠错沉淀三岔口】
用户纠正了一条内容，必须当场判定它归哪一类（写错地方等于没写）：
  gotchas → SKILL.md「易错点（Gotchas）」——反常识事实（通用模型会猜错的那种）
  script  → scripts/ 断言脚本 + 判定卡 —— 可判定规则（能被代码检出来）
  memory  → MEMORY.md —— 口径与偏好（不是对错，是用户的习惯选择）

【幂等】
同一条 --used / --gap 重复跑不会重复落库（按内容查重后跳过），
因为收尾动作经常被重复触发，重复写会把数据流水冲成噪声。

用法：
  PY memory/memory_io.py            # （对比）记忆库盘点
  PY scripts/wrap_up.py --session "组价-诺力精装" \\
      --used "js2014-install-pricing@成功" \\
      --used "card:GBT50500-2024-8.9.2" \\
      --gap "主材价库:石材蜂窝铝板无价" \\
      --correction "镀锌钢管必须按册定价@script"
  PY scripts/wrap_up.py --status            # 看草稿区里还没合入的纠错
  PY scripts/wrap_up.py --commit            # 确认后标记合入
退出码：0 成功 / 1 参数或校验失败（**失败一定打印原因，绝不静默**）
"""
import argparse
import datetime
import json
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(_HERE)
for p in (os.path.join(BASE, "memory"), _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import memory_io as M  # noqa: E402

TARGETS = {
    "gotchas": "SKILL.md「易错点（Gotchas）」节（反常识事实）",
    "script": "scripts/ 断言脚本 + references/mandatory/ 判定卡（可判定规则）",
    "memory": "MEMORY.md（口径与偏好）",
}
DRAFT_NAME = "wrap_up_draft.jsonl"


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def draft_path(db_path=None):
    """草稿区跟着库走，但**不进库**——SKILL.md 写明记忆库只有三表，
    草稿是"未确认的内容改动"，性质不同于运行流水，塞进库会破坏三表约定。"""
    env = os.environ.get("COST_AGENT_WRAPUP")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    d = os.path.dirname(os.path.abspath(db_path or M.default_db_path()))
    return os.path.join(d, DRAFT_NAME)


# ---------- 运行记录：立即落库（幂等）----------
def _skill_exists(db_path, name, scenario, outcome):
    con = M._con(db_path)
    try:
        return con.execute(
            "SELECT id FROM skill_usage WHERE IFNULL(skill_name,'')=? AND IFNULL(scenario,'')=? AND IFNULL(outcome,'')=?",
            (name, scenario, outcome)).fetchone() is not None
    finally:
        con.close()


def _gap_exists(db_path, task, asset_type, item):
    con = M._con(db_path)
    try:
        return con.execute(
            "SELECT id FROM gap_log WHERE IFNULL(task,'')=? AND IFNULL(asset_type,'')=? AND IFNULL(missing_item,'')=?",
            (task, asset_type, item)).fetchone() is not None
    finally:
        con.close()


def parse_used(raw):
    """`名称@结果`（结果可省，默认「已应用」）"""
    raw = (raw or "").strip()
    if not raw:
        return None, None
    if "@" in raw:
        name, outcome = raw.rsplit("@", 1)
    else:
        name, outcome = raw, "已应用"
    name, outcome = name.strip(), (outcome.strip() or "已应用")
    return (name, outcome) if name else (None, None)


def parse_gap(raw):
    """`资产类型:缺什么`（分隔符可省，默认 未分类）"""
    raw = (raw or "").strip()
    if not raw:
        return None, None
    for sep in (":", "："):
        if sep in raw:
            a, b = raw.split(sep, 1)
            return (a.strip() or "未分类"), b.strip()
    return "未分类", raw


def parse_correction(raw):
    """`内容@gotchas|script|memory` —— 三岔口强制显式指定，缺一项即报错"""
    raw = (raw or "").strip()
    if not raw:
        return None, None, "空内容"
    if "@" not in raw:
        return None, None, "缺 `@目标`（必须显式指定 gotchas / script / memory，写错地方等于没写）"
    content, target = raw.rsplit("@", 1)
    content, target = content.strip(), target.strip().lower()
    if not content:
        return None, None, "`@` 前内容为空"
    if target not in TARGETS:
        return None, None, "目标 `%s` 不合法（只能 gotchas / script / memory）" % target
    return content, target, ""


# ---------- 纠错沉淀：草稿区 ----------
def load_drafts(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            try:
                out.append(json.loads(ln))
            except Exception:
                # 坏行不能静默丢：留着并计数，由 --status 报出来
                out.append({"status": "broken", "raw": ln})
    return out


def draft_exists(drafts, session, content, target):
    return any(d.get("status") == "draft" and d.get("session") == session
               and d.get("content") == content and d.get("target") == target
               for d in drafts)


def append_drafts(path, records):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def rewrite_drafts(path, drafts):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for d in drafts:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


# ---------- 主流程 ----------
def wrap_up(session=None, used=(), gaps=(), corrections=(), db_path=None,
            commit=False, status=False, as_json=False):
    db_path = db_path or M.default_db_path()
    dp = draft_path(db_path)
    result = {"session": session, "db": db_path, "draft_file": dp,
              "skills_written": [], "skills_skipped": [], "gaps_written": [],
              "gaps_skipped": [], "corrections_drafted": [],
              "corrections_skipped": [], "errors": [], "key": ""}

    if status:
        drafts = load_drafts(dp)
        pend = [d for d in drafts if d.get("status") == "draft"]
        broken = [d for d in drafts if d.get("status") == "broken"]
        result["pending"] = len(pend)
        result["broken"] = len(broken)
        result["pending_items"] = pend
        result["key"] = "pending"
        if as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        print("【纠错沉淀草稿区】%s" % dp)
        if not pend:
            print("  ⬜ 无待合入草稿（草稿为空 ≠ 无纠错，也可能是收尾没跑）")
        for d in pend:
            print("  ⏳ [%s] %s → %s" % (d.get("target"), d.get("content"), d.get("session")))
            print("     合入目标：%s" % TARGETS.get(d.get("target"), "?"))
        if broken:
            print("  ⚠️ 有 %d 行草稿无法解析，请人工查看该文件" % len(broken))
        return 0

    if commit:
        drafts = load_drafts(dp)
        pend = [d for d in drafts if d.get("status") == "draft"
                and (not session or d.get("session") == session)]
        for d in pend:
            d["status"] = "committed"
            d["committed_at"] = now()
        if pend:
            rewrite_drafts(dp, drafts)
        result["committed"] = len(pend)
        result["committed_items"] = [{"target": d.get("target"), "content": d.get("content"),
                                      "file": TARGETS.get(d.get("target"), "?")} for d in pend]
        result["key"] = "committed"
        if as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if not pend:
            print("⚠️ 无待合入草稿（--session 过滤为 %s）；未做任何改动" % (session or "全部"))
            return 0
        print("✅ 已标记 %d 条纠错为已合入，请按下列目标文件实际落地：" % len(pend))
        for d in pend:
            print("  · [%s] %s" % (d.get("target"), d.get("content")))
            print("      → %s" % TARGETS.get(d.get("target"), "?"))
        print("  说明：本脚本只标记状态，**不自动改 SKILL.md / 记忆库**——")
        print("        全局规则变更必须人看到 diff 再落，自动改 = 静默漂移。")
        return 0

    # --- 正常收尾：运行记录立即落库 ---
    if not session:
        result["errors"].append("缺 --session（不知道这是哪次任务，数据无法归档）")
    for raw in used:
        name, outcome = parse_used(raw)
        if not name:
            result["errors"].append("--used 为空或格式错误：%r" % raw)
            continue
        if _skill_exists(db_path, name, session, outcome):
            result["skills_skipped"].append(name)
            continue
        try:
            M.log_skill_usage(db_path=db_path, skill_name=name, scenario=session, outcome=outcome)
        except Exception as e:
            result["errors"].append("写 skill_usage 失败(%s: %s)" % (type(e).__name__, e))
            continue
        result["skills_written"].append({"name": name, "outcome": outcome})

    for raw in gaps:
        atype, item = parse_gap(raw)
        if not item:
            result["errors"].append("--gap 为空或格式错误：%r" % raw)
            continue
        if _gap_exists(db_path, session, atype, item):
            result["gaps_skipped"].append(item)
            continue
        try:
            M.log_gap(db_path=db_path, task=session, asset_type=atype, missing_item=item)
        except Exception as e:
            result["errors"].append("写 gap_log 失败(%s: %s)" % (type(e).__name__, e))
            continue
        result["gaps_written"].append({"asset_type": atype, "missing_item": item})

    drafts = load_drafts(dp)
    new_records = []
    for raw in corrections:
        content, target, err = parse_correction(raw)
        if err:
            result["errors"].append("--correction %r：%s" % (raw, err))
            continue
        if draft_exists(drafts, session, content, target):
            result["corrections_skipped"].append(content)
            continue
        rec = {"session": session, "content": content, "target": target,
               "status": "draft", "created_at": now()}
        new_records.append(rec)
        drafts.append(rec)
        result["corrections_drafted"].append(rec)
    if new_records:
        try:
            append_drafts(dp, new_records)
        except Exception as e:
            result["errors"].append("写草稿失败(%s: %s)" % (type(e).__name__, e))
            result["corrections_drafted"] = []

    result["key"] = "wrap_up"
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["errors"] else 0

    print("=" * 68)
    print("收尾固化 wrap_up  |  任务：%s" % (session or "(未提供)"))
    print("=" * 68)
    print("记忆库：%s" % db_path)
    for k, label in (("skills_written", "技能/卡应用"), ("skills_skipped", "技能(已存在·跳过)"),
                     ("gaps_written", "缺口"), ("gaps_skipped", "缺口(已存在·跳过)"),
                     ("corrections_drafted", "纠错草稿"), ("corrections_skipped", "纠错(已存在·跳过)")):
        v = result[k]
        print("  %-16s %d %s" % (label, len(v), ("→ " + json.dumps(v, ensure_ascii=False)) if v else ""))

    # 回读验证：写没写进去，必须看得见（不是看退出码）
    try:
        con = M._con(db_path)
        n_sk = con.execute("SELECT COUNT(*) FROM skill_usage").fetchone()[0]
        n_gp = con.execute("SELECT COUNT(*) FROM gap_log").fetchone()[0]
        con.close()
        print("  表内实况        skill_usage=%d 条，gap_log=%d 条" % (n_sk, n_gp))
    except Exception as e:
        result["errors"].append("回读失败(%s: %s)" % (type(e).__name__, e))

    if result["corrections_drafted"]:
        print("  草稿区          %s" % dp)
        print("                  确认无误后跑 --commit 标记合入（本脚本不自动改正文）")

    if result["errors"]:
        print("\n❌ 存在 %d 处问题（未静默吞掉）：" % len(result["errors"]))
        for e in result["errors"]:
            print("   - %s" % e)
        return 1
    if not (used or gaps or corrections):
        print("\n⚠️ 本次未传入任何 --used/--gap/--correction，只做了盘点，没有数据落库。")
    print("✅ 收尾固化完成")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="收尾固化：运行记录立即落库，纠错沉淀进草稿区",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", default=None, help="本次任务名（缺省则报错，数据无法归档）")
    ap.add_argument("--used", action="append", default=[],
                    help="用过的卡/技能，可重复；格式 名称@结果")
    ap.add_argument("--gap", action="append", default=[],
                    help="发现的缺口，可重复；格式 资产类型:缺什么")
    ap.add_argument("--correction", action="append", default=[],
                    help="纠错沉淀，可重复；格式 内容@gotchas|script|memory")
    ap.add_argument("--db", default=None, help="指定库（默认外置库）")
    ap.add_argument("--status", action="store_true", help="只看草稿区待合入项")
    ap.add_argument("--commit", action="store_true", help="标记草稿为已合入（不自动改正文）")
    ap.add_argument("--json", dest="as_json", action="store_true", help="机器可读回执")
    a = ap.parse_args(argv)
    try:
        return wrap_up(session=a.session, used=a.used, gaps=a.gap,
                       corrections=a.correction, db_path=a.db,
                       commit=a.commit, status=a.status, as_json=a.as_json)
    except Exception as e:
        # 失败必须看得见原因 —— 收尾静默失败 = 记忆库永远是 0 条（这正是 v1.13 要修的根因）
        sys.stderr.write("❌ wrap_up 执行失败(%s: %s)\n" % (type(e).__name__, e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
