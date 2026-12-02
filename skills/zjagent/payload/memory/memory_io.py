#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 记忆库读写（v1.7 索引层定位）

【v1.7 重大变更】
  记忆库从"个人资产库"改为"强条索引 + 运行辅助"：
  - mandatory_index：强条索引（条款号↔判定卡映射/命中日志/出处溯源）
    强条知识本体在 references/mandatory/ 判定卡里（思想层），本表只是目录。
  - gap_log / skill_usage：运行辅助（保留）
  旧 10 张个人资产表已删除 —— 个人数字资产归用户自建，不进本库。

所有函数接收 db_path（默认同 init_db 默认路径），agent 按需在以下时机调用：
  - 会话开始：session_brief() 盘点强条索引 + 缺口台账 + 技能应用
  - 缺口出现：**已自动落库**（v1.15.2 / F9-1，见 memory/gap_auto.py）——
    检索落空时由工具就地记录，agent **不需要**再记得手动跑 gap 命令；
    log_gap() 只在需要手工补记时用。
  - 判定卡命中：record_hit()
  - 索引维护：add_mandatory_index()（通常由构建/转译流程批量调用）
"""
import os
import sys
import sqlite3
import datetime

# 路径解析统一复用 init_db，避免两处逻辑漂移
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
try:
    from init_db import default_db_path, init_db, migrate_legacy_db, db_status  # noqa: F401
except Exception:  # 兜底：init_db 缺失时仍能独立运行
    def default_db_path():
        """记忆库位置：~/.workbuddy/cost_agent/memory.db（不放技能目录内，升级不清零）"""
        env = os.environ.get("COST_AGENT_DB")
        if env:
            return os.path.abspath(os.path.expanduser(env))
        home = os.path.expanduser("~")
        base = os.path.join(home, ".workbuddy") if os.path.isdir(os.path.join(home, ".workbuddy")) else home
        return os.path.join(base, "cost_agent", "memory.db")

    def init_db(db_path=None):
        raise RuntimeError("init_db.py 缺失，无法建库：%s" % os.path.join(_HERE, "init_db.py"))

    # 兜底必须覆盖全部导入名 —— 少定义一个，调用处就 NameError，
    # 再被下面的 except 吞掉，迁移就静默失效（看着写了自动迁移，实际一步没走）
    def migrate_legacy_db(db_path=None, verbose=True):
        if verbose:
            print("❓ 待确认：init_db.py 缺失，无法执行记忆库迁移，已停止")
        return "unknown"

    def db_status(db_path=None):
        return "❓ 待确认：init_db.py 缺失，无法读取记忆库状态"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def _con(db_path=None):
    db_path = db_path or default_db_path()
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    # 迁移判定只看"库里有没有数据"，不看"文件在不在"（v1.5.0 审计修复）
    try:
        state = migrate_legacy_db(db_path, verbose=False)
    except Exception as e:
        # 迁移失败绝不能静默：静默 = 用户以为搬了，实际一步没走
        sys.stderr.write("⚠️ 记忆库迁移未执行(%s: %s)，请手动跑 `init_db.py migrate` 确认\n"
                         % (type(e).__name__, e))
        state = "error"
    if state == "conflict":
        # 两库都有数据：必须让人看见，绝不能静默跳过（内部会打印两条库的位置与条数）
        migrate_legacy_db(db_path, verbose=True)

    # 不能只看文件在不在：被别的工具 connect 过的空壳库（0 字节/无表）
    # 会跳过建表，之后所有写入报 no such table —— 必须按"表在不在"判定
    con = sqlite3.connect(db_path)
    have = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='mandatory_index'"
    ).fetchone()
    if not have:
        con.close()
        init_db(db_path)
        con = sqlite3.connect(db_path)
    return con


# ---------- 强条索引（v1.7 新增）----------
def add_mandatory_index(db_path=None, clause_no=None, spec_code=None, spec_name=None,
                        profession=None, stage=None, keywords=None, card_path=None,
                        level=None, source=None):
    """登记一条强条索引。幂等：同 (spec_code, clause_no) 已存在则更新，不重复插。"""
    con = _con(db_path)
    row = con.execute(
        "SELECT id FROM mandatory_index WHERE spec_code=? AND clause_no=?",
        (spec_code, clause_no)).fetchone()
    if row:
        con.execute(
            """UPDATE mandatory_index SET spec_name=?, profession=?, stage=?, keywords=?,
               card_path=?, level=?, source=? WHERE id=?""",
            (spec_name, profession, stage, keywords, card_path, level, source, row[0]))
    else:
        con.execute(
            """INSERT INTO mandatory_index
               (clause_no, spec_code, spec_name, profession, stage, keywords,
                card_path, level, source, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (clause_no, spec_code, spec_name, profession, stage, keywords,
             card_path, level, source, _now()))
    con.commit()
    con.close()


