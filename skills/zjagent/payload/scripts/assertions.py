# -*- coding: utf-8 -*-
"""
判定卡 -> 断言脚本（v1.7 肌肉记忆层）
每个断言函数与一张判定卡同源：docstring 第一行写卡路径，卡改则断言必改。
规则：
  - 断言/校验分支禁用 except: pass；无法判定必须显式返回"待人工复核"
  - 数值阈值与判定卡原文一致（3% / 50% / 28 天），不得取整近似
  - 每个函数返回 (ok: bool|None, msg: str)；ok=None 表示无法判定须人工复核
运行 python assertions.py 执行内建自测。
"""
import re

CARD = "references/mandatory/%s.md"


# ---------- GBT50500-2024-10.5.1 质保金 ≤ 结算总价 3% ----------
def assert_warranty_cap(reserved, settlement_total):
    """卡: """ + CARD % "GBT50500-2024-10.5.1" + """ — 质保金/替代保函累计 ≤ 结算总价 3%"""
    if reserved is None or settlement_total is None or settlement_total <= 0:
        return None, "❓ 无法判定：结算总价或预留额缺失，须人工复核质保金比例"
    cap = settlement_total * 0.03
    if reserved > cap:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 10.5.1 条：预留 {reserved:.2f} 元 "
                       f"> 结算总价 3% 上限 {cap:.2f} 元")
    return True, f"✅ 质保金 {reserved:.2f} 元 ≤ 3% 上限 {cap:.2f} 元"


# ---------- GBT50500-2024-6.1.3 投标报价 ∈ [成本价, 最高投标限价] ----------
def assert_bid_in_range(bid, limit_price, cost_price=None):
    """卡: """ + CARD % "GBT50500-2024-6.1.3" + """ — 报价不得低于成本、不得高于限价"""
    if bid is None:
        return None, "❓ 无法判定：投标报价缺失，须人工复核"
    if limit_price is not None and bid > limit_price:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 6.1.3 条：报价 {bid:.2f} "
                       f"高于最高投标限价 {limit_price:.2f}")
    if cost_price is not None and bid < cost_price:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 6.1.3 条：报价 {bid:.2f} "
                       f"低于成本价 {cost_price:.2f}")
    if cost_price is None:
        return True, (f"⚠️ 报价未超限价；成本价未提供，'不低于成本'一项无法判定，"
                      f"须由评标/人复核（AI 不得臆测成本价）")
    return True, "✅ 报价位于 [成本价, 最高投标限价] 区间内"


# ---------- GBT50500-2024-9.3.2 安全生产措施费开工 28 天内预付 ≥ 50%，进度款不扣回 ----------
def assert_safety_fee_prepaid(prepaid, total_fee, days_since_start=None, deducted_in_progress=False):
    """卡: """ + CARD % "GBT50500-2024-9.3.2" + """ — 28 天内预付 ≥ 50%，进度款不得扣回"""
    problems = []
    if prepaid is None or total_fee is None or total_fee <= 0:
        return None, "❓ 无法判定：预付额或安全生产措施费总额缺失，须人工复核"
    if prepaid < total_fee * 0.5:
        problems.append(f"🔴 预付 {prepaid:.2f} 低于总额 50%（{total_fee * 0.5:.2f}）")
    if days_since_start is not None and days_since_start > 28 and prepaid <= 0:
        problems.append(f"🔴 开工已 {days_since_start} 天（超 28 天）仍未预付")
    if deducted_in_progress:
        problems.append("🔴 进度款中扣回了已预付的安全生产措施费")
    if problems:
        return False, "；".join(problems) + "（GB/T 50500-2024 第 9.3.2 条）"
    return True, "✅ 安全生产措施费预付比例与时点合规"


# ---------- GBT50500-2024-3.5.2 算术误差修正后总价不得变动 ----------
def assert_corrected_total_unchanged(corrected_total, bid_letter_total, tol=0.005):
    """卡: """ + CARD % "GBT50500-2024-3.5.2" + """ — 任何修正不得调整投标总价"""
    if corrected_total is None or bid_letter_total is None:
        return None, "❓ 无法判定：修正总价或投标函总价缺失，须人工复核"
    if abs(corrected_total - bid_letter_total) > tol:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 3.5.2 条总纲：修正后总价 "
                       f"{corrected_total:.2f} ≠ 投标函总价 {bid_letter_total:.2f}，"
                       f"修正导致投标总价变动")
    return True, "✅ 修正后总价与投标函总价一致"


# ---------- GBT50500-2024-3.1.6 综合单价为税前全费用口径 ----------
def assert_unit_price_tax_exclusive(components):
    """卡: """ + CARD % "GBT50500-2024-3.1.6" + """ — 综合单价不得含增值税；构成须齐全
    components: dict，如 {"人工费":..,"材料费":..,"施工机具使用费":..,"管理费":..,"利润":..}
    """
    if not isinstance(components, dict) or not components:
        return None, "❓ 无法判定：综合单价构成缺失，须人工复核口径"
    for k in components:
        if re.search(r"税金|增值税|销项税", str(k)):
            return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 3.1.6 条：综合单价构成中出现 "
                           f"'{k}'，税金只能填写在增值税项，不得进入税前全费用单价")
    required = ["人工费", "材料费", "施工机具使用费", "管理费", "利润"]
    missing = [k for k in required if k not in components]
    if missing:
        return False, (f"🔴 综合单价构成缺项：{missing}（GB/T 50500-2024 第 3.1.6 条，"
                       f"另须含约定风险费与不可或缺的辅助工作费）")
    return True, "✅ 综合单价为税前全费用口径且构成齐全"


