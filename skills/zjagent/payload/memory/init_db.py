#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 记忆库初始化（v1.7 索引层定位）

【v1.7 重大变更 · 记忆库从"个人资产库"改为"强条索引+运行辅助"】
  v2.0 改造方案用户亲定三原则：普适性最高准则 / 个人资产归用户自建 /
  强制性条文转成可执行逻辑（条文→逻辑，模型按规则走）。
  强条知识本体在 references/mandatory/ 判定卡里（思想层），
  本库只是索引层：条款号↔判定卡映射 + 命中日志 + 出处溯源。
  旧 10 张个人资产表（quota_items/material_prices/feature_rules/fee_templates/
  case_lib/spec_docs/project_entities/local_rules/user_profile/workflow_memory）
  全部删除 —— 个人数字资产由智能体指导用户自行搭建、归用户所有，不进本库。

  保留 2 张运行辅助表：gap_log（缺口记录）/ skill_usage（使用统计）。
  新增 1 张：mandatory_index（强条索引，随包分发的判定卡目录）。

【v1.5.0 变更 · 记忆库外置】
  库位置从 <技能目录>/memory/ 迁到 ~/.workbuddy/cost_agent/memory.db。
  原因：技能升级时分发包会覆盖整个技能目录，库放在目录内 = 每次升级记忆清零。
  旧库首次运行时自动迁移（有数据才搬，两边都有数据则报 ❓ 不静默合并）。

用法：
    python init_db.py [--db PATH] [--status] [--migrate-v17]
默认库：~/.workbuddy/cost_agent/memory.db
        （可用环境变量 COST_AGENT_DB 覆盖）
"""
import argparse
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS mandatory_index (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    clause_no TEXT,        -- 条款号，如 3.1.4
    spec_code TEXT,        -- 规范号，如 GB/T 50500-2024
    spec_name TEXT,        -- 规范名
    profession TEXT,       -- 专业：通用/房建/安装/市政/园林…
    stage TEXT,            -- 阶段：估算/概算/预算(招投标)/施工/结算/决算/全过程
    keywords TEXT,         -- 检索关键词（空格分隔）
    card_path TEXT,        -- 判定卡相对路径 references/mandatory/xxx.md
    level TEXT,            -- 违规级别：🔴 停止 / ⚠️ 警告
    source TEXT,           -- 出处说明
    hit_count INTEGER DEFAULT 0,   -- 路由命中次数（哪些规则真被用过）
    last_hit_at TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS gap_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT, asset_type TEXT, missing_item TEXT,
    prompted_at TEXT, filled_at TEXT, resolution TEXT
);
CREATE TABLE IF NOT EXISTS skill_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT, scenario TEXT, outcome TEXT, created_at TEXT
);
"""

# v1.7 删除的个人资产表（个人数字资产归用户自建，不进本库）
LEGACY_TABLES_V17 = (
    "quota_items", "material_prices", "feature_rules", "fee_templates",
    "case_lib", "spec_docs", "project_entities", "local_rules",
    "user_profile", "workflow_memory",
)


# ---------- 库位置（v1.5.0 外置）----------
DB_ENV = "COST_AGENT_DB"          # 显式覆盖优先级最高
DB_DIRNAME = "cost_agent"          # ~/.workbuddy/cost_agent/
DB_FILENAME = "memory.db"
LEGACY_FILENAME = "cost_agent_assets.db"   # 旧库名，仅为迁移保留


def default_db_path():
    """记忆库位置：~/.workbuddy/cost_agent/memory.db

    不放技能目录内 —— 技能升级会覆盖整个目录，放里面等于每次升级记忆清零。
    取路径顺序：环境变量 COST_AGENT_DB > ~/.workbuddy/cost_agent/memory.db
               > 回退 ~/cost_agent/memory.db（无 HOME 时）
    """
    env = os.environ.get(DB_ENV)
    if env:
        return os.path.abspath(os.path.expanduser(env))
    home = os.path.expanduser("~")
    base = os.path.join(home, ".workbuddy") if os.path.isdir(os.path.join(home, ".workbuddy")) else home
    return os.path.join(base, DB_DIRNAME, DB_FILENAME)


def legacy_db_path():
    """旧库位置（技能目录内，升级会被覆盖）"""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, LEGACY_FILENAME)


UNKNOWN = -1   # 条数无法判定（库存在但读不了）；绝不能当 0 处理


def _row_total(path):
    """统计库内所有业务表行数总和。

    返回值三态 —— 严禁把"无法判定"当"确定为空"：
      库不存在        -> None
      库存在但读不了  -> UNKNOWN(-1)   调用方必须停下，不能当成 0 继续 move，
                                       否则会用旧库覆盖一个读不出来的新库
      正常            -> int
    """
    if not os.path.exists(path):
        return None
    try:
        # 注意：Windows 中文路径不能用 file: URI 百分号编码，直接传字符串
        con = sqlite3.connect(str(path))
        con.execute("PRAGMA query_only = ON")
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        total = 0
        for t in names:
            total += con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        con.close()
        return total
    except sqlite3.Error:
        return UNKNOWN