def _query_like(db_path, keyword, stage, profession, spec_code, limit, kw_only=False):
    """单次 LIKE 检索。

    kw_only=False（默认）：keywords / spec_name / clause_no 三字段——用于整串检索，
        用户直接搜规范名或条款号时也要能命中。
    kw_only=True：只查 keywords——用于降级子串召回。
        原因：规范名含大量通用词（"工程量""清单""质量""施工"），子串阶段若把
        spec_name 纳入，一个 2 字子串就能把整本规范的卡全部召回，噪声淹没结果。
    """
    con = _con(db_path)
    con.row_factory = sqlite3.Row
    sql = "SELECT * FROM mandatory_index WHERE 1=1"
    args = []
    if keyword:
        kw = "%" + keyword + "%"
        if kw_only:
            sql += " AND keywords LIKE ?"
            args.append(kw)
        else:
            sql += " AND (keywords LIKE ? OR spec_name LIKE ? OR clause_no LIKE ?)"
            args += [kw, kw, kw]
    if stage:
        sql += " AND (stage=? OR stage='全过程')"
        args.append(stage)
    if profession:
        sql += " AND (profession=? OR profession='通用')"
        args.append(profession)
    if spec_code:
        sql += " AND spec_code=?"
        args.append(spec_code)
    sql += " ORDER BY id LIMIT ?"
    args.append(limit)
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


# 降级召回时的最小片段长度（中文 2 字起）
_FRAG_MIN = 2


def _fallback_query(db_path, keyword, stage, profession, spec_code, limit):
    """整串未命中时的降级召回：按长度递减的连续子串逐段重试（长片段优先）。

    解决口语多词短语检索落空问题——agent 会搜"材料没报验""埋地管道覆盖前"这类
    由多个词拼成的说法，而卡 keywords 里存的是"材料进场""埋地"这样的规范词片段，
    整串匹配必然为空。宁可多召回几张卡让 agent 判断，也不能漏。
    """
    seen = {}     # id -> row
    bestlen = {}  # id -> 命中该卡的最长子串长度（用于相关性排序）
    n = len(keyword)
    for L in range(n - 1, _FRAG_MIN - 1, -1):
        for i in range(0, n - L + 1):
            frag = keyword[i:i + L]
            for r in _query_like(db_path, frag, stage, profession, spec_code,
                                 limit, kw_only=True):
                rid = r["id"]
                if rid not in seen or L > bestlen[rid]:
                    seen[rid] = r
                    bestlen[rid] = L
        if len(seen) >= limit:
            break
    # 命中子串越长说明与卡 keywords 重合度越高，排前面
    rows = sorted(seen.values(), key=lambda r: -bestlen[r["id"]])
    return rows[:limit]


def query_mandatory(db_path=None, keyword=None, stage=None, profession=None,
                    spec_code=None, limit=10):
    """按关键词/阶段/专业/规范号查强条索引。返回命中的判定卡路径清单。

    检索策略：整串 LIKE 命中则直接返回；否则降级为"长子串优先"逐段召回。

    三铁律 · 拿不准就停：一个都查不到时返回空列表并打印 🔴 缺口提示，
    调用方（agent）必须告诉用户"该场景暂无对应强条卡"，绝不能静默当成"没有约束"。
    """
    rows = _query_like(db_path, keyword, stage, profession, spec_code, limit)
    if rows or not keyword:
        return rows
    return _fallback_query(db_path, keyword, stage, profession, spec_code, limit)


def record_hit(db_path=None, index_id=None, spec_code=None, clause_no=None):
    """判定卡被命中一次：hit_count+1，记 last_hit_at。
    定位优先 index_id，其次 (spec_code, clause_no)。找不到打 ⚠️ 不静默。"""
    con = _con(db_path)
    if index_id:
        cur = con.execute(
            "UPDATE mandatory_index SET hit_count=hit_count+1, last_hit_at=? WHERE id=?",
            (_now(), index_id))
    else:
        cur = con.execute(
            "UPDATE mandatory_index SET hit_count=hit_count+1, last_hit_at=? WHERE spec_code=? AND clause_no=?",
            (_now(), spec_code, clause_no))
    con.commit()
    n = cur.rowcount
    con.close()
    if not n:
        sys.stderr.write("⚠️ record_hit 未命中：id=%s spec=%s clause=%s\n"
                         % (index_id, spec_code, clause_no))
    return n