# ---------- GBT50500-2024-3.3.1 禁止无限风险/所有风险表述 ----------
_RISK_PAT = re.compile(r"无限风险|所有风险|一切风险|任何风险均由|全部风险由承包人")

def scan_unlimited_risk(text):
    """卡: """ + CARD % "GBT50500-2024-3.3.1" + """ — 招标文件/合同不得采用无限风险类语句
    返回 (ok, msg)；ok=True 表示未命中违规表述。"""
    if not text:
        return None, "❓ 无法判定：文本为空，须人工复核风险条款"
    hits = _RISK_PAT.findall(text)
    if hits:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 3.3.1 条：命中无限风险类表述 "
                       f"{sorted(set(hits))}，该约定无效，须改写为具体风险内容及范围")
    return True, "✅ 未命中无限风险类表述（注意：本断言只查措辞，风险范围是否明确仍须人工判读）"


# ---------- GB55032-2022-4.2.8 返修加固仍不达标严禁验收 ----------
def assert_acceptance_allowed(after_repair_meets_safety):
    """卡: """ + CARD % "GB55032-2022-4.2.8" + """ — 经返修/加固仍不满足安全或重要使用功能，严禁验收
    after_repair_meets_safety: True=满足 / False=仍不满足 / None=无法判定"""
    if after_repair_meets_safety is None:
        return None, "❓ 无法判定：安全/重要使用功能是否满足须以检测与设计核算为准，人工复核"
    if after_repair_meets_safety is False:
        return False, ("🔴 提醒·违反 GB 55032-2022 第 4.2.8 条（强条）：经返修或加固仍不满足"
                       "安全或重要使用功能要求，严禁验收，对应工程不得计入合格计量与结算")
    return True, "✅ 满足安全与使用功能要求，可进入验收程序"


# ---------- GB55032-2022-2.0.5 设计变更三要件 ----------
def assert_change_doc_complete(has_owner_consent, has_design_change_doc, has_approval_process):
    """卡: """ + CARD % "GB55032-2022-2.0.5" + """ — 变更须：建设单位同意+设计变更文件+原审批程序"""
    vals = {"建设单位同意": has_owner_consent,
            "设计单位出具的设计变更文件": has_design_change_doc,
            "按原审批程序办理变更手续": has_approval_process}
    missing = [k for k, v in vals.items() if v is False]
    unknown = [k for k, v in vals.items() if v is None]
    if missing:
        return False, (f"🔴 提醒·违反 GB 55032-2022 第 2.0.5 条（强条）：设计变更缺"
                       f"{'、'.join(missing)}，该变更不得作为计量与计价依据")
    if unknown:
        return None, (f"❓ 无法判定：{'、'.join(unknown)} 情况不明，"
                      f"须人工复核变更手续完整性")
    return True, "✅ 设计变更三要件齐备（建设单位同意+设计变更文件+原审批手续），可作为计量计价依据"


# ---------- GB55020-2021-8.1.6 隐蔽工程隐蔽前验收记录 ----------
def assert_hidden_work_acceptance(has_record, covered=None):
    """卡: """ + CARD % "GB55020-2021-8.1.6" + """ — 隐蔽前须经各方验收合格并形成记录"""
    if has_record is None:
        return None, "❓ 无法判定：隐蔽验收记录情况不明，须人工复核"
    if has_record is False:
        extra = "，且已覆盖——事后补验不能替代隐蔽前验收" if covered else ""
        return False, (f"🔴 提醒·违反 GB 55020-2021 第 8.1.6 条（强条）：隐蔽工程缺"
                       f"隐蔽前各方验收记录{extra}，该部分工程量缺乏计量依据")
    return True, "✅ 隐蔽工程具有隐蔽前各方验收记录，可作为计量依据"


# ---------- GB55020-2021-8.1.2 主要材料设备证明链 ----------
def assert_material_cert_chain(has_cn_quality_doc, has_perf_report, has_incoming_check):
    """卡: """ + CARD % "GB55020-2021-8.1.2" + """ — 中文质量证明文件+性能检测报告+进场检查验收"""
    vals = {"中文质量证明文件": has_cn_quality_doc,
            "性能检测报告": has_perf_report,
            "进场检查验收": has_incoming_check}
    missing = [k for k, v in vals.items() if v is False]
    unknown = [k for k, v in vals.items() if v is None]
    if missing:
        return False, (f"🔴 提醒·违反 GB 55020-2021 第 8.1.2 条（强条）：主要材料设备缺"
                       f"{'、'.join(missing)}，该部分费用缺乏依据")
    if unknown:
        return None, (f"❓ 无法判定：{'、'.join(unknown)} 情况不明，"
                      f"须人工复核材料设备证明文件")
    return True, "✅ 材料设备证明链齐备（中文质量证明文件+性能检测报告+进场验收），费用依据成立"


# ==================== B2 批次（GB/T 50500-2024 应级条款） ====================

