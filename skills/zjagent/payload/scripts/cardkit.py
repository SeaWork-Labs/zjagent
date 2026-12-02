# -*- coding: utf-8 -*-
"""判定卡渲染内核（v1.7 起由 build_pilot_cards.py 抽出，供各批次生成器共用）

设计：判定逻辑全部人工转译写死在各批次数据源里，本模块只负责渲染——
可复跑、可审计、幂等覆盖。

v1.7.0 行为口径：违规动作一律为"提醒"——指出违规点+条款号+合规方向，
不阻断当前工作，是否继续由用户拍板，结论须明示用户并留痕。
级别图标 🔴/⚠️ 保留作严重性标记。
"""
import re

CT_YING = "应级条款（推荐性标准，合同采用后具约束力）"
CT_QIANG = "强条（全文强制）"

T50500 = "建设工程工程量清单计价标准 GB/T 50500-2024"
T55032 = "建筑与市政工程施工质量控制通用规范 GB 55032-2022"
T55024 = "建筑电气与智能化通用规范 GB 55024-2022"
T55020 = "建筑给水排水与节水通用规范 GB 55020-2021"


def card(fm, original, triggers, logics, actions, subjects, source):
    """渲染一张判定卡（六节结构 + frontmatter）"""
    lines = ["---"]
    for k, v in fm.items():
        lines.append(f"{k}: {v}")
    lines.append("---\n")
    lines.append(f"# {fm['spec_code']} 第 {fm['clause_no'].strip(chr(34))} 条 判定卡\n")
    lines.append("## 1. 条文原文\n")
    lines.append(original.strip() + "\n")
    lines.append("## 2. 触发场景\n")
    for t in triggers:
        lines.append(f"- {t}")
    lines.append("\n## 3. 判定逻辑\n")
    for l in logics:
        m = re.match(r"^(L\d+(?:（[^）]*）)?)：(.*)$", l, re.S)
        if m:
            lines.append(f"- **{m.group(1)}**：{m.group(2).strip()}")
        else:
            lines.append(f"- {l}")
    lines.append("\n## 4. 违规动作\n")
    for a in actions:
        # v1.7.0 行为调整：违规动作一律为"提醒"
        a = a.replace("🔴 停止：", "🔴 提醒：").replace("升级为 🔴：", "升级为 🔴 提醒：")
        a = a.replace("升级为 🔴 停止", "升级为 🔴 提醒").replace("，要求补正后方能继续", "，提示补正")
        if "留痕" not in a:
            a = a.rstrip("。") + "；提醒不阻断当前工作，结论须明示用户并留痕。"
        lines.append(f"- {a}")
    lines.append("\n## 5. 主体差异\n")
    for s in subjects:
        lines.append(f"- {s}")
    lines.append("\n## 6. 出处\n")
    lines.append(source.strip() + "\n")
    return "\n".join(lines)


def _fm(no, code, name, ctype, stage, level, kw, src, profession="通用"):
    return dict(clause_no=f'"{no}"', spec_code=code, spec_name=f'"{name}"',
                clause_type=f'"{ctype}"', profession=profession, stage=f'"{stage}"',
                level=f'"{level}"', keywords=f'"{kw}"', logic_status="active",
                source=f'"{src}"')


def fm50500(no, stage, level, kw):
    """GB/T 50500-2024 —— 应级条款（推荐性标准）"""
    return _fm(no, "GBT50500-2024", T50500, CT_YING, stage, level, kw,
               "GB/T 50500-2024（2024-11-26 发布，2025-09-01 实施）")


def fm55032(no, stage, level, kw):
    """GB 55032-2022 —— 强条（全文强制）"""
    return _fm(no, "GB55032-2022", T55032, CT_QIANG, stage, level, kw,
               "GB 55032-2022（2022-07-15 发布，2023-03-01 实施）")


def fm55024(no, stage, level, kw):
    """GB 55024-2022 —— 强条（全文强制）"""
    return _fm(no, "GB55024-2022", T55024, CT_QIANG, stage, level, kw,
               "GB 55024-2022（2022-10-31 发布，2023-06-01 实施）",
               profession="电气,智能化")


def fm55020(no, stage, level, kw):
    """GB 55020-2021 —— 强条（全文强制）"""
    return _fm(no, "GB55020-2021", T55020, CT_QIANG, stage, level, kw,
               "GB 55020-2021（2021-04-09 发布，2021-10-01 实施）",
               profession="给排水")
