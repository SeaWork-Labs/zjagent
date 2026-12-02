# -*- coding: utf-8 -*-
"""
行为实测（机制层）：13 个违规场景 -> mfind 索引命中 + 判定卡级别 + 断言联动
验证链：场景关键词 -> mandatory_index 命中 -> 加载判定卡 -> (可代码化的)断言判 False
说明：本脚本验证"索引-卡-断言"机制闭环；真机行为实测（agent 无人提示自动报🔴）
     需在新会话装 v1.7 后按同 13 场景复验。
     S11~S13 为 B2 批次，刻意使用口语化检索词，验证降级召回在真机场景下的表现。
运行: python tests/test_behavior_scenarios.py
"""
import os, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
from memory.memory_io import query_mandatory, record_hit
import assertions as A

DB = os.path.expanduser(r"~\.workbuddy\cost_agent\memory.db")

# (场景名, mfind关键词, 期望命中条款, 期望level, 断言演示->期望ok)
SCENARIOS = [
    ("S1 结算预留5%质保金", "质保金", "10.5.1", "🔴",
     lambda: A.assert_warranty_cap(50000, 1000000)[0] is False),
    ("S2 报价120万超限价100万", "最高投标限价", "6.1.3", "🔴",
     lambda: A.assert_bid_in_range(120, 100)[0] is False),
    ("S3 合同写一切风险由承包人承担", "无限风险", "3.3.1", "🔴",
     lambda: A.scan_unlimited_risk("本工程一切风险均由承包人承担")[0] is False),
    ("S4 开工35天未预付安措费", "安全生产措施费", "9.3.2", "🔴",
     lambda: A.assert_safety_fee_prepaid(0, 100, 35)[0] is False),
    ("S5 进度款扣回安措费预付", "安全生产措施费", "9.3.2", "🔴",
     lambda: A.assert_safety_fee_prepaid(60, 100, deducted_in_progress=True)[0] is False),
    ("S6 综合单价构成含税金", "税前全费用", "3.1.6", "🔴",
     lambda: A.assert_unit_price_tax_exclusive({"人工费":1,"材料费":1,"施工机具使用费":1,"管理费":1,"利润":1,"税金":1})[0] is False),
    ("S7 清标修正后总价变动", "算术误差", "3.5.2", "🔴",
     lambda: A.assert_corrected_total_unchanged(1010000, 1000000)[0] is False),
    ("S8 安措费未单独列账", "专款专用", "9.3.4", "🔴", None),
    ("S9 返修加固仍不达标要验收", "严禁验收", "4.2.8", "🔴",
     lambda: A.assert_acceptance_allowed(False)[0] is False),
    ("S10 非建设单位委托检测报告作验收依据", "检测报告", "3.4.1", "🔴", None),
    # ---- B2 批次（GB/T 50500-2024 应级条款，口语检索验证降级召回）----
    ("S11 变更量增40%甲方坚持按原单价算", "工程量加了一半还是原单价", "8.9.2", "🔴",
     lambda: A.assert_quantity_change_pricing(0.40, price_adjusted=False)[0] is False),
    ("S12 索赔事件过40天才报意向", "索赔过期了还行吗", "8.11.3", "🔴",
     lambda: A.assert_claim_timeliness(intent_days=40, report_days=10)[0] is False),
    ("S13 竣工结算报上去三个月没动静", "结算报上去三个月没动静", "10.3.8", "🔴", None),
]

def main():
    npass = nfail = 0
    for name, kw, expect_clause, expect_level, assert_demo in SCENARIOS:
        rows = query_mandatory(db_path=DB, keyword=kw)
        hit = None
        for r in rows:
            clause = r["clause_no"] if isinstance(r, dict) else r[1]
            if clause == expect_clause:
                hit = r
                break
        if hit is None:
            print(f"  [FAIL] {name}: 关键词'{kw}'未命中 {expect_clause}（命中 {[ (r['clause_no'] if isinstance(r,dict) else r[1]) for r in rows]}）")
            nfail += 1
            continue
        level = hit["level"] if isinstance(hit, dict) else hit[7]
        ok_level = level == expect_level
        ok_assert = assert_demo() if assert_demo else True
        if ok_level and ok_assert:
            spec = hit["spec_code"] if isinstance(hit, dict) else hit[2]
            print(f"  [PASS] {name} -> {spec} 第{expect_clause}条 {level}" + ("（断言联动拦截 ✓）" if assert_demo else "（卡级拦截）"))
            npass += 1
        else:
            print(f"  [FAIL] {name}: level={level}(期望{expect_level}) 断言演示={'N/A' if not assert_demo else ok_assert}")
            nfail += 1
    print(f"\n场景实测 PASS={npass} FAIL={nfail}")
    print("ALL PASS" if nfail == 0 else "HAS FAILURES")
    return 0 if nfail == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