# ---------- GBT50500-2024-8.9.1 / 8.9.2 工程量变化的综合单价确定路径 ----------
def assert_quantity_change_pricing(qty_change_ratio, price_adjusted=None, contract_type="单价"):
    """卡: """ + CARD % "GBT50500-2024-8.9.1" + """ / """ + CARD % "GBT50500-2024-8.9.2" + """ — 15% 分界与单价上下调
    qty_change_ratio: 工程量变化比率，正=增加 / 负=减少（如 0.32 表示增加 32%）
    price_adjusted:   是否已按规则对合同单价作了上下调 True/False/None
    contract_type:    "单价" / "总价"（本组规则仅适用单价合同）"""
    if contract_type != "单价":
        return None, ("❓ 无法判定：第 8.9.1、8.9.2 条适用于单价合同，"
                      f"当前合同类型为「{contract_type}」，须人工复核适用的计价规则")
    if qty_change_ratio is None:
        return None, "❓ 无法判定：工程量变化比率缺失，须人工复核实际量差"
    r = abs(qty_change_ratio)
    if r <= 0.15:
        if price_adjusted is True:
            return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.9.1 条（应级条款）：工程量变化未超出 "
                           "15%（含 15%），不得仅因工程量变化上下调整合同单价，"
                           "应按五档规则确定综合单价（相同/类似项目特征 × 相同/类似施工条件）")
        return True, (f"✅ 工程量变化 {qty_change_ratio:+.2%} 未超出 15%，适用第 8.9.1 条五档规则"
                      "确定综合单价（价格调整情况须人工复核）")
    if price_adjusted is False:
        if qty_change_ratio > 0:
            return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.9.2 条第 1 款（应级条款）：工程量增加超出 "
                           "15%（不含 15%），应结合增加工程数量引起的人工及材料采购价格优惠影响，"
                           "在合理下调合同单价及新增综合单价后计算，不得直接照套原合同单价")
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.9.2 条第 2 款（应级条款）：工程量减少超出 "
                       "15%（不含 15%），应结合减少工程数量引起的人工及材料采购价格失去优惠影响，"
                       "在合理上调合同单价及新增综合单价后计算，不得直接照套原合同单价")
    return True, (f"✅ 工程量变化 {qty_change_ratio:+.2%} 超出 15%，适用第 8.9.2 条："
                  "先按第 8.9.1 条确定单价基础，再叠加合理上下调（调整幅度须人工复核）")


# ---------- GBT50500-2024-8.11.3 承包人索赔两道时限 ----------
def assert_claim_timeliness(intent_days=None, report_days=None, contract_days=None):
    """卡: """ + CARD % "GBT50500-2024-8.11.3" + """ — 索赔意向通知书 + 索赔报告 两道时限
    intent_days:   索赔事件发生 → 提交书面索赔意向通知书 的天数
    report_days:   意向通知书发出 → 提交书面索赔报告 的天数
    contract_days: 合同约定的期限（天）；None 表示合同未约定，按本条默认 28 天"""
    limit = 28 if contract_days is None else contract_days
    src = "合同未约定，按本条默认 28 天" if contract_days is None else f"合同约定期限 {contract_days} 天"
    if intent_days is None and report_days is None:
        return None, f"❓ 无法判定：索赔意向与报告的天数均缺失（{src}），须人工复核索赔程序"
    bad = []
    if intent_days is not None and intent_days > limit:
        bad.append(f"索赔意向通知书逾期（{intent_days} 天 > {limit} 天）")
    if report_days is not None and report_days > limit:
        bad.append(f"索赔报告逾期（{report_days} 天 > {limit} 天）")
    if bad:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.11.3 条（应级条款）："
                       f"{'、'.join(bad)}（{src}），逾期按合同约定处理、实务中通常丧失索赔权利")
    return True, f"✅ 索赔程序在期限内完成（{src}）"


# ---------- GBT50500-2024-10.2.4 施工过程结算支付比例 ≥ 80% ----------
def assert_process_settlement_ratio(ratio):
    """卡: """ + CARD % "GBT50500-2024-10.2.4" + """ — 过程结算支付比例不应低于当期结算价款总额的 80%
    ratio: 0~1 之间的支付比例（如 0.7 表示 70%）"""
    if ratio is None:
        return None, "❓ 无法判定：支付比例缺失，须人工复核合同约定的过程结算付款比例"
    if ratio < 0.8:
        return False, (f"🔴 提醒·违反 GB/T 50500-2024 第 10.2.4 条（应级条款）：施工过程结算价款"
                       f"支付比例 {ratio:.1%} 低于当期施工过程结算价款总额的 80% 下限，"
                       "该比例为下限，不得以协商一致突破；基数应为当期过程结算价款总额")
    return True, f"✅ 过程结算支付比例 {ratio:.1%} ≥ 80% 下限"