# ---------- 缺口轨迹 ----------
def log_gap(db_path=None, task=None, asset_type=None, missing_item=None):
    """记一条缺口。**幂等**：同 (asset_type, missing_item) 若已有**未补齐**记录则跳过。

    v1.15.2（F9-1）加查重。理由：缺口改由「检索落空自动记录」后，
    用户会反复搜同一个库里没有的词，不去重的话 `gap_log` 会被同一个缺口刷满，
    台账反而看不清"到底缺几样东西"（"噪声"风险的首要处置）。

    返回 True = 本次新写入 / False = 已有未补齐记录，跳过。
    **返回值有语义，调用方必须用** —— 否则回执会显示错的记录。
    """
    con = _con(db_path)
    try:
        row = con.execute(
            "SELECT id FROM gap_log WHERE IFNULL(asset_type,'')=? AND IFNULL(missing_item,'')=?"
            " AND filled_at IS NULL", (asset_type, missing_item)).fetchone()
        if row:
            return False
        con.execute(
            "INSERT INTO gap_log (task, asset_type, missing_item, prompted_at) VALUES (?,?,?,?)",
            (task, asset_type, missing_item, _now()),
        )
        con.commit()
        return True
    finally:
        con.close()


def _note_gap(asset_type, missing_item, task=None, db_path=None):
    """落空就地记缺口（v1.15.2 / F9-1）。

    统一走 `memory/gap_auto.py` 的实现 —— 不在本文件另写一份查重/写库逻辑，
    否则"缺口怎么算重复"会随调用点漂移。
    **永不抛异常**：记缺口是旁路，不能把检索主流程带走。
    """
    try:
        if _HERE not in sys.path:
            sys.path.insert(0, _HERE)
        from gap_auto import note as _gap_note      # 延迟导入，避免顶层循环依赖
        return _gap_note(asset_type=asset_type, missing_item=missing_item,
                         task=task, db_path=db_path)
    except Exception as e:                                       # noqa: BLE001
        sys.stderr.write("⚠️ 缺口自动记录不可用（%s: %s），检索结论不受影响\n"
                         % (type(e).__name__, e))
        return "no-module"


def gap_stats(db_path=None, recent=5):
    """缺口台账统计（v1.15.2 / F9-3）。返回 dict，供盘点输出。

    与 `session_brief` 分开放：任何"缺口有多少"的判断都该回这里取数，
    不要各处自己拼 SQL —— 口径分散必然漂移。
    """
    con = _con(db_path)
    con.row_factory = sqlite3.Row
    try:
        open_n = con.execute("SELECT COUNT(*) c FROM gap_log WHERE filled_at IS NULL").fetchone()["c"]
        done_n = con.execute("SELECT COUNT(*) c FROM gap_log WHERE filled_at IS NOT NULL").fetchone()["c"]
        rows = con.execute(
            "SELECT id, asset_type, missing_item, task, prompted_at FROM gap_log"
            " WHERE filled_at IS NULL ORDER BY id DESC LIMIT ?", (recent,)).fetchall()
        return {"open": open_n, "filled": done_n,
                "recent": [dict(r) for r in rows]}
    finally:
        con.close()