def migrate_legacy_db(db_path=None, verbose=True):
    """把旧库（技能目录内）迁到新位置。返回状态串。

    规则（三铁律 · 拿不准就停）：
      旧库有数据 + 新库不存在      → 搬移，报 ✅
      旧库有数据 + 新库也有数据    → ❓ 待确认，绝不静默合并
      旧库为空/不存在              → 不动
    """
    db_path = db_path or default_db_path()
    old = legacy_db_path()
    if os.path.abspath(old) == os.path.abspath(db_path):
        return "same"

    n_old = _row_total(old)
    n_new = _row_total(db_path)

    # 拿不到条数就绝不动手：此刻无法判断该不该覆盖，停下等人看
    if n_old == UNKNOWN or n_new == UNKNOWN:
        if verbose:
            bad = old if n_old == UNKNOWN else db_path
            print("❓ 待确认：记忆库读不出来，条数无法判定，已停止迁移（不会覆盖任何文件）")
            print("   问题文件: %s" % bad)
            print("   建议：确认该文件是否损坏；确认前不要手工移动或删除")
        return "unknown"

    if not n_old:
        return "no-legacy"
    if n_new:
        if verbose:
            print("❓ 待确认：检测到两处记忆库都有数据，本脚本不会自动合并，请人工确认后再处理")
            print("   旧库（技能目录内，升级会被覆盖）: %s  (%d 条)" % (old, n_old))
            print("   新库（外置，推荐）              : %s  (%d 条)" % (db_path, n_new))
            print("   建议：确认新库内容后，手动把旧库数据补录或删除旧库文件")
        return "conflict"

    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    import shutil
    shutil.move(old, db_path)
    if verbose:
        print("✅ 记忆库已迁移（升级不再清零）")
        print("   从: %s" % old)
        print("   到: %s  (%d 条记录已保留)" % (db_path, n_old))
    return "migrated"


def init_db(db_path=None):
    db_path = db_path or default_db_path()
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    con.commit()
    con.close()
    return db_path


def migrate_to_v17(db_path=None, verbose=True):
    """v1.7 迁移：删 10 张个人资产表，建 mandatory_index。

    规则（三铁律 · 拿不准就停）：
      旧表有数据  → ❓ 待确认，打印各表条数，绝不静默删（个人资产归用户，先导出再删）
      旧表全为空  → 备份库文件后删表，报 ✅
      无旧表      → 只建新表（幂等，重跑安全）
    返回状态串：migrated / already / conflict / no-db
    """
    import shutil
    db_path = db_path or default_db_path()
    if not os.path.exists(db_path):
        init_db(db_path)
        return "no-db"

    con = sqlite3.connect(db_path)
    names = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    legacy = [t for t in LEGACY_TABLES_V17 if t in names]
    if not legacy:
        con.executescript(SCHEMA)
        con.commit()
        con.close()
        return "already"

    # 有数据的旧表 → 停下报数，绝不静默删（资产归用户，删前必须人看见）
    nonempty = {}
    for t in legacy:
        n = con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        if n:
            nonempty[t] = n
    if nonempty:
        con.close()
        if verbose:
            print("❓ 待确认：以下个人资产表有数据，本脚本不会自动删除")
            for t, n in sorted(nonempty.items()):
                print("   %s: %d 条" % (t, n))
            print("   个人数字资产归您所有 —— 请先导出备份，再手工删表或清空后重跑本迁移")
        return "conflict"

    # 全空：先备份库文件，再删旧表建新表
    bak = db_path + ".bak-v17"
    if not os.path.exists(bak):
        con.close()
        shutil.copy2(db_path, bak)
        con = sqlite3.connect(db_path)
    for t in legacy:
        con.execute("DROP TABLE IF EXISTS %s" % t)
    con.executescript(SCHEMA)
    con.commit()
    con.close()
    if verbose:
        print("✅ v1.7 迁移完成：删除 %d 张个人资产表（均空表），新建 mandatory_index" % len(legacy))
        print("   备份: %s" % bak)
        print("   被删表: %s" % ", ".join(legacy))
    return "migrated"


def db_status(db_path=None):
    """体检：库位置 + 各表条数，供人工确认记忆是否真的落下来了。"""
    db_path = db_path or default_db_path()
    lines = ["记忆库位置: %s" % db_path,
             "存在: %s" % ("是" if os.path.exists(db_path) else "否（首次使用时自动建）")]
    if os.path.exists(db_path):
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        total = 0
        for t in names:
            n = con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
            total += n
            lines.append("  %s %s %d" % ("✅" if n else "⬜", t, n))
        lines.append("合计 %d 条" % total)
        con.close()
    old = legacy_db_path()
    if os.path.exists(old):
        lines.append("⚠️ 技能目录内仍存在旧库: %s（升级会被覆盖，确认无数据后可删）" % old)
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="初始化造价师智能体框架记忆库（v1.5.0 起外置 / v1.7 索引层）")
    ap.add_argument("--db", default=None, help="数据库路径，默认 ~/.workbuddy/cost_agent/memory.db")
    ap.add_argument("--status", action="store_true", help="只查看库位置与各表条数")
    ap.add_argument("--migrate-v17", action="store_true",
                    help="执行 v1.7 迁移：删 10 张个人资产表，建 mandatory_index")
    args = ap.parse_args()

    if args.status:
        print(db_status(args.db))
    elif args.migrate_v17:
        st = migrate_to_v17(args.db)
        if st == "conflict":
            raise SystemExit(1)
        print("迁移状态:", st)
    else:
        if not args.db:
            st = migrate_legacy_db()
            if st == "conflict":
                raise SystemExit(1)
        p = init_db(args.db)
        print("建库完成:", p)
