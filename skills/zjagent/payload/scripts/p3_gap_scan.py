#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P3 · 判定卡缺口扫描引擎（按实测缺口扩编）

【用途】
把"真实项目场景"（招标提疑清单 / 合同风险条款 / 清单项目特征 / 图纸矛盾点 …）
逐条跑过现有 49 张判定卡的关键词词表，找出"没有任何卡命中"的真实场景 = 候选缺口，
供人工复核后补卡。这就是报表第十节 P3「拿真实项目场景跑现有 49 张卡，gap_log 记缺口再补」。

【匹配逻辑】（与卡片自身检索一致，复刻 memory/memory_io.py mfind 的口径）
- 每张卡的关键词 field 按逗号/空格切成 token（长度≥2 才参与）。
- 场景文本若包含任一 token（子串匹配）→ 该卡命中（已覆盖）。
- 零卡命中 → 候选缺口（COVERED=NONE）。
- 降噪：token 过短（<2 字）不参与，避免"费""款"这类单字噪声全匹配。

【场景切分】（真实项目材料形态不一，尽量鲁棒）
- 以空行分段；每段若以 markdown 标题(##/###)、序号(1. / 1、)、问(Q/问) 开头则独立成场景；
- 否则按自然段落（空行）切分。
- 也支持 --line 模式：每行一个场景。

【输出】
- 控制台：每条场景 COVERED(命中卡号) 或 GAP(候选缺口)
- 汇总：场景数 / 已覆盖 / 候选缺口
- 落盘：gap 候选 markdown（含场景原文 + 建议补卡方向占位），供人工复核补卡

用法：
  python p3_gap_scan.py --scenarios 真实项目场景.md [--mandatory-dir ../references/mandatory] [--out P3_gap_候选.md] [--line]
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MANDATORY = os.path.join(HERE, "..", "references", "mandatory")
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.S)


def load_cards(mandatory_dir):
    """读 references/mandatory/*.md（跳过 _CARD_STANDARD.md），解析 frontmatter。"""
    cards = []
    for fn in sorted(os.listdir(mandatory_dir)):
        if not fn.endswith(".md") or fn.startswith("_"):
            continue
        p = os.path.join(mandatory_dir, fn)
        with open(p, encoding="utf-8") as f:
            txt = f.read()
        m = FRONTMATTER_RE.match(txt)
        if not m:
            continue
        fm = {}
        for line in m.group(1).splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            v = v.strip().strip('"').strip("'")
            fm[k.strip()] = v
        kw = fm.get("keywords", "")
        tokens = set()
        for part in re.split(r"[,\s]+", kw):
            if len(part) >= 2:
                tokens.add(part)
        cards.append({
            "file": fn,
            "clause_no": fm.get("clause_no", ""),
            "spec_code": fm.get("spec_code", ""),
            "profession": fm.get("profession", ""),
            "stage": fm.get("stage", ""),
            "level": fm.get("level", ""),
            "keywords": kw,
            "tokens": tokens,
        })
    return cards


def split_scenarios(text, by_line=False):
    """把真实项目材料切成场景列表。"""
    if by_line:
        return [ln.strip() for ln in text.splitlines() if ln.strip()]
    blocks = []
    cur = []
    start_re = re.compile(r"^\s*(#{1,4}\s+|[0-9]+[.、]|[QqＱ问]\s*)")
    for ln in text.splitlines():
        if not ln.strip():
            if cur:
                blocks.append("\n".join(cur).strip())
                cur = []
            continue
        if start_re.match(ln) and cur:
            blocks.append("\n".join(cur).strip())
            cur = [ln]
        else:
            cur.append(ln)
    if cur:
        blocks.append("\n".join(cur).strip())
    return [b for b in blocks if b.strip()]


def match_scenario(scenario, cards):
    """返回命中的卡列表（clause_no+spec）。"""
    hit = []
    for c in cards:
        for tok in c["tokens"]:
            if tok in scenario:
                hit.append("%s %s" % (c["spec_code"], c["clause_no"]))
                break
    return hit


def main():
    ap = argparse.ArgumentParser(description="P3 判定卡缺口扫描（真实项目场景 → 候选缺口）")
    ap.add_argument("--scenarios", required=True, help="真实项目场景文件（md/txt）")
    ap.add_argument("--mandatory-dir", default=DEFAULT_MANDATORY, help="判定卡目录")
    ap.add_argument("--out", default=None, help="gap 候选落盘路径（默认打印到控制台）")
    ap.add_argument("--line", action="store_true", help="每行一个场景")
    args = ap.parse_args()

    if not os.path.exists(args.scenarios):
        print("❌ 场景文件不存在: %s" % args.scenarios)
        return 1
    cards = load_cards(args.mandatory_dir)
    if not cards:
        print("❌ 未加载到判定卡，检查目录: %s" % args.mandatory_dir)
        return 1
    print("已加载判定卡 %d 张（关键词词表就绪）" % len(cards))

    with open(args.scenarios, encoding="utf-8") as f:
        scenarios = split_scenarios(f.read(), args.line)
    print("切出场景 %d 条\n" % len(scenarios))

    covered, gaps = 0, []
    lines_out = ["# P3 判定卡缺口扫描 · 候选缺口清单\n",
                 "> 引擎：p3_gap_scan.py | 卡数 %d | 场景数 %d" % (len(cards), len(scenarios)),
                 "> 口径：场景零卡命中 = 候选缺口（需人工复核，过滤同义表述误报）\n"]
    for i, sc in enumerate(scenarios, 1):
        hits = match_scenario(sc, cards)
        if hits:
            covered += 1
            print("[%02d] COVERED %s" % (i, ", ".join(hits)))
            print("      场景: %s" % sc[:60].replace("\n", " "))
        else:
            gaps.append(sc)
            print("[%02d] ❓ GAP（无卡命中）" % i)
            print("      场景: %s" % sc[:80].replace("\n", " "))
    # gap 明细落盘
    lines_out.append("## 汇总\n")
    lines_out.append("- 场景总数：%d" % len(scenarios))
    lines_out.append("- 已覆盖（至少 1 张卡命中）：%d" % covered)
    lines_out.append("- 候选缺口（零卡命中）：%d" % len(gaps))
    lines_out.append("\n## 候选缺口明细（待人工复核 + 补卡）\n")
    for i, sc in enumerate(gaps, 1):
        lines_out.append("### GAP-%02d\n" % i)
        lines_out.append(sc + "\n")
        lines_out.append("**建议补卡方向**：（待填——回源查对应规范条款）\n")

    out = args.out or (os.path.splitext(args.scenarios)[0] + "_gap候选.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines_out))
    print("\n汇总：场景 %d / 已覆盖 %d / 候选缺口 %d" % (len(scenarios), covered, len(gaps)))
    print("gap 候选已落盘: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
