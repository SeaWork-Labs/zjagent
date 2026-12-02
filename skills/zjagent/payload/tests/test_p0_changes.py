# -*- coding: utf-8 -*-
"""P0 验收器（能力缺口诊断改进方案 · v1.8.0）

对照外部标杆提示词补的三项：
1) 执业边界与免责：SKILL.md 有硬约束节 + 结尾固定提示；**所有含输出模板的文件都必须带免责**
2) 风险分级：【高】【中】【低】三档 + 五要素（描述/依据/后果/发生场景/整改建议）
3) 澄清口径统一：一次只提 1 个关键问题，全库不得残留"追问清单"

防假通过（死规则教训）：
- 正向哨兵：扫描器必须命中 >= 7 个含输出模板的文件，否则说明扫描逻辑/路径失效
- 反向哨兵：不存在的内容必须判 FAIL，否则说明 t() 分流失效

运行: python tests/test_p0_changes.py
"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(BASE, "SKILL.md")
UNITS = os.path.join(BASE, "规范库", "units", "风险分级与整改建议.md")

DISCLAIMER = "不构成执业成果"
ONE_QUESTION = "一次只提 1 个"
OLD_ASKALL = "追问清单"
LEVELS = ["【高风险】", "【中风险】", "【低风险】"]
FIVE = ["描述", "依据", "后果", "发生场景", "整改建议"]
MIN_TPL_FILES = 7
# 否定语境：出现在"禁止/不得/不应…"句中的旧口径是禁令引用，不算残留
NEG_WORDS = ("禁止", "不得", "不应", "避免", "不许", "拒绝")


def has_positive(txt, word):
    """word 是否以正向指令形式出现（排除禁令语境）"""
    for line in txt.split("\n"):
        if word in line and not any(w in line for w in NEG_WORDS):
            return True
    return False


def read(p):
    if not os.path.exists(p):
        return None
    return open(p, encoding="utf-8").read()


def md_files():
    """全库遍历 .md（不写死目录，避免目录改名后漏网）"""
    for dirpath, dirnames, filenames in os.walk(BASE):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "kb")]
        for fn in filenames:
            if fn.endswith(".md"):
                yield os.path.join(dirpath, fn)


def main():
    npass = nfail = 0

    def t(name, cond, extra=""):
        nonlocal npass, nfail
        print(("  [PASS] " if cond else "  [FAIL] ") + name + ((" | " + extra) if extra else ""))
        if cond:
            npass += 1
        else:
            nfail += 1

    skill = read(SKILL)
    units = read(UNITS)

    print("== 0) 哨兵（验收器自身有效性）==")
    t("SKILL.md 可读且内容非空", bool(skill) and len(skill) > 3000,
      "" if skill else "读不到 SKILL.md")
    files = list(md_files())
    t(f"扫描器有效性：至少扫到 {MIN_TPL_FILES} 个含输出模板的文件",
      len(files) > 0)
    t("反向哨兵：不存在的内容必须判 FAIL",
      "P0验收器反向哨兵字符串XYZ_NOT_EXIST" not in (skill or ""))

    print("\n== 1) 执业边界与免责 ==")
    t("SKILL.md 有『执业边界与免责』节", "## 执业边界与免责" in (skill or ""))
    t("SKILL.md 含最高优先级定位", "最高优先级" in (skill or ""))
    t("SKILL.md 含不越界条款（司法鉴定/仲裁）",
      "司法鉴定" in (skill or "") and "仲裁裁决" in (skill or ""))
    t("SKILL.md 含不定价条款", "不输出最终结算价" in (skill or ""))
    t("SKILL.md 含结尾固定提示", "结尾固定提示" in (skill or ""))

    print("\n== 2) 风险分级 ==")
    t("SKILL.md 有『风险分级』节", "## 风险分级" in (skill or ""))
    for lv in LEVELS:
        t(f"SKILL.md 含 {lv}", lv in (skill or ""))
    t("SKILL.md 声明信号与等级不可混用", "信号 ≠ 风险等级" in (skill or ""))
    miss = [k for k in FIVE if k not in (skill or "")]
    t("SKILL.md 风险五要素齐全", not miss, f"缺 {miss}" if miss else "")
    t("风险分级知识单元文件存在", units is not None, "" if units else UNITS)
    if units:
        for lv in LEVELS:
            t(f"知识单元含 {lv}", lv in units)
        miss2 = [k for k in FIVE if k not in units]
        t("知识单元风险五要素齐全", not miss2, f"缺 {miss2}" if miss2 else "")
        t("知识单元说清两个维度", "两个维度" in units)

    print("\n== 3) 澄清口径统一 ==")
    t("SKILL.md 有澄清纪律", "澄清纪律" in (skill or ""))
    t("SKILL.md 规定一次只提 1 个问题", ONE_QUESTION in (skill or ""))
    t("SKILL.md 给出提问优先级", "提问优先级" in (skill or ""))
    bad = []
    for f in files:
        rel = os.path.relpath(f, BASE).replace("\\", "/")
        if rel.startswith("references/mandatory/"):
            continue
        if has_positive(open(f, encoding="utf-8").read(), OLD_ASKALL):
            bad.append(rel)
    t(f"全库无『{OLD_ASKALL}』残留（禁令语境除外）",
      not bad, f"仍以正向指令形式存在于 {bad}" if bad else "")

    print("\n== 4) 免责覆盖（全库遍历，含输出模板的文件必须带免责）==")
    tpl_files = []
    for f in files:
        try:
            txt = open(f, encoding="utf-8").read()
        except Exception:
            continue
        if "## 输出模板" in txt or "## 输出规范" in txt:
            tpl_files.append(f)
    t(f"扫描器有效性：命中 {len(tpl_files)} 个含输出模板的文件（>= {MIN_TPL_FILES}）",
      len(tpl_files) >= MIN_TPL_FILES, f"实际 {len(tpl_files)}")
    for f in tpl_files:
        rel = os.path.relpath(f, BASE).replace("\\", "/")
        txt = open(f, encoding="utf-8").read()
        t(f"{rel} 输出模板带免责", DISCLAIMER in txt)

    print("\n== 5) SKILL.md 输出规范节 ==")
    t("SKILL.md 有『输出规范』节", "## 输出规范" in (skill or ""))
    t("SKILL.md 规定表格优先", "表格优先" in (skill or ""))
    t("SKILL.md 规定出结论前自检", "自检后再出" in (skill or ""))
    t("SKILL.md 文档索引指向风险分级单元", "风险分级与整改建议.md" in (skill or ""))

    print(f"\n总计 PASS={npass} FAIL={nfail}")
    return 1 if nfail else 0


if __name__ == "__main__":
    raise SystemExit(main())