# ---------- GBT50500-2024-7.6.1 返工确认逾期失权 ----------
def assert_rework_claim_in_time(has_written_request, within_deadline=None, owner_caused=None):
    """卡: """ + CARD % "GBT50500-2024-7.6.1" + """ — 返工须在约定时间内书面提出确认要求并附证明资料
    has_written_request: 是否以书面形式提出返工确认要求 True/False/None
    within_deadline:     是否在合同约定时间内提出 True/False/None
    owner_caused:        返工是否由工程变更或发包人责任事件引起 True/False/None"""
    if owner_caused is False:
        return False, ("🔴 提醒·按 GB/T 50500-2024 第 7.1.4 条第 5 项（应级条款）：属承包人责任造成的"
                       "返工，不属第 7.6.1 条保护范围，返工工程量不予计量、费用不予补偿")
    if has_written_request is None:
        return None, "❓ 无法判定：是否书面提出返工确认要求情况不明，须人工复核书面记录与送达凭证"
    if has_written_request is False:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 7.6.1 条（应级条款）：承包人未在合同约定时间内"
                       "以书面形式提出返工确认要求，视为未造成返工或材料报损报废，"
                       "返工工程量不应计量、相关费用不应补偿")
    if within_deadline is None:
        return None, "❓ 无法判定：返工确认要求是否在约定时间内提出不明，须人工复核时限"
    if within_deadline is False:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 7.6.1 条（应级条款）：返工确认要求逾期提出，"
                       "视为未造成返工或材料报损报废，返工工程量不应计量、相关费用不应补偿")
    return True, "✅ 返工确认要求在约定时间内书面提出并附证明资料，具备计量与补偿的程序基础"



# ==================== P4-B 批次（补 5 张卡的缺失断言） ====================
# 说明：本批次 5 张卡在 _CARD_STANDARD 下已写好 L1~L5 判据，但此前无可执行断言，
#       全靠 agent 读卡自行判读。本批把卡内**已有**的 if-then 逐条转成函数，
#       判据一律不超出卡外；无法判定时显式返回 None。

# ---------- GBT50500-2024-3.1.8 清单缺陷责任归属（先定合同类型） ----------
def assert_spec_defect_liability(contract_type=None, defect_in_measured=None, defect_in_lump=None):
    """卡: references/mandatory/GBT50500-2024-3.1.8.md — 清单准确性/完整性责任归属
    contract_type:  "单价" / "总价" / None
    defect_in_measured: 分部分项工程项目清单是否存在缺陷（量差/漏项/项目特征错误） True/False/None
    defect_in_lump:     按项编制的措施项目清单是否存在缺陷（漏报/少报） True/False/None
    判据来源：卡 §3 L1（先定合同类型再定责任）、L2（单价→发包人）、L3（总价→承包人）、
              L4（措施项目跨合同类型一律承包人负责）
    """
    if contract_type not in ("单价", "总价"):
        return None, ("❓ 无法判定：合同类型未确认（当前「%s」）。第 3.1.8 条下单价合同与总价合同的"
                      "责任方截然相反，判错则整案结论反转，须先确认合同类型后再判"
                      % (contract_type or "空"))
    if defect_in_measured is None and defect_in_lump is None:
        return None, "❓ 无法判定：清单缺陷情况未提供，须人工复核量差/漏项/项目特征描述"

    if defect_in_lump is True:
        return False, ("🔴 提醒·按 GB/T 50500-2024 第 3.1.8 条（应级条款）：按项编制的措施项目清单"
                       "的完整性及准确性均应由承包人负责——措施项目漏报、少报一律不补价，"
                       "此为唯一不随合同类型变化的责任（合同类型=%s）" % contract_type)

    if defect_in_measured is True:
        if contract_type == "单价":
            return False, ("🔴 提醒·按 GB/T 50500-2024 第 3.1.8 条（应级条款）：单价合同下分部分项工程"
                           "项目清单的准确性、完整性由发包人负责——该清单缺陷不是承包人投标失误，"
                           "应按第 8.2 节调整合同价格（不得以「已报价」拒调）")
        return False, ("🔴 提醒·按 GB/T 50500-2024 第 3.1.8 条（应级条款）：总价合同下已标价分部分项"
                       "工程项目清单的准确性、完整性由承包人负责——除暂定数量单价计价项目外，"
                       "该清单缺陷视为已包含在合同总价中，不予调整")

    return True, ("✅ 未发现清单缺陷，或缺陷不落入第 3.1.8 条责任归属（合同类型=%s）"
                  "；注意总价合同下暂定数量单价计价项目仍按单价合同处理，须单独挑出" % contract_type)


# ---------- GBT50500-2024-3.2.5 安全生产措施费不得自行压减/让利 ----------
def assert_safety_fee_rate_basis(basis=None, self_reduced=False):
    """卡: references/mandatory/GBT50500-2024-3.2.5.md — 安全生产措施费计价依据
    basis:         计取所依据的文件名/条文（如「苏建价〔20xx〕xx 号」） str / None
    self_reduced:  报价中是否对安全生产措施费作了压减、让利或按经验值计取 True/False
    判据来源：卡 §3 L1（依据只能是国家及省级、行业主管部门的相关规定；自行压减/让利/
              按经验值计取即违规）、L2（指不出依据的计取视为不合规，须挂起待确认）
    """
    if self_reduced:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 3.2.5 条（应级条款）：安全生产措施费计价依据"
                       "只能是国家及省级、行业主管部门的相关规定，自行压减、让利或按经验值计取"
                       "即违规；该项为不可竞争费用，须按主管部门规定足额计取")
    if not basis:
        return None, ("❓ 无法判定：未提供安全生产措施费的计价依据文件——按第 3.2.5 条，"
                      "审核时必须能指到具体费率文件，指不出依据的计取视为不合规，须挂起待确认"
                      "（不得以经验费率默认合规）")
    return True, ("✅ 安全生产措施费已指明计价依据「%s」，符合 GB/T 50500-2024 第 3.2.5 条"
                  "（依据文件本身是否现行有效、是否适用本地域，仍须人工核对）" % basis)


