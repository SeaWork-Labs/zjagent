# -*- coding: utf-8 -*-
"""
SKILL.md 体量预算哨兵（v1.13.0 / A2）

【为什么需要它】
框架历史上出现过一次**无人拦得住的隐性反弹**：
  · v1.5.0 把 SKILL.md 从 237 行瘦到 110 行 / 9.4KB；
  · 到 v1.12.0 又长回 201 行 / 10,266 字（+83%）。
根因：体量不是"错误"，没有断言会 FAIL，于是每加一个功能就悄悄涨一点。
业界共识（Anthropic 上下文工程 / agentskills.io / Gemini CLI 官方 Skill 指南）：
  · SKILL.md 应 < 500 行且 < 5,000 tokens；
  · 超预算的内容必须下沉到 references/ 按需加载（渐进披露），
    常驻上下文越长，模型越容易忽略真正关键的那几条。
量化到本框架（中文按字计）：
  · 硬上限 10,000 字 —— 超过即 FAIL，必须下沉；
  · 目标线 9,000 字 —— 超过只报「接近上限」提示，不算失败；
  · 行数 ≤ 180 行；单节 ≤ 1,600 字（防某一节独自膨胀）。

【两道哨兵（缺一即假通过）】
  正向：真文件必须落在预算内。
  反向：喂一份**必然超限**的合成文本，检查器必须判出违规 ——
        否则"全绿"可能只是检查逻辑写反了（历史上 assertions.py 被
        except:pass 吞掉，就是这个失败模式）。

用法: python tests/test_budget.py
"""
import io
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(BASE, "SKILL.md")

HARD_CHARS = 10000
TARGET_CHARS = 9000
MAX_LINES = 180
MAX_SECTION_CHARS = 1600

PASS = 0
FAIL = 0


def t(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("[PASS] %s" % msg)
    else:
        FAIL += 1
        print("[FAIL] %s" % msg)


def sections(text):
    """按 ## 一级节切分，返回 [(标题, 该节字符数)]（不含标题行）"""
    out, cur, n = [], None, 0
    for ln in text.splitlines():
        if ln.startswith("## "):
            if cur is not None:
                out.append((cur, n))
            cur, n = ln.strip(), 0
        elif cur is not None:
            n += len(ln)
    if cur is not None:
        out.append((cur, n))
    return out


def check(text):
    """体量检查器：返回违规清单（空列表 = 通过）。被正/反向哨兵共用。"""
    bad = []
    lines = text.splitlines()
    if len(text) > HARD_CHARS:
        bad.append("字符数 %d > 硬上限 %d，必须下沉到 references/" % (len(text), HARD_CHARS))
    if len(lines) > MAX_LINES:
        bad.append("行数 %d > 上限 %d" % (len(lines), MAX_LINES))
    for name, n in sections(text):
        if n > MAX_SECTION_CHARS:
            bad.append("单节超限 %s = %d 字 > %d" % (name, n, MAX_SECTION_CHARS))
    return bad


def main():
    print("=" * 68)
    print("SKILL.md 体量预算哨兵（硬 %d 字 / 目标 %d 字 / %d 行 / 单节 %d 字）"
          % (HARD_CHARS, TARGET_CHARS, MAX_LINES, MAX_SECTION_CHARS))
    print("=" * 68)

    t(os.path.exists(SKILL), "SKILL.md 存在")
    if not os.path.exists(SKILL):
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    s = io.open(SKILL, encoding="utf-8").read()
    t(len(s) > 3000, "SKILL.md 非空壳（%d 字）" % len(s))
    t(s.startswith("---"), "frontmatter 完好（首字符为 ---）")

    lines = s.splitlines()
    secs = sections(s)
    print("  实测：%d 行 / %d 字 / %d 节；最大节 = %s"
          % (len(lines), len(s), len(secs),
             max(secs, key=lambda x: x[1])[0] if secs else "-"))

    # ---- 正向哨兵：真文件必须过 ----
    bad = check(s)
    for b in bad:
        print("  ✗ " + b)
    t(not bad, "正向：真文件落在预算内")
    t(len(s) <= TARGET_CHARS, "正向：已达目标线 ≤ %d 字（实际 %d）" % (TARGET_CHARS, len(s)))
    t(len(secs) >= 8, "正向：节数 ≥ 8（实际 %d），未被压成一坨" % len(secs))

    # 关键锚点仍在（防"为达标砍掉必需内容"）—— 与 P0/P1 验收器互补，这里只查最容易被误删的
    for k in ["## 执业边界与免责", "## 易错点（Gotchas）", "## 会话工作流", "## 风险分级", "结尾固定提示"]:
        t(k in s, "关键节/锚点仍在：%s" % k)

    # ---- 反向哨兵：检查器必须真的会判 FAIL ----
    fake_big = "---\nname: x\n---\n" + "甲" * (HARD_CHARS + 10)
    t(bool(check(fake_big)), "反向：超字数必须被判处违规")

    fake_long = "\n".join("第 %d 行" % i for i in range(MAX_LINES + 20))
    t(bool(check(fake_long)), "反向：超行数必须被判处违规")

    fake_sec = "## 正常节\n短\n## 膨胀节\n" + "乙" * (MAX_SECTION_CHARS + 5)
    v = check(fake_sec)
    t(any("单节超限" in x for x in v), "反向：单节超限必须被判处违规")

    ok_text = "## 甲\n" + "丙" * 100 + "\n## 乙\n" + "丁" * 100
    t(check(ok_text) == [], "反向哨兵自身可信：合规样本文本判为通过（t() 未写反）")

    print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