def fill_gap(db_path=None, gap_id=None, missing_item=None, resolution=None):
    """标记缺口已补。返回受影响行数（**0 = 没找到可补的缺口，调用方必须告知用户**）。

    ⚠ v1.15.2 修一个**从存在起就坏的死分支**：旧版按 `missing_item` 匹配时写的是

        UPDATE gap_log SET ... WHERE missing_item=? AND filled_at IS NULL ORDER BY id DESC LIMIT 1

    —— **SQLite 的 UPDATE 不支持 ORDER BY / LIMIT**（除非编译期开了
    `SQLITE_ENABLE_UPDATE_DELETE_LIMIT`），这条一执行就
    `sqlite3.OperationalError: near "ORDER": syntax error`。
    因为 CLI 一直没暴露 `--item` 入口，**这条分支从未被真正调用过**，
    所以坏了很久也没人知道 —— 典型"写了但永远是死路"。
    v1.15.2 给 CLI 补上 `--item`（自动落库产生的缺口往往不知道 id）时才当场暴露。
    改法：用子查询定位，SQLite 通用。
    """
    con = _con(db_path)
    try:
        if gap_id:
            cur = con.execute(
                "UPDATE gap_log SET filled_at=?, resolution=? WHERE id=?",
                (_now(), resolution, gap_id))
        elif missing_item:
            cur = con.execute(
                "UPDATE gap_log SET filled_at=?, resolution=? WHERE id=("
                "SELECT id FROM gap_log WHERE missing_item=? AND filled_at IS NULL"
                " ORDER BY id DESC LIMIT 1)",
                (_now(), resolution, missing_item))
        else:
            return 0
        con.commit()
        return cur.rowcount
    finally:
        con.close()


# ---------- 技能应用记忆 ----------
def log_skill_usage(db_path=None, skill_name=None, scenario=None, outcome=None):
    con = _con(db_path)
    con.execute(
        "INSERT INTO skill_usage (skill_name, scenario, outcome, created_at) VALUES (?,?,?,?)",
        (skill_name, scenario, outcome, _now()),
    )
    con.commit()
    con.close()


# ---------- 会话开始盘点 ----------
def session_brief(db_path=None):
    db_path = db_path or default_db_path()
    con = _con(db_path)
    con.row_factory = sqlite3.Row
    lines = ["【强条索引盘点】(库位置: %s)" % db_path]
    total = con.execute("SELECT COUNT(*) c FROM mandatory_index").fetchone()["c"]
    lines.append("  mandatory_index 共 %d 条" % total)
    if total:
        for r in con.execute(
                "SELECT spec_code, COUNT(*) c FROM mandatory_index GROUP BY spec_code ORDER BY c DESC"):
            lines.append("    %s %s %d 条" % ("✅", r["spec_code"], r["c"]))
        hot = con.execute(
            "SELECT spec_code, clause_no, hit_count FROM mandatory_index WHERE hit_count>0 ORDER BY hit_count DESC LIMIT 3"
        ).fetchall()
        if hot:
            lines.append("  【高频命中】")
            for r in hot:
                lines.append("    %s %s（命中 %d 次）" % (r["spec_code"], r["clause_no"], r["hit_count"]))
    else:
        lines.append("  ⬜ 索引为空 —— 强条判定卡尚未登记，路由无法溯源")
    # 【缺口台账】v1.15.2（F9-3）：**无论有没有缺口都必须打印**。
    #   旧版只在有缺口时才打「【近期未填缺口】」，0 条时一行不见 ⇒
    #   "缺口为 0"与"这个观测项根本不存在"在输出上**不可区分**。
    #   反证：skill_usage 正因始终打印「【技能应用】0 条」，才在 v1.15.0 验收时被查出是 0；
    #   而 gap_log 连这一行都没有，**连"被发现"的机会都没有** ——
    #   一个连盘点都不显示的观测项，不可能有人去管它。
    gs = gap_stats(db_path)
    lines.append("【缺口台账】未补齐 %d 条 / 已补齐 %d 条" % (gs["open"], gs["filled"]))
    if gs["open"]:
        for r in gs["recent"]:
            lines.append("  - #%s [%s] %s" % (r["id"], r["asset_type"], r["missing_item"]))
        if gs["open"] > len(gs["recent"]):
            lines.append("  …（另有 %d 条）" % (gs["open"] - len(gs["recent"])))
        lines.append("  补齐后跑：gap-fill --id N --resolution \"已补什么\"")
    else:
        lines.append("  ✅ 无未补齐缺口（检索落空会自动入库，不必手动记）")
    su = con.execute("SELECT COUNT(*) c FROM skill_usage").fetchone()["c"]
    lines.append("【技能应用】%d 条" % su)
    used = con.execute(
        "SELECT skill_name, outcome, created_at FROM skill_usage ORDER BY id DESC LIMIT 3"
    ).fetchall()
    if used:
        for r in used:
            lines.append("  - %s [%s] @%s" % (r["skill_name"], r["outcome"], r["created_at"]))
    con.close()
    return "\n".join(lines)