# ---------- GBT50500-2024-3.3.3 承包人风险清单八类 ----------
_COR_BEARER_PAT = re.compile(
    u"措施项目清单.{0,8}(准确|完整)"
    u"|总价合同.{0,12}(已标价)?工程量清单.{0,6}缺陷"
    u"|单价合同.{0,20}完成工程量清单及其项目特征所说明的工程"
    u"|自身原因.{0,8}(实施方案变化|赶工|停工|暂缓施工)"
    u"|施工机具使用、施工技术应用、组织管理水平等自身原因"
    u"|未超出.{0,12}物价变化范围和波动幅度"
    u"|其他应由承包人承担的事项"
)


def scan_contractor_risk_claim(text):
    """卡: references/mandatory/GBT50500-2024-3.3.3.md — 承包人风险八类清单
    用途：判断一段"拒调价/不补偿"表述是否落在承包人风险清单内。
    返回 (ok, msg)；ok=True 表示命中承包人应承担的情形（不支持调价），
         ok=False 表示该表述不落在八类清单内（不得用本条概括拒赔），
         ok=None 表示无法判定。
    判据来源：卡 §3 L1（八类风险投标报价应予考虑，视为已包含在合同总价及合同工期内）、
              L2（八类逐条比对）、L4（重要例外：发包人原因引起工期延误仍按第 8 章执行，
              不得用本条概括拒赔）
    """
    if not text or not str(text).strip():
        return None, "❓ 无法判定：文本为空，须人工复核承包人风险条款"
    t = str(text)
    # ⚠ findall 遇捕获组只返回组内容、且组合分支会返回空组 → 必须用 finditer 取整串。
    #   实证：旧写法对「因自身原因引起的赶工费用由承包人承担」返回 [('','','赶工')]，
    #   被过滤后 hit 为空 → 该用例恒判"不落八类清单"（假通过）。
    hit = sorted(set(m.group(0) for m in _COR_BEARER_PAT.finditer(t)))
    if hit:
        return True, ("⚠️ 该表述落入 GB/T 50500-2024 第 3.3.3 条承包人风险清单（命中：%s）——"
                      "按本条承包人投标报价应予考虑，视为已包含在合同总价及合同工期内，"
                      "除合同另有约定外价格与工期均不调整" % "、".join(hit))
    return False, ("🔴 提醒·按 GB/T 50500-2024 第 3.3.3 条（应级条款）：该「拒调价/不补偿」表述"
                   "未落入本条承包人风险八类清单，不得用本条概括拒赔；须回到第 3.3.2 条发包人"
                   "风险正面清单与第 8 章核对（发包人原因引起工期延误的，仍应批准工期延长和"
                   "（或）费用增减）")


# ---------- GBT50500-2024-7.1.5 计量成果视为认可（书面 + 约定时限） ----------
def assert_measured_result_deemed_accepted(written_by_contractor=None, written_notice_by_owner=None,
                                           within_agreed_time=None, used_as_acceptance_proof=False):
    """卡: references/mandatory/GBT50500-2024-7.1.5.md — 发包人逾期未书面通知核对结果视为认可
    written_by_contractor:    承包人是否以**书面**形式提交计量成果 True/False/None
    written_notice_by_owner:  发包人是否在约定时间内以**书面**形式通知核对结果 True/False/None
    within_agreed_time:       合同是否约定明确核对期限且已坐实 True/False/None
    used_as_acceptance_proof: 是否把该计量成果当作"工程已合格交付"的依据 True/False
    判据来源：卡 §3 L1（口头/无送达凭证不进入时限起算）、L2（只核对不回复/口头否定不满足
              书面通知）、L3（逾期未提供核对结果可视为已认可）、L4（不得作为已合格交付依据）、
              L5（'约定时间'是前提，期限没坐实不能直接主张视为认可）
    """
    if written_by_contractor is False:
        return None, ("❓ 无法判定：承包人未以书面形式提交计量成果（或缺少送达凭证）——"
                      "按第 7.1.5 条不得进入时限起算，无法主张视为认可，须人工复核书面记录")
    if written_by_contractor is None:
        return None, "❓ 无法判定：计量成果是否书面提交情况不明，须人工复核书面记录与送达凭证"

    if used_as_acceptance_proof:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 7.1.5 条（应级条款）：该计量成果"
                       "不应作为相关工程已合格交付的依据——可以用它算钱，不能用它证明质量合格，"
                       "计量认可与质量验收是两条线，不得互相替代")

    if written_notice_by_owner is True:
        return True, "✅ 发包人已在约定时间内书面通知核对结果，不适用「视为认可」"

    if written_notice_by_owner is None:
        return None, "❓ 无法判定：发包人是否书面通知核对结果情况不明，须人工复核书面通知与送达凭证"

    if within_agreed_time is None or within_agreed_time is False:
        return None, ("❓ 无法判定：发包人未提供书面核对结果，但合同「约定时间」尚未坐实——"
                      "按第 7.1.5 条，期限本身没坐实不能直接主张视为认可；应先确认核对期限"
                      "或按合同默示条款处理（不得替双方认定期限）")
    return True, ("⚠️ 发包人未在约定时间内书面通知核对结果，按 GB/T 50500-2024 第 7.1.5 条"
                  "可视为已认可承包人提交的计量成果，除合同另有约定外该计量成果可作为工程价款"
                  "的计算依据；但**不得**作为工程已合格交付的依据（结论须明示用户并留痕）")


