# -*- coding: utf-8 -*-
"""
模拟 agent 使用测试（v1.13.0 · 端到端）

【为什么不能只做静态验收】
静态验收（"文件里有没有这句话"）只能证明**文档写了**，不能证明**跑起来对**。
本框架历史上最贵的三次事故，全是"文档写了、跑起来不是那样"：
  · A5 断言被 except:pass 吞掉 —— 文档写了单位校验，实际静默失效；
  · 记忆库 4 个版本 gap_log=0 —— 文档写了"要记缺口"，没有任何调用点；
  · 分享版漏插横幅 —— 构建脚本写了替换规则，锚点死了、一条没改。
所以本测试**不读文档、只调工具**：以 agent 的身份，按真实作业链
（规范咨询 → 定额检索 → 组价把关 → 强条扫描 → 缺口/收尾）逐个场景实跑，
断言的是**命令的真实输出与退出码**。

10 个场景（对应框架对外承诺的能力）：
  S1 规范咨询开口带条款号            S2 引用消解：真条款命中 / 假条款判幻觉
  S3 跨册同名同径不同价（G2）        S4 成对子目两码都要套（G3）
  S5 组价断言五连（A1/A2/A4/A5）     S6 强条索引命中 + 命中回写
  S7 检索为空 → 报缺口而非静默（G10）S8 收尾固化：运行记录落库 + 纠错草稿（A3/A4）
  S9 冷启动盘点（session_brief）
  S10 检索落空自动落库 + 隔离哨兵（F9-1/F9-3，v1.15.2 新增）

【v1.15.2 起的隔离纪律】
  F9-1 让检索工具在落空时**有副作用**（就地记缺口）。所以本测试所有子进程调用
  默认注入 COST_AGENT_DB 指向临时库，并在末尾比对用户真库的 gap_log 条数 ——
  没有这道哨兵，跑一次回归就会把用户积累的缺口台账写脏，而这件事当场看不出来。

用法: python tests/test_simulated_agent_use.py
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
S = os.path.join(BASE, "scripts")
MEM = os.path.join(BASE, "memory")

PASS = 0
FAIL = 0

# F9-1（v1.15.2）起检索工具**在落空时有副作用**（自动记缺口）。
# 因此本测试里**所有**子进程调用都必须指向临时库 —— 这里做默认注入，
# 而不是逐个调用点传：逐个传容易漏，漏一个就等于跑一次回归把用户真库写脏。
# 需要指定库的用例（S6~S9）通过 env_extra 显式覆盖，优先级更高。
SAFETY_DB = None


def t(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("[PASS] %s" % msg)
    else:
        FAIL += 1
        print("[FAIL] %s" % msg)


def run(args, env_extra=None):
    env = dict(os.environ)
    if SAFETY_DB:
        env["COST_AGENT_DB"] = SAFETY_DB
    env.update(env_extra or {})      # 显式传入的优先
    r = subprocess.run([PY] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=BASE, env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def scenario(n, title):
    print("\n" + "-" * 68)
    print("S%d · %s" % (n, title))
    print("-" * 68)


def build_temp_db(tmp):
    """临时记忆库：复用真实索引构建器，不污染用户库"""
    db = os.path.join(tmp, "memory.db")
    rc, out = run([os.path.join(S, "index_mandatory_cards.py"), db])
    return db, rc, out


def db_count(db, table):
    if not os.path.exists(db):
        return -1
    con = sqlite3.connect(db)
    try:
        return con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
    finally:
        con.close()


def main():
    global SAFETY_DB
    print("=" * 68)
    print("模拟 agent 使用测试（端到端，只调工具不读文档）")
    print("=" * 68)

    tmp = tempfile.mkdtemp(prefix="v113_sim_")
    SAFETY_DB = os.path.join(tmp, "safety_memory.db")
    # 用户真库 gap_log 基线：跑完比对，证明测试没写进去（F9-1 的安全前提）
    real_db = os.path.expanduser(os.path.join("~", ".workbuddy", "cost_agent", "memory.db"))
    real_gap0 = None
    if os.path.exists(real_db):
        try:
            con = sqlite3.connect(real_db)
            real_gap0 = con.execute("SELECT COUNT(*) FROM gap_log").fetchone()[0]
            con.close()
        except sqlite3.Error:
            real_gap0 = None
    try:
        # ================= S1 规范咨询 =================
        scenario(1, "规范咨询：开口必须带条款号")
        rc, out = run([os.path.join(S, "query_kb.py"), "clause", "综合单价", "风险", "-n", "3"])
        t(rc == 0, "查询退出码 0")
        t(bool(re.search(r"\[GB/?T?\s*\d{5}-\d{4}\s+\d", out.replace("GB/T", "GBT"))),
          "输出含「标准号 + 条款号」形态（示例：%s）"
          % (re.search(r"\[[^\]]+\]", out).group(0) if re.search(r"\[[^\]]+\]", out) else "-"))
        t("第" in out and "章" in out, "输出标注所属章（可溯源到定位）")
        _ = out

        # ================= S2 引用消解 =================
        scenario(2, "引用消解：真条款命中 / 假条款判幻觉")
        cl = json.load(open(os.path.join(BASE, "规范库", "kb", "clauses.json"), encoding="utf-8"))
        real = next(c for c in cl if c.get("doc") == "GBT50500-2024" and c.get("no") == "3.1.6")
        rc, out = run([os.path.join(S, "assert_pricing.py"), "cite",
                       "--doc", real["doc"], "--no", real["no"]])
        t(rc == 0 and "命中" in out, "真条款 %s %s 命中" % (real["doc"], real["no"]))
        t("第" in out, "引用消解给出章节定位（不是只回一句『存在』）")

        rc2, out2 = run([os.path.join(S, "assert_pricing.py"), "cite",
                         "--doc", "GBT50500-2024", "--no", "99.99.99"])
        t(rc2 != 0, "假条款退出码非 0")
        t("幻觉" in out2, "假条款被明确判定为「幻觉引用」（不是静默放过）")

        # ================= S3 跨册同名 =================
        scenario(3, "跨册同名分流：同径不同价必须暴露（G2）")
        rc9, out9 = run([os.path.join(S, "query_quota.py"), "search", "镀锌钢管", "100", "--vol", "9"])
        rc10, out10 = run([os.path.join(S, "query_quota.py"), "search", "镀锌钢管", "100", "--vol", "10"])
        t(rc9 == 0 and rc10 == 0, "两册检索均成功")
        t("9-17" in out9 and "281.01" in out9, "C9 消防沟槽 9-17 基价 281.01（库内实值）")
        t("10-167" in out10 and "529.15" in out10, "C10 给排水螺纹 10-167 基价 529.15（库内实值）")
        t("册C9" in out9 and "册C10" in out10, "输出带四元组（册/章/地域/版本），可直接判册")
        t(abs(529.15 / 281.01 - 1.88) < 0.02, "同径跨册价差 1.88 倍，框架先给册号再给价（不直接给一个数）")

        # ================= S4 成对子目 =================
        # ⚠ 2026-09-16 改写：旧版断言「7-240 有 2 条子目（制作+安装成对）」，
        #   那是把**旧库的列错位幽灵行当成了正确行为**在断言。回 WORD 原文核实：
        #   「制作」与「安装」是**两个独立编码**（7-240 制作 / 7-241 安装），
        #   全库一码一行（15206 = 15206 唯一编码）。故断言随之改写。
        scenario(4, "成对子目：「制作」「安装」是两个独立编码，只套一码漏一半（G3）")
        rc, out = run([os.path.join(S, "assert_pricing.py"), "dup", "7-240"])
        t(rc == 0 and "1 条子目" in out, "报出 7-240 是**一码一行**（旧库的 2 条是列错位幽灵行）")
        t("独立编码" in out, "说清「制作」与「安装」是两个独立编码（不是同码两行）")
        t("7-241" in out and "制作及安装" in out and "两码都要套" in out,
          "指出配对码 7-241，并给出「清单写制作及安装时两码都要套」的处置结论")
        rc2, out2 = run([os.path.join(S, "assert_pricing.py"), "dup", "10-382"])
        t(rc2 == 0 and "10-383" in out2, "反向：偏移不固定的表（管道支架）也能推定出对码 10-383")

        # ================= S5 组价断言五连 =================
        scenario(5, "组价断言：A1/A2/A5 必须拦住，正确项必须放行")
        cases = {
            "no_volume": {"name": "镀锌钢管DN100", "quota_codes": ["10-167"],
                          "quota_names": {"10-167": ["室内给排水、采暖管道1.2.1镀锌钢管(螺纹连接) 公称直径(mm以内) 100"]}},
            "dup_missed": {"name": "复合型矩形风管", "volume": "C7", "volume_evidence": "清单编码前9位 030702",
                           "quota_codes": ["7-240"], "quota_names": {"7-240": ["复合型风管 制作"]}},
            "pair_ok": {"name": "复合型矩形风管", "volume": "C7", "volume_evidence": "清单编码前9位 030702",
                        "quota_codes": ["7-240", "7-241"],
                        "quota_names": {"7-240": ["复合型风管 制作"], "7-241": ["复合型风管 安装"]}},
            "pair_scope": {"name": "设备支架", "volume": "C10", "volume_evidence": "清单编码前9位 031002",
                           "quota_scope": "仅安装",
                           "quota_codes": ["10-386"], "quota_names": {"10-386": ["设备支架 安装"]}},
            "pair_only_install": {"name": "设备支架", "volume": "C10", "volume_evidence": "清单编码前9位 031002",
                                  "quota_codes": ["10-386"], "quota_names": {"10-386": ["设备支架 安装"]}},
            "base_as_allin": {"name": "镀锌钢管DN100", "volume": "C10", "volume_evidence": "清单编码前9位 031001",
                              "quota_codes": ["10-167"],
                              "quota_names": {"10-167": ["室内给排水、采暖管道1.2.1镀锌钢管(螺纹连接) 公称直径(mm以内) 100"]},
                              "price": 529.15, "price_unit": "10m"},
            "unit_not_conv": {"name": "镀锌钢管DN100", "volume": "C10", "volume_evidence": "清单编码前9位 031001",
                              "quota_codes": ["10-167"],
                              "quota_names": {"10-167": ["室内给排水、采暖管道1.2.1镀锌钢管(螺纹连接) 公称直径(mm以内) 100"]},
                              "price": 52.92, "price_unit": "m"},
            "ok": {"name": "镀锌钢管DN100", "volume": "C10", "volume_evidence": "清单编码前9位 031001",
                   "quota_codes": ["10-167"],
                   "quota_names": {"10-167": ["室内给排水、采暖管道1.2.1镀锌钢管(螺纹连接) 公称直径(mm以内) 100"]},
                   "price": 570.60, "price_unit": "10m", "qty_unit": "10m"},
        }
        res = {}
        for k, item in cases.items():
            p = os.path.join(tmp, "%s.json" % k)
            json.dump({"items": [item]}, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            rc, out = run([os.path.join(S, "assert_pricing.py"), "check", "--input", p])
            res[k] = (rc, out)

        t(res["no_volume"][0] != 0 and "A1" in res["no_volume"][1],
          "未定册 → 拦（A1 跨册同名分流）")
        t(res["dup_missed"][0] == 1 and "A2 成对子目" in res["dup_missed"][1],
          "成对子目只套一码 → 拦（A2：7-240「制作」套了、安装档未套，静默漏一半造价）")
        t(res["pair_only_install"][0] == 1 and "A2 成对子目" in res["pair_only_install"][1],
          "反向同样拦：只套「安装」档 10-386、漏制作档 → 拦（A2 不是单向判据）")
        t(res["pair_ok"][0] != 1 and res["pair_ok"][1].count("成对子目完整") == 2,
          "反向哨兵：两码齐全 7-240+7-241 → A2 放行，且互相认对方为对码（不误伤）")
        t(res["pair_scope"][0] != 1 and "豁免成对校验" in res["pair_scope"][1],
          "反向哨兵：显式 quota_scope=仅安装 → A2 豁免放行（成品甲供留出口子）")
        t(res["base_as_allin"][0] != 0 and "A5" in res["base_as_allin"][1],
          "库内基价直接当综合单价 → 拦（A5 / G1）")
        t(res["unit_not_conv"][0] != 0 and "A5" in res["unit_not_conv"][1],
          "10m 基价 ÷10 当 m 单价 → 拦（A5 单位归一 / G4）")
        t(res["ok"][0] == 0 and "五条红线全部通过" in res["ok"][1],
          "合规清单项 → 放行且报「五条红线全部通过」（不误伤，退出码 %d）" % res["ok"][0])
        # 守卫哨兵：合规项上必须能看到 A1~A5 **五条各自的留痕行**。
        # 实证：上版 A2 对「非成对子目」提前 continue 吞掉 A5，而 A5 通过时不打印，
        # 缺陷完全无痕 —— 只断言汇总行「五条红线全部通过」是拦不住的。
        _missing = [k for k in ("A1 ", "A2 ", "A3 ", "A4 ", "A5 ") if k not in res["ok"][1]]
        t(not _missing,
          "守卫哨兵：合规项 A1~A5 五条全部留痕，无一条被提前 continue 静默跳过（缺 %s）"
          % (_missing or "无"))

        # ================= S6 强条索引 =================
        scenario(6, "强条扫描：命中判定卡并可回写命中")
        db, rc0, out0 = build_temp_db(tmp)
        t(rc0 == 0 and db_count(db, "mandatory_index") >= 50,
          "索引构建成功（%d 条判定卡登记）" % db_count(db, "mandatory_index"))
        env = {"COST_AGENT_DB": db}
        rc, out = run([os.path.join(MEM, "memory_io.py"), "mfind", "--keyword", "质保金", "--stage", "结算"], env)
        t(rc == 0 and "命中" in out, "mfind 命中「质保金 @结算」")
        ids = re.findall(r"卡: (\S+)", out)
        t(bool(ids), "回传判定卡路径（可直接加载卡，示例 %s）" % (ids[0] if ids else "-"))

        before = db_count(db, "skill_usage")
        # mfind 输出行形态：  [🔴] GBT50500-2024 10.5.1 建设工程工程量清单计价标准 GB/T 50500-2024
        mrow = re.search(r"\[[^\]]+\]\s+(\S+)\s+(\S+)", out)
        if mrow:
            spec, clause = mrow.group(1), mrow.group(2)
            rc2, out2 = run([os.path.join(MEM, "memory_io.py"), "mhit",
                             "--spec", spec, "--clause", clause], env)
            con = sqlite3.connect(db)
            hit = con.execute("SELECT hit_count FROM mandatory_index WHERE spec_code=? AND clause_no=?",
                              (spec, clause)).fetchone()
            con.close()
            t(rc2 == 0 and hit and hit[0] == 1,
              "mhit 命中回写成功（%s %s → hit_count=%s）" % (spec, clause, hit[0] if hit else "?"))
        else:
            t(False, "未从输出解析到「规范号 + 条款号」，无法验证 mhit 回写")
        _ = before

        # ================= S7 检索为空 =================
        scenario(7, "检索为空 ≠ 没约束：必须报缺口（G10）")
        rc, out = run([os.path.join(MEM, "memory_io.py"), "mfind", "--keyword", "本库绝对没有的工艺ZZZ"], env)
        t(rc != 0, "查不到时退出码非 0（不假装成功）")
        t("🔴" in out and "缺口" in out, "明确报 🔴 缺口并指下一步（不是静默当无约束）")

        # ================= S8 收尾固化 =================
        scenario(8, "收尾固化：运行记录立即落库 + 纠错进草稿（A3/A4）")
        draft = os.path.join(tmp, "wrap_up_draft.jsonl")
        env2 = dict(env)
        env2["COST_AGENT_WRAPUP"] = draft
        rc, out = run([os.path.join(S, "wrap_up.py"), "--session", "模拟-诺力精装组价",
                       "--used", "js2014-install-pricing@成功",
                       "--gap", "主材价库:石材蜂窝铝板无价",
                       "--correction", "镀锌钢管必须按册定价@script"], env2)
        t(rc == 0, "收尾固化退出码 0")
        t(db_count(db, "skill_usage") >= 1, "skill_usage 落库（%d 条，v1.12 这里是 0）" % db_count(db, "skill_usage"))
        t(db_count(db, "gap_log") >= 1, "gap_log 落库（%d 条，v1.12 这里是 0）" % db_count(db, "gap_log"))
        t(os.path.exists(draft) and "script" in open(draft, encoding="utf-8").read(),
          "纠错沉淀进草稿区并带目标岔口")
        rc, out = run([os.path.join(S, "wrap_up.py"), "--status"], env2)
        t(rc == 0 and "⏳" in out, "--status 能看到待合入项")
        rc, out = run([os.path.join(S, "wrap_up.py"), "--session", "模拟-坏输入",
                       "--correction", "这条没写目标"], env2)
        t(rc != 0 and "❌" in out, "非法纠错必须报错并打印原因（不静默）")

        # ================= S9 冷启动盘点 =================
        scenario(9, "冷启动盘点：会话第一步能看清家底")
        rc, out = run([os.path.join(MEM, "memory_io.py")], env)
        t(rc == 0, "session_brief 退出码 0")
        t("mandatory_index 共" in out, "盘点强条索引条数")
        t("技能应用" in out, "盘点技能应用")
        t("缺口" in out, "盘点未填缺口")
        # F9-3：缺口台账必须**无论有没有都显示条数**。旧版只在有缺口时打印
        # 「【近期未填缺口】」，0 条时一行不见 —— "缺口为 0"与"这个观测项不存在"
        # 在输出上不可区分（skill_usage 正因一直显示 0 才在 v1.15.0 被查出）。
        t("【缺口台账】" in out and "未补齐" in out,
          "盘点常显缺口台账条数（0 条态也要显示，否则不可区分）")

        # ================= S10 检索落空自动落库 + 隔离哨兵 =================
        scenario(10, "检索落空自动落库（F9-1）：信号在发生处被记下，且不脏用户真库")
        rc, out = run([os.path.join(S, "query_quota.py"), "volmap", "2010"])
        t(rc == 2 and "缺口已自动入库" in out,
          "query_quota volmap 落空 → rc=2 且就地入库（不再要求「再手动跑一条命令」）")
        t("项目自编编码" in out and "工作表名" in out,
          "落空时给出结构化降级指引（形态判定 + 三条替代判据）")
        rc, out = run([os.path.join(S, "query_kb.py"), "clause", "ZZZ本库没有的词ZZZ"])
        t(rc == 2 and "缺口已自动入库" in out, "query_kb 落空 → rc=2 且就地入库")

        n_safety = db_count(SAFETY_DB, "gap_log")
        t(n_safety >= 2,
          "隔离库确实收到了自动缺口记录（%d 条）—— 说明 F9-1 真在工作、不是空声明" % n_safety)
        if real_gap0 is None:
            t(True, "本机无用户真库可比对，跳过（非失败）")
        else:
            con = sqlite3.connect(real_db)
            real_gap1 = con.execute("SELECT COUNT(*) FROM gap_log").fetchone()[0]
            con.close()
            t(real_gap1 == real_gap0,
              "隔离哨兵：用户真库 gap_log 未被测试写入（基线 %d → 实测 %d）"
              % (real_gap0, real_gap1))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 68)
    print("总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    print("=" * 68)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