USAGE = """造价师智能体框架 · 记忆库读写（v1.7 索引层）

读取（盘点/体检）：
  python memory_io.py                      会话开始盘点（强条索引 + 缺口台账 + 技能应用）
  python memory_io.py --status             库位置与各表条数

强条索引（判定卡的目录，本体在 references/mandatory/）：
  python memory_io.py mindex --clause 3.1.4 --spec "GB/T 50500-2024" --spec-name "建设工程工程量清单计价标准" \\
      --profession 通用 --stage 预算 --keywords "安全文明施工费 不可竞争" \\
      --card "references/mandatory/gbt50500-3.1.4.md" --level 🔴 --source "计价标准强条"
  python memory_io.py mfind  --keyword "安全文明施工费" [--stage 预算] [--profession 通用]
  python memory_io.py mhit   --id 3          记一次命中（或 --spec X --clause Y）

写入（运行辅助）：
  python memory_io.py gap      --task "组价" --asset-type "用户定额库" --item "未建库"
  python memory_io.py gap-fill --id 3 --resolution "已引导用户建库"     # 或 --item "未建库"
  python memory_io.py skill    --name "js2014-install-pricing" --scenario "C7风管组价" --outcome "成功"

通用参数：
  --db PATH        指定库（默认 ~/.workbuddy/cost_agent/memory.db）

说明：
  v1.7 起个人资产类写入入口（profile/case/asset/workflow）已随表删除。
  **v1.15.2 起缺口不必手动记**：检索落空（mfind / query_quota / query_kb）会就地自动入库，
  用 COST_GAP_AUTO=0 可关闭。`gap` 子命令保留给需要手工补记的场合。
  gap_log 按 (asset_type, missing_item) 对**未补齐**记录查重，重复搜索不会刷满台账。
  每次写入都会打印回执（含自增 id），便于确认数据真的落库了。
"""


def _echo_written(db_path, table, label="已写入"):
    """写入后回读最新一条并打印 —— 写没写进去必须看得见，不能只说成功"""
    con = _con(db_path)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM %s ORDER BY id DESC LIMIT 1" % table).fetchone()
    con.close()
    if row is None:
        print("⚠️ %s，但回读为空，请人工核对表 %s" % (label, table))
        return
    print("✅ %s %s" % (label, table))
    for k in row.keys():
        v = row[k]
        if v not in (None, ""):
            print("     %-16s %s" % (k, v))


def _build_parser():
    import argparse
    ap = argparse.ArgumentParser(
        description="记忆库读写（v1.7 强条索引层）",
        usage=USAGE, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="只查库位置与各表条数")
    ap.add_argument("--db", default=None, help="指定库路径（默认外置库）")
    sub = ap.add_subparsers(dest="cmd")

    def add(name, helptext):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--db", default=None, help="指定库路径（默认外置库）")
        return p

    p = add("mindex", "登记/更新一条强条索引（幂等：同规范+条款号则更新）")
    p.add_argument("--clause", dest="clause_no", required=True)
    p.add_argument("--spec", dest="spec_code", required=True)
    p.add_argument("--spec-name", dest="spec_name", default=None)
    p.add_argument("--profession", default="通用")
    p.add_argument("--stage", default="全过程")
    p.add_argument("--keywords", default=None)
    p.add_argument("--card", dest="card_path", default=None)
    p.add_argument("--level", default="🔴")
    p.add_argument("--source", default=None)

    p = add("mfind", "查强条索引（关键词/阶段/专业/规范号）")
    p.add_argument("--keyword", default=None)
    p.add_argument("--stage", default=None)
    p.add_argument("--profession", default=None)
    p.add_argument("--spec", dest="spec_code", default=None)
    p.add_argument("--limit", type=int, default=10)

    p = add("mhit", "记一次判定卡命中")
    p.add_argument("--id", dest="index_id", type=int, default=None)
    p.add_argument("--spec", dest="spec_code", default=None)
    p.add_argument("--clause", dest="clause_no", default=None)

    p = add("gap", "记一条缺口（发现缺什么就记，别攒着）")
    p.add_argument("--task", default=None)
    p.add_argument("--asset-type", dest="asset_type", default=None)
    p.add_argument("--item", dest="missing_item", default=None)

    p = add("gap-fill", "标记缺口已补（--id 精确指定；或 --item 按缺口内容匹配最近一条）")
    p.add_argument("--id", dest="gap_id", type=int, default=None)
    p.add_argument("--item", dest="missing_item", default=None,
                   help="按缺口内容标记（自动落库产生的缺口往往不知道 id）")
    p.add_argument("--resolution", default=None)

    p = add("skill", "记一次技能应用结果")
    p.add_argument("--name", dest="skill_name", default=None)
    p.add_argument("--scenario", default=None)
    p.add_argument("--outcome", default=None)
    return ap


