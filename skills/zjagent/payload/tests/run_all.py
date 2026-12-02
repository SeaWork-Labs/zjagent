# -*- coding: utf-8 -*-
"""
全量回归总跑（一键）。

【为什么需要它】
框架历史上出现过两次"改了一处、另一处悄悄退化"：
  · A5 断言被 except:pass 吞掉，看着跑过实际没生效；
  · v1.5.0 把 SKILL.md 瘦到 110 行，后续版本又长回 201 行（+83%），无人拦。
根因都是：**验收器是散的，改完没人整套跑一遍**。
本脚本把全部套件固定成一个可复现的基线，改完必须逐套比对，
**任何一套 PASS 数下降或 FAIL 上升即视为真问题**。

用法:
    python tests/run_all.py              # 跑全部
    python tests/run_all.py --baseline   # 只打印基线数字（供人工存档）
"""
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(BASE, "tests")

# 套件名 -> (PASS 数正则, 期望 PASS 数, 说明)
SUITES = [
    ("test_p0_changes.py",        r"总计 PASS=(\d+)",   42, "P0 免责/风险分级/澄清纪律/输出规范"),
    ("test_p1_routes.py",         r"总计 PASS=(\d+)",   86, "P1 三个路由（审计/签证/文档解析）"),
    ("test_p2_routes.py",         r"总计 PASS=(\d+)",   49, "P2 两个路由（指标测算/询价辅助）"),
    ("test_batch_b1.py",          r"PASS=(\d+)",        56, "B1 机电 16 张判定卡"),
    ("test_batch_b2.py",          r"PASS=(\d+)",       101, "B2 计价应级 13 张判定卡"),
    ("test_behavior_scenarios.py", r"PASS=(\d+)",       13, "行为场景实测"),
    ("test_memory_cli.py",        r"PASS=(\d+)",        11, "记忆库 CLI 端到端"),
    ("test_gotchas.py",           r"总计 PASS=(\d+)",    24, "Gotchas 节（v1.13.0 新增，含正文编码数字级回源）"),
    ("test_budget.py",            r"总计 PASS=(\d+)",    15, "SKILL.md 体量预算哨兵（v1.13.0 新增）"),
    ("test_memory_writes.py",     r"总计 PASS=(\d+)",    15, "收尾固化自动回写（v1.13.0 新增）"),
    ("test_wrap_up.py",           r"总计 PASS=(\d+)",    26, "纠错沉淀三岔口（v1.13.0 新增）"),
    ("test_simulated_agent_use.py", r"总计 PASS=(\d+)",  47, "模拟 agent 端到端（v1.13.0 新增；v1.15.2 加 S10 落空自动落库与隔离哨兵）"),
    ("test_batch_p4b.py",         r"PASS=(\d+)",        56, "P4-B 补 5 张卡的缺失断言（含反向哨兵与覆盖率守卫）"),
    ("test_assert_effectiveness.py", r"总计 PASS=(\d+)", 53, "断言有效性三态对照（v1.15.1 新增；含防恒真/防静默元断言与退出码分层哨兵）"),
    ("test_gap_auto.py",          r"总计 PASS=(\d+)",   55, "检索落空自动落库 / 形态分流 / 缺口台账三态对照（v1.15.2 新增；含互斥性、零副作用与覆盖守卫）"),
    ("test_hallucination_cite.py", r"总计 PASS=(\d+)",   66, "高危幻觉引用拦截 + 输出顺序（v1.15.3 新增；含 L1/L2/L3 互斥、三条替代路径、原文前置结构断言）"),
]

# 无 PASS 计数、只判"是否 ALL PASS"的套件
BINARY_SUITES = [
    ("test_p3_gap.py",  "P3 缺口回归"),
    ("test_a5_unit_norm.py", "A5 单位归一"),
    ("test_build_anchors.py", "构建脚本锚点体检（死规则自动拦截）"),
]


def _run(path):
    r = subprocess.run([sys.executable, path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=BASE)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main():
    only_baseline = "--baseline" in sys.argv
    rows = []
    bad = []
    drift = []

    for name, pat, expect, desc in SUITES:
        p = os.path.join(TESTS, name)
        if not os.path.exists(p):
            rows.append((name, "-", "-", "缺失"))
            if expect is not None:
                bad.append("%s 文件缺失" % name)
            continue
        rc, out = _run(p)
        m = re.search(pat, out)
        got = m.group(1) if m else "-"
        fail_n = re.search(r"FAIL=(\d+)", out)
        fail_n = int(fail_n.group(1)) if fail_n else 0
        status = "OK"
        if rc != 0 or fail_n:
            status = "FAIL"
            bad.append("%s FAIL=%d" % (name, fail_n))
        elif expect is not None and got != str(expect):
            # ⚠ 2026-09-17：本分支原只把 status 改成"变化(...)"，既不记 bad 也不影响
            #   返回码，末尾照样打印「与基线一致」—— 而本文件开头写着「任何一套 PASS
            #   数下降即视为真问题」。声明与执行不一致 ⇒ 漏项/被静默跳过的断言无人拦。
            #   现在区分方向：**下降 = 退化（进 bad、退出码 1）**；上升 = 待确认漂移。
            try:
                gi, ei = int(got), int(expect)
            except ValueError:
                gi = ei = None
            if gi is not None and gi < ei:
                status = "退化(%s→%s)" % (expect, got)
                bad.append("%s PASS 数下降 %s→%s —— 疑似漏项或断言被静默跳过，须逐项定位"
                           % (name, expect, got))
            else:
                status = "待更新基线(%s→%s)" % (expect, got)
                drift.append("%s %s→%s" % (name, expect, got))
        rows.append((name, got, expect if expect is not None else "-", status))
        _ = desc

    for name, desc in BINARY_SUITES:
        p = os.path.join(TESTS, name)
        if not os.path.exists(p):
            rows.append((name, "-", "ALL PASS", "缺失"))
            bad.append("%s 文件缺失" % name)
            continue
        rc, out = _run(p)
        ok = (rc == 0) and ("ALL PASS" in out)
        if not ok:
            bad.append("%s 未 ALL PASS" % name)
        rows.append((name, "ALL" if ok else "NO", "ALL PASS", "OK" if ok else "FAIL"))
        _ = desc

    # 断言层自测
    ap = os.path.join(BASE, "scripts", "assertions.py")
    if os.path.exists(ap):
        rc, out = _run(ap)
        m = re.search(r"fails=(\d+)", out)
        f = m.group(1) if m else "-"
        ok = (rc == 0) and (f == "0")
        if not ok:
            bad.append("assertions.py 自测 fails=%s" % f)
        rows.append(("scripts/assertions.py", "fails=" + f, "fails=0", "OK" if ok else "FAIL"))

    print("=" * 68)
    print("全量回归总跑  |  框架目录 %s" % BASE)
    print("=" * 68)
    print("%-30s %-10s %-10s %s" % ("套件", "本次", "基线", "状态"))
    print("-" * 68)
    for name, got, exp, st in rows:
        print("%-30s %-10s %-10s %s" % (name, got, exp, st))
    print("-" * 68)

    if bad:
        print("结果：**存在退化或缺失**")
        for b in bad:
            print("  ✗ " + b)
        return 1
    if only_baseline:
        print("结果：全部通过（以上数字即当前基线）")
    elif drift:
        # 计数上升不是问题，但**不能**说成「与基线一致」——否则基线漂移被静默吞掉
        print("结果：无退化，但有 %d 套件计数高于基线 —— 须确认是真实新增后更新基线：" % len(drift))
        for d in drift:
            print("  △ " + d)
    else:
        print("结果：全部通过，且与基线一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
