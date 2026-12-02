# -*- coding: utf-8 -*-
"""
memory_io.py CLI 冒烟测试（v1.7 三表 schema）
覆盖：init / mindex 幂等 / mfind 命中+空结果缺口 / mhit / gap+gap-fill / skill / session_brief
运行: python tests/test_memory_cli.py   (全部通过输出 ALL PASS)
"""
import os, sys, sqlite3, tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from memory import memory_io

PASS, FAIL = 0, 0

def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")

def rows(db, sql, args=()):
    con = sqlite3.connect(db)
    r = con.execute(sql, args).fetchall()
    con.close()
    return r

def main():
    db = os.path.join(tempfile.mkdtemp(), "t.db")
    rc = memory_io.main(["--status", "--db", db])  # status 只报告不建库（设计如此）
    check("status 运行(不建库)", rc == 0 and not os.path.exists(db))

    # mindex 登记 + 幂等更新（首次写入触发建库）
    memory_io.main(["mindex", "--db", db, "--clause", "10.5.1", "--spec", "GBT50500-2024",
                    "--spec-name", "计价标准", "--stage", "结算", "--keywords", "质保金,3%",
                    "--card", "references/mandatory/GBT50500-2024-10.5.1.md", "--level", "🔴"])
    tables = [r[0] for r in rows(db, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    check("首次写入建库且仅三张表", sorted(tables) == ["gap_log", "mandatory_index", "skill_usage"], str(tables))
    memory_io.main(["mindex", "--db", db, "--clause", "10.5.1", "--spec", "GBT50500-2024",
                    "--keywords", "质保金,3%,保函"])  # 同 spec+clause 应 UPDATE
    n = rows(db, "SELECT COUNT(*) FROM mandatory_index")[0][0]
    check("mindex 幂等(同码不重复)", n == 1, f"n={n}")
    kw = rows(db, "SELECT keywords FROM mandatory_index")[0][0]
    check("mindex 幂等(字段被更新)", kw == "质保金,3%,保函", kw)

    # mfind 命中 / stage 并集全过程
    memory_io.main(["mindex", "--db", db, "--clause", "3.3.1", "--spec", "GBT50500-2024",
                    "--stage", "全过程", "--keywords", "无限风险"])
    r = memory_io.query_mandatory(db_path=db, keyword="质保金", stage="结算")
    check("mfind 关键词命中", len(r) == 1 and r[0]["clause_no"] == "10.5.1" if isinstance(r[0], dict) else len(r) == 1)
    r2 = memory_io.query_mandatory(db_path=db, stage="结算")
    stages = [x["stage"] if isinstance(x, dict) else x[4] for x in r2]
    check("mfind stage 并集全过程", any("全过程" in s for s in stages), str(stages))

    # mfind 空结果 -> return 1
    rc = memory_io.main(["mfind", "--db", db, "--keyword", "不存在的关键词xyz"])
    check("mfind 空结果报缺口(return 1)", rc == 1, f"rc={rc}")

    # mhit 记命中
    memory_io.main(["mhit", "--db", db, "--spec", "GBT50500-2024", "--clause", "10.5.1"])
    memory_io.main(["mhit", "--db", db, "--spec", "GBT50500-2024", "--clause", "10.5.1"])
    hit = rows(db, "SELECT hit_count FROM mandatory_index WHERE clause_no='10.5.1'")[0][0]
    check("mhit 累计命中", hit == 2, f"hit={hit}")

    # gap + gap-fill
    memory_io.main(["gap", "--db", db, "--task", "组价", "--asset-type", "判定卡", "--item", "缺市政册强条卡"])
    gid = rows(db, "SELECT id FROM gap_log")[0][0]
    memory_io.main(["gap-fill", "--db", db, "--id", str(gid), "--resolution", "已补"])
    filled = rows(db, "SELECT filled_at, resolution FROM gap_log WHERE id=?", (gid,))[0]
    check("gap-fill 闭环", filled[0] is not None and filled[1] == "已补", str(filled))

    # skill
    memory_io.main(["skill", "--db", db, "--name", "js2014-install-pricing", "--scenario", "组价", "--outcome", "ok"])
    check("skill 记录", rows(db, "SELECT COUNT(*) FROM skill_usage")[0][0] == 1)

    # session_brief 不报错且含关键信息
    rc = memory_io.main(["--db", db])
    check("session_brief 运行", rc == 0)

    print(f"\nPASS={PASS} FAIL={FAIL}")
    print("ALL PASS" if FAIL == 0 else "HAS FAILURES")
    return 0 if FAIL == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