def main(argv=None):
    ap = _build_parser()
    a = ap.parse_args(argv)

    if a.status:
        print(db_status(a.db))
        return 0
    if a.cmd is None:
        # 无子命令 = 会话开始盘点
        print(session_brief(a.db))
        return 0

    kw = {"db_path": a.db}
    if a.cmd == "mindex":
        add_mandatory_index(clause_no=a.clause_no, spec_code=a.spec_code,
                            spec_name=a.spec_name, profession=a.profession,
                            stage=a.stage, keywords=a.keywords,
                            card_path=a.card_path, level=a.level,
                            source=a.source, **kw)
        _echo_written(a.db, "mandatory_index", "索引已登记")
    elif a.cmd == "mfind":
        rows = query_mandatory(keyword=a.keyword, stage=a.stage,
                               profession=a.profession, spec_code=a.spec_code,
                               limit=a.limit, **kw)
        if not rows:
            print("🔴 缺口：未查到匹配的强条索引 —— 该场景暂无对应判定卡，")
            print("   请明示用户'本场景暂无强条卡约束'。")
            # v1.15.2（F9-1）：从"要求 agent 看到提示后再手动跑一条 gap 命令"
            #   改为**就地自动记录**。旧设计两道手（看到提示 → 再跑命令），
            #   实测连续 5 周 gap_log 仍为 0 条 —— 观察器挂在"需要养成新习惯"的位置等于没有。
            #   退出码保持 1 不变：语义上"本场景无卡约束"必须让调用方停下并明示用户，
            #   不能当成功；且 tests/test_memory_cli.py 已按 rc==1 固化。
            _note_gap("card", a.keyword or "(未给关键词)", db_path=a.db)
            return 1
        print("命中 %d 条强条索引：" % len(rows))
        for r in rows:
            print("  [%s] %s %s %s" % (r["level"], r["spec_code"], r["clause_no"], r.get("spec_name") or ""))
            print("       卡: %s | 阶段: %s | 专业: %s | 命中: %d"
                  % (r["card_path"], r["stage"], r["profession"], r["hit_count"]))
    elif a.cmd == "mhit":
        n = record_hit(index_id=a.index_id, spec_code=a.spec_code,
                       clause_no=a.clause_no, **kw)
        if n:
            print("✅ 命中已记录")
        else:
            return 1
    elif a.cmd == "gap":
        if not a.missing_item:
            print("❌ 缺 --item（缺了什么东西）"); return 1
        written = log_gap(task=a.task, asset_type=a.asset_type,
                          missing_item=a.missing_item, **kw)
        if written:
            _echo_written(a.db, "gap_log", "缺口已记录")
        else:
            # 幂等跳过时**绝不能**再跑 _echo_written —— 它会回读到**上一条**记录，
            # 于是回执显示的是一条与本次无关的缺口。"说写了其实没写"的镜像版：
            # "说这条写了，其实写的是另一条"，比不回执更糟。
            print("ℹ️ 该缺口已有未补齐记录，未重复写入"
                  "（跑 `gap-fill --item \"%s\"` 可关闭它）" % a.missing_item)
    elif a.cmd == "gap-fill":
        if not (a.gap_id or a.missing_item):
            print("❌ 缺 --id 或 --item（要标哪一条缺口）"); return 1
        n = fill_gap(gap_id=a.gap_id, missing_item=a.missing_item,
                     resolution=a.resolution, **kw)
        if not n:
            # 没标到必须说清 —— "标了"与"没标到"输出上不可区分就是静默失败
            print("⚠️ 没有找到可标记的未补齐缺口：%s"
                  "（id 不对，或它已经补过了；跑 memory_io.py 看缺口台账）"
                  % (a.gap_id if a.gap_id else a.missing_item))
            return 1
        print("✅ 缺口 %s 已标记补齐" % (a.gap_id if a.gap_id else a.missing_item))
    elif a.cmd == "skill":
        log_skill_usage(skill_name=a.skill_name, scenario=a.scenario,
                        outcome=a.outcome, **kw)
        _echo_written(a.db, "skill_usage", "技能应用已记录")
    else:
        ap.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