# ---------- GBT50500-2024-8.4.1 暂估价依法必招项目的取代与调价 ----------
def assert_provisional_price_substitution(must_bid=None, substituted_by=None, adjust_contract_price=None):
    """卡: references/mandatory/GBT50500-2024-8.4.1.md — 暂估价必招项目应以招标价格取代
    must_bid:               暂估价材料/专业工程是否属于依法必须招标 True/False/None
    substituted_by:         取代方式 "招标" / "自行议价" / "未取代" / None
    adjust_contract_price:  招标确定后是否相应调整合同价格 True/False/None
    判据来源：卡 §3 L1（属依法必招则必须经招标确定价格，双方自行议价取代即违规）、
              L2（材料用税前价格、专业分包工程用含税价格，口径用反即计价错误）、
              L3（招标确定后必须相应调整合同价格，仍按暂估价结算即违规）
    """
    if must_bid is None:
        return None, ("❓ 无法判定：暂估价项目是否属于依法必须招标尚未确认——须先按招标规模标准"
                      "判定，不得臆测（第 8.4.1 条判定的第一步）")
    if must_bid is True:
        if substituted_by == "自行议价":
            return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.4.1 条（应级条款）：该暂估价项目"
                           "属于依法必须招标，必须以招标确定的材料税前价格和（或）含税专业分包"
                           "工程价格取代暂估价——发承包双方自行议价取代即违规")
        if substituted_by in (None, "未取代"):
            return False, ("⚠️ 提醒·违反 GB/T 50500-2024 第 8.4.1 条（应级条款）：该暂估价项目"
                           "属于依法必须招标但尚未完成招标取代程序，以暂估价直接结算依据不足"
                           "（升级为 🔴）")
    if substituted_by == "自行议价" and must_bid is False:
        pass  # 非必招项目可协商确认价，见第 8.4.5 条，不属本条违规
    if adjust_contract_price is False:
        return False, ("🔴 提醒·违反 GB/T 50500-2024 第 8.4.1 条（应级条款）：已以招标价格取代暂估价"
                       "但未相应调整合同价格——招标确定后仍按原暂估价结算即违规")
    if substituted_by == "招标" and adjust_contract_price is None:
        return None, ("❓ 无法判定：已按招标取代暂估价，但合同价格是否已相应调整情况不明，"
                      "须人工复核调整凭证")
    if must_bid is True and substituted_by == "招标":
        return True, ("✅ 依法必招暂估价项目已经招标确定价格并调整合同价格，符合第 8.4.1 条"
                      "（材料须用税前价格、专业分包工程须用含税价格，口径须人工复核）")
    return True, ("✅ 暂估价项目非依法必须招标，不适用第 8.4.1 条强制招标要求"
                  "（改按第 8.4.5 条经发包人确认价以税前价格取代，并计增值税变化）")

ASSERTIONS = {
    "GBT50500-2024-10.5.1": assert_warranty_cap,
    "GBT50500-2024-6.1.3": assert_bid_in_range,
    "GBT50500-2024-9.3.2": assert_safety_fee_prepaid,
    "GBT50500-2024-3.5.2": assert_corrected_total_unchanged,
    "GBT50500-2024-3.1.6": assert_unit_price_tax_exclusive,
    "GBT50500-2024-3.3.1": scan_unlimited_risk,
    "GB55032-2022-4.2.8": assert_acceptance_allowed,
    "GB55032-2022-2.0.5": assert_change_doc_complete,
    "GB55020-2021-8.1.6": assert_hidden_work_acceptance,
    "GB55020-2021-8.1.2": assert_material_cert_chain,
    # B2 批次（GB/T 50500-2024 应级条款）
    "GBT50500-2024-8.9.1": assert_quantity_change_pricing,
    "GBT50500-2024-8.9.2": assert_quantity_change_pricing,
    "GBT50500-2024-8.11.3": assert_claim_timeliness,
    "GBT50500-2024-10.2.4": assert_process_settlement_ratio,
    "GBT50500-2024-7.6.1": assert_rework_claim_in_time,
    # P4-B 批次（补 5 张卡的缺失断言）
    "GBT50500-2024-3.1.8": assert_spec_defect_liability,
    "GBT50500-2024-3.2.5": assert_safety_fee_rate_basis,
    "GBT50500-2024-3.3.3": scan_contractor_risk_claim,
    "GBT50500-2024-7.1.5": assert_measured_result_deemed_accepted,
    "GBT50500-2024-8.4.1": assert_provisional_price_substitution,
}


def _selftest():
    fails = 0
    def t(name, cond):
        nonlocal fails
        print(("  [PASS] " if cond else "  [FAIL] ") + name)
        if not cond:
            fails += 1
    t("质保金超上限拦截", assert_warranty_cap(40000, 1000000)[0] is False)
    t("质保金合规放行", assert_warranty_cap(30000, 1000000)[0] is True)
    t("质保金缺数待复核", assert_warranty_cap(None, 1000000)[0] is None)
    t("报价超限价拦截", assert_bid_in_range(110, 100)[0] is False)
    t("报价低于成本拦截", assert_bid_in_range(80, 100, 90)[0] is False)
    t("报价区间放行", assert_bid_in_range(95, 100, 90)[0] is True)
    t("成本价缺失提示", "无法判定" in assert_bid_in_range(95, 100)[1])
    t("安措费预付不足拦截", assert_safety_fee_prepaid(40, 100)[0] is False)
    t("安措费扣回拦截", assert_safety_fee_prepaid(60, 100, deducted_in_progress=True)[0] is False)
    t("安措费合规放行", assert_safety_fee_prepaid(50, 100, 20)[0] is True)
    t("修正总价变动拦截", assert_corrected_total_unchanged(101, 100)[0] is False)
    t("修正总价一致放行", assert_corrected_total_unchanged(100, 100)[0] is True)
    t("单价含税拦截", assert_unit_price_tax_exclusive({"人工费": 1, "材料费": 1, "施工机具使用费": 1, "管理费": 1, "利润": 1, "税金": 1})[0] is False)
    t("单价缺项拦截", assert_unit_price_tax_exclusive({"人工费": 1, "材料费": 1})[0] is False)
    t("单价合规放行", assert_unit_price_tax_exclusive({"人工费": 1, "材料费": 1, "施工机具使用费": 1, "管理费": 1, "利润": 1})[0] is True)
    t("无限风险拦截", scan_unlimited_risk("本工程一切风险均由承包人承担")[0] is False)
    t("正常条款放行", scan_unlimited_risk("物价波动超过5%部分由发包人承担")[0] is True)
    t("严禁验收拦截", assert_acceptance_allowed(False)[0] is False)
    t("验收放行", assert_acceptance_allowed(True)[0] is True)
    t("验收无法判定", assert_acceptance_allowed(None)[0] is None)
    # B1 批次新增
    t("变更缺设计文件拦截", assert_change_doc_complete(True, False, True)[0] is False)
    t("变更三要件齐备放行", assert_change_doc_complete(True, True, True)[0] is True)
    t("变更手续不明待复核", assert_change_doc_complete(True, True, None)[0] is None)
    t("隐蔽无验收记录拦截", assert_hidden_work_acceptance(False, covered=True)[0] is False)
    t("隐蔽有记录放行", assert_hidden_work_acceptance(True)[0] is True)
    t("隐蔽记录不明待复核", assert_hidden_work_acceptance(None)[0] is None)
    t("材料缺中文证明拦截", assert_material_cert_chain(False, True, True)[0] is False)
    t("材料证明链齐备放行", assert_material_cert_chain(True, True, True)[0] is True)
    # B2 批次新增（GB/T 50500-2024 应级条款）
    t("量增超15%未下调拦截", assert_quantity_change_pricing(0.32, price_adjusted=False)[0] is False)
    t("量减超15%未上调拦截", assert_quantity_change_pricing(-0.20, price_adjusted=False)[0] is False)
    t("量变未超15%却上下调拦截", assert_quantity_change_pricing(0.10, price_adjusted=True)[0] is False)
    t("恰好15%适用8.9.1放行", assert_quantity_change_pricing(0.15, price_adjusted=False)[0] is True)
    t("超15%已上下调放行", assert_quantity_change_pricing(0.32, price_adjusted=True)[0] is True)
    t("总价合同转人工复核", assert_quantity_change_pricing(0.32, contract_type="总价")[0] is None)
    t("量变比率缺失待复核", assert_quantity_change_pricing(None)[0] is None)
    t("索赔意向逾期拦截", assert_claim_timeliness(intent_days=35, report_days=10)[0] is False)
    t("索赔报告逾期拦截", assert_claim_timeliness(intent_days=10, report_days=30)[0] is False)
    t("合同约定期限优先于28天", assert_claim_timeliness(intent_days=20, report_days=20, contract_days=14)[0] is False)
    t("索赔程序合规放行", assert_claim_timeliness(intent_days=10, report_days=20)[0] is True)
    t("索赔天数缺失待复核", assert_claim_timeliness()[0] is None)
    t("过程结算比例低于80%拦截", assert_process_settlement_ratio(0.7)[0] is False)
    t("过程结算比例达标放行", assert_process_settlement_ratio(0.8)[0] is True)
    t("支付比例缺失待复核", assert_process_settlement_ratio(None)[0] is None)
    t("返工未书面提出拦截", assert_rework_claim_in_time(False)[0] is False)
    t("返工逾期提出拦截", assert_rework_claim_in_time(True, within_deadline=False)[0] is False)
    t("返工程序合规放行", assert_rework_claim_in_time(True, within_deadline=True)[0] is True)
    t("承包人自身原因返工不予计量", assert_rework_claim_in_time(True, True, owner_caused=False)[0] is False)
    t("返工书面情况不明待复核", assert_rework_claim_in_time(None)[0] is None)
    # ---- P4-B 批次（5 张卡新增断言，每条配正向 + 反向哨兵）----
    # 3.1.8 清单缺陷责任归属
    t("3.1.8 合同类型未确认→转人工", assert_spec_defect_liability("总价合同")[0] is None)
    t("3.1.8 单价合同清单缺陷→拦（发包人负责）", assert_spec_defect_liability("单价", defect_in_measured=True)[0] is False)
    t("3.1.8 总价合同清单缺陷→拦（承包人负责）", assert_spec_defect_liability("总价", defect_in_measured=True)[0] is False)
    t("3.1.8 措施项目漏报→拦（跨合同类型均承包人）", assert_spec_defect_liability("单价", defect_in_lump=True)[0] is False)
    t("3.1.8 无缺陷→放行", assert_spec_defect_liability("单价", defect_in_measured=False)[0] is True)
    t("3.1.8 缺陷情况缺失→转人工", assert_spec_defect_liability("单价")[0] is None)
    t("3.1.8 两种合同类型结论必须相反", "发包人负责" in assert_spec_defect_liability("单价", defect_in_measured=True)[1]
      and "承包人负责" in assert_spec_defect_liability("总价", defect_in_measured=True)[1])
    # 3.2.5 安全生产措施费依据
    t("3.2.5 自行压减/让利→拦", assert_safety_fee_rate_basis(None, self_reduced=True)[0] is False)
    t("3.2.5 指不出依据→转人工(挂起待确认)", assert_safety_fee_rate_basis()[0] is None)
    t("3.2.5 有依据文件→放行", assert_safety_fee_rate_basis("苏建价〔2019〕xx号")[0] is True)
    t("3.2.5 空字符串视同无依据", assert_safety_fee_rate_basis("")[0] is None)
    # 3.3.3 承包人风险清单
    t("3.3.3 措施项目准确性表述→命中承包人风险", scan_contractor_risk_claim("措施项目清单的准确性由承包人负责")[0] is True)
    t("3.3.3 自身原因赶工→命中", scan_contractor_risk_claim("因自身原因引起的赶工费用由承包人承担")[0] is True)
    t("3.3.3 空文本→转人工", scan_contractor_risk_claim("")[0] is None)
    t("3.3.3 全部风险→不落八类清单，须回 3.3.2 核", scan_contractor_risk_claim("本工程所有风险由承包人承担")[0] is False)
    t("3.3.3 发包人原因延误→不落八类清单(不得概括拒赔)",
      scan_contractor_risk_claim("因发包人原因导致工期延误，承包人不得索赔费用")[0] is False)
    # 7.1.5 计量成果视为认可
    t("7.1.5 未书面提交→不得主张视为认可", assert_measured_result_deemed_accepted(written_by_contractor=False)[0] is None)
    t("7.1.5 书面提交+发包人书面通知→不适用视为认可",
      assert_measured_result_deemed_accepted(True, True, True)[0] is True)
    t("7.1.5 未书面通知但期限未坐实→转人工",
      assert_measured_result_deemed_accepted(True, False, None)[0] is None)
    t("7.1.5 未书面通知且期限已坐实→视为认可(留痕)", "视为已认可" in assert_measured_result_deemed_accepted(True, False, True)[1])
    t("7.1.5 当成交付合格依据→拦", assert_measured_result_deemed_accepted(True, False, True, used_as_acceptance_proof=True)[0] is False)
    t("7.1.5 交付依据拦截优先于视为认可结论",
      "不应作为相关工程已合格交付的依据" in assert_measured_result_deemed_accepted(True, False, True, used_as_acceptance_proof=True)[1])
    # 8.4.1 暂估价必招取代
    t("8.4.1 必招未确认→转人工", assert_provisional_price_substitution()[0] is None)
    t("8.4.1 必招却自行议价取代→拦", assert_provisional_price_substitution(True, "自行议价")[0] is False)
    t("8.4.1 必招未取代即结算→拦", assert_provisional_price_substitution(True, "未取代")[0] is False)
    t("8.4.1 已招标取代但未调合同价→拦", assert_provisional_price_substitution(True, "招标", adjust_contract_price=False)[0] is False)
    t("8.4.1 已招标取代且已调价→放行", assert_provisional_price_substitution(True, "招标", adjust_contract_price=True)[0] is True)
    t("8.4.1 非必招→不适用本条强制招标", "非依法必须招标" in assert_provisional_price_substitution(False, "自行议价")[1])
    t("8.4.1 已招标但调价情况不明→转人工", assert_provisional_price_substitution(True, "招标")[0] is None)
    # 守卫哨兵：5 张新卡在 ASSERTIONS 里全部注册，且每条至少有一条拦截用例
    _p4b = ["GBT50500-2024-3.1.8", "GBT50500-2024-3.2.5", "GBT50500-2024-3.3.3",
            "GBT50500-2024-7.1.5", "GBT50500-2024-8.4.1"]
    _miss = [k for k in _p4b if k not in ASSERTIONS]
    t("守卫：P4-B 五张卡全部注册进 ASSERTIONS（缺 %s）" % (_miss or "无"), not _miss)
    print(f"\nselftest fails={fails}")
    print("ALL PASS" if fails == 0 else "HAS FAILURES")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())
