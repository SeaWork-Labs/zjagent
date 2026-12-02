# -*- coding: utf-8 -*-
"""
Gotchas（易错点）节验收（v1.13.0 / A1）

【为什么需要它】
业界经验（agentskills.io / Gemini CLI Skill 指南）指出：Skill 里**价值密度最高的
内容不是流程说明，而是 Gotchas 章节** —— "当 agent 犯了一个你必须纠正的错误，
就把这条纠正写进 gotchas"。因为通用模型的错误集中在**反常识事实**上，
流程它看一遍就会，反常识它永远会猜错。

本框架的历史恰恰相反：全部知识都压在"流程 + 路由"里，**没有一节专门存反常识**。
A1 新增该节后，本验收器负责三件事：
  1. 节存在、条数够（≥8）、表格结构完整（4 列，无空格子）；
  2. **逐条回源消解** —— 每条 出处 必须能落到可查证的实体上，禁止"凭记忆写坑"；
  3. 反向哨兵 —— 空节 / 缺出处 / 编造的定额编码 必须被判 FAIL，
     防止检查逻辑写反导致"永远全绿"。

出处分两类，均须显式可辨：
  · 机器可消解：定额子目编码（回定额库查）/ doclist / clauses.json / 三铁律；
  · 人工可溯：明确标注为「××复盘」「各册说明」等人工来源，且必须在白名单内。

用法: python tests/test_gotchas.py
"""
import io
import os
import re
import sqlite3
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(BASE, "SKILL.md")
QDB = os.path.join(BASE, "定额库", "江苏2014安装定额_精确版.db")
CLAUSES = os.path.join(BASE, "规范库", "kb", "clauses.json")

MIN_ROWS = 8
ANCHOR = "## 易错点（Gotchas）"
NEXT_ANCHOR = "## 执行入口"
# 人工来源白名单：无法机器消解，但允许存在（必须能说清是什么来源）
HUMAN_SOURCES = {"荣民项目复盘", "各册说明"}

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


def extract_block(text, anchor=ANCHOR, stop=NEXT_ANCHOR):
    """取出 Gotchas 节正文（到下一个 ## 为止）"""
    if anchor not in text:
        return ""
    body = text.split(anchor, 1)[1]
    idx = body.find(stop)
    if idx >= 0:
        body = body[:idx]
    return body


def parse_rows(block):
    """解析 Markdown 表格为 [{列名: 值}]，跳过表头与分隔行"""
    rows, header = [], None
    for ln in block.splitlines():
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if header is None:
            header = cells
            continue
        if len(cells) == len(header):
            rows.append(dict(zip(header, cells)))
    return header or [], rows


def _q(sql, args=()):
    """回定额库实查（只读）。返回 None 表示不可读。"""
    if not os.path.exists(QDB):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % QDB.replace("\\", "/"), uri=True)
    try:
        return con.execute(sql, args).fetchone()
    except Exception:
        return None
    finally:
        con.close()


def quota_has(code):
    """子目编码是否存在（列名为 item_code，不是 code —— 踩过一次）"""
    r = _q("SELECT COUNT(*) FROM quota_items WHERE item_code=?", (code,))
    return None if r is None else r[0] > 0


def quota_counts():
    """(总子目数, 唯一编码数)；不可读返回 None"""
    a = _q("SELECT COUNT(*) FROM quota_items")
    b = _q("SELECT COUNT(DISTINCT item_code) FROM quota_items")
    if a is None or b is None:
        return None
    return a[0], b[0]


def volume_count():
    r = _q("SELECT COUNT(*) FROM volumes")
    return None if r is None else r[0]


def has_column(col):
    if not os.path.exists(QDB):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % QDB.replace("\\", "/"), uri=True)
    try:
        return col in [x[1] for x in con.execute("PRAGMA table_info(quota_items)")]
    except Exception:
        return None
    finally:
        con.close()


def doclist_ok():
    """回 query_kb.py doclist 实查合计行（份数唯一权威）"""
    p = os.path.join(BASE, "scripts", "query_kb.py")
    if not os.path.exists(p):
        return None
    r = subprocess.run([sys.executable, p, "doclist"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=BASE)
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"规范库共\s*(\d+)\s*份", out)
    return m.group(1) if m else None


def resolve_source(src, skill_text, doclist_n):
    """消解一条出处，返回 (是否可信, 说明)"""
    if not src:
        return False, "空出处"
    # ① 定额子目编码（如 10-167 / 9-17）
    codes = re.findall(r"\b\d{1,2}-\d{1,3}\b", src)
    if codes:
        for c in codes:
            ok = quota_has(c)
            if ok is None:
                return False, "定额库不可读，无法消解 %s" % c
            if not ok:
                return False, "定额库查无此子目编号 %s（疑似凭记忆编造）" % c
        return True, "定额库实查 %s 存在" % "/".join(codes)
    # ② 定额库总量口径（15206 条 / 15206 唯一编码）
    m = re.search(r"(\d{5})\s*条\s*/\s*(\d{5})\s*唯一编码", src)
    if m:
        cc = quota_counts()
        if cc is None:
            return False, "定额库不可读，无法消解总/唯一编码数"
        if str(cc[0]) != m.group(1) or str(cc[1]) != m.group(2):
            return False, "定额库实际 %d 条 / %d 唯一编码，与正文 %s/%s 不符" % (cc[0], cc[1], m.group(1), m.group(2))
        return True, "定额库实查 %d 条 / %d 唯一编码，与正文一致" % cc
    # ③ 定额库字段
    m = re.search(r"`(\w+)`\s*字段", src)
    if m:
        ok = has_column(m.group(1))
        if ok is None:
            return False, "定额库不可读，无法消解字段 %s" % m.group(1)
        return (ok, "定额库 quota_items.%s %s" % (m.group(1), "存在" if ok else "不存在"))
    # ④ 册数（vols / 11 册）
    if "vols" in src or "11 册" in src:
        n = volume_count()
        if n is None:
            return False, "定额库不可读，无法消解册数"
        if n != 11:
            return False, "定额库实际 %d 册，与正文 11 册不符" % n
        return True, "定额库实查 %d 册，与正文一致" % n
    # ⑤ 规范库份数唯一权威
    if "doclist" in src:
        if doclist_n is None:
            return False, "doclist 未跑通"
        if doclist_n != "37":
            return False, "doclist 实查 %s 份，与正文 37 不符" % doclist_n
        return True, "doclist 实查 %s 份，与正文一致" % doclist_n
    if "clauses.json" in src:
        return (os.path.exists(CLAUSES), "clauses.json %s" % ("存在" if os.path.exists(CLAUSES) else "缺失"))
    if "三铁律" in src:
        return ("三铁律" in skill_text, "回 SKILL.md 三铁律节")
    if src in HUMAN_SOURCES:
        return True, "人工来源（白名单）：%s" % src
    return False, "出处不可消解且不在人工来源白名单：%s" % src


def codes_unit_prices(codes):
    """取被引子目在库内的基价集合（用于数字级回源）"""
    out = {}
    for c in codes:
        r = _q("SELECT unit_price FROM quota_items WHERE item_code=?", (c,))
        if r is not None and r[0] is not None:
            out[c] = float(r[0])
    return out


def check_numbers(row):
    """**数字级回源**：这一步才是真的"逐条回源"。

    只有"编码存在"不够 —— 曾出现 G2 写「消防沟槽 308.05 vs 给排水螺纹 570.60」，
    编码 9-17 / 10-167 都真实存在、测试全绿，但库内基价其实是 281.01 / 529.15，
    308.05/570.60 是另一口径（综合单价）的旧快照值 —— **数字错、编码对，最容易被放过**。

    规则：
      · 行内所有 ≥10 的小数（形如 x.xx）= 单价，必须能在被引子目的库内 unit_price 中找到；
      · 行内出现的「N.NN 倍」必须等于被引子目基价的真实比值（容差 0.02）。
    """
    # 编码提取范围 = 整行（出处 + 反常识事实 + 正确做法）。
    # ⚠ 2026-09-17：原实现只扫「出处」列 —— G3 的出处是总量口径
    #   （15206 条/15206 唯一编码）、编码写在「反常识事实」列（10-382 / 10-383），
    #   于是整条被跳过，**正文引用的编码其存在性无人校验**。
    #   （总量口径本身另由 resolve_source ② 回库实查守住，不在本函数职责内。）
    whole = " ".join(str(row.get(k, "") or "") for k in ("出处", "反常识事实", "正确做法"))
    cited = re.findall(r"\b\d{1,2}-\d{1,3}\b", whole)
    if not cited:
        return True, "无子目编码，跳过数字级校验"
    cited = sorted(set(cited))
    prices = codes_unit_prices(cited)
    # ⚠ 引用的编码必须**逐个**存在 —— codes_unit_prices 会静默丢掉查不到的码，
    #   于是「9-17 / 99-999」这类**半真半假**的引用会被放过（只要有一个查得到）。
    missing = [c for c in cited if c not in prices]
    if missing:
        return False, "引用子目 %s 在库内查不到（疑似凭记忆编造）" % missing
    if not prices:
        return False, "被引子目 %s 在库内查不到基价" % cited
    vals = set(round(v, 2) for v in prices.values())

    text = row.get("反常识事实", "") + row.get("正确做法", "")
    nums = [float(x) for x in re.findall(r"\d+\.\d{2}", text)]
    bad = [n for n in nums if n >= 10 and round(n, 2) not in vals]
    if bad:
        return False, ("行内单价 %s 与被引子目 %s 的库内基价 %s 不符"
                       % (bad, cited, sorted(vals)))

    ratios = [float(x) for x in re.findall(r"(\d+\.\d{2})\s*倍", text)]
    if ratios:
        vs = sorted(vals)
        real = max(vs) / min(vs) if len(vs) > 1 else None
        if real is None:
            return False, "行内写了倍数 %s，但被引子目基价只有一个，算不出比值" % ratios
        if abs(ratios[0] - real) > 0.02:
            return False, "行内倍数 %.2f 与库内实值 %.2f 不符" % (ratios[0], real)
        return True, "数字级回源通过（基价 %s，倍数 %.2f 实算一致）" % (sorted(vals), real)
    return True, "数字级回源通过（基价 %s）" % sorted(vals)


def main():
    print("=" * 68)
    print("Gotchas（易错点）节验收 | 条数要求 ≥ %d" % MIN_ROWS)
    print("=" * 68)

    t(os.path.exists(SKILL), "SKILL.md 存在")
    if not os.path.exists(SKILL):
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    s = io.open(SKILL, encoding="utf-8").read()
    t(ANCHOR in s, "存在 %s 节" % ANCHOR)

    block = extract_block(s)
    t(bool(block.strip()), "Gotchas 节非空")

    header, rows = parse_rows(block)
    print("  实测：表头 %s，数据行 %d 条" % (header, len(rows)))
    t(len(rows) >= MIN_ROWS, "条数 ≥ %d（实际 %d）" % (MIN_ROWS, len(rows)))
    t(header == ["#", "反常识事实", "正确做法", "出处"], "表头四列命名正确：%s" % header)

    # 编号连续且唯一（G1..Gn）
    ids = [r.get("#", "") for r in rows]
    t(ids == ["G%d" % i for i in range(1, len(rows) + 1)],
      "编号连续唯一 G1..G%d" % len(rows))

    # 无空格子 + 每格有实质内容
    empties = [(r.get("#"), k) for r in rows for k in ("反常识事实", "正确做法", "出处")
               if len(r.get(k, "")) < 2]
    t(not empties, "无空/过短单元格（%s）" % (empties or "无"))

    # 反常识事实必须"看起来反常识"——含否定或对比标记，比"XX 是 YY"更像坑
    weak = [r["#"] for r in rows
            if not re.search(r"不|≠|非|必须|禁止|先|一律|跨|重|错|漏|只取", r.get("反常识事实", ""))]
    t(not weak, "每条 反常识事实 均含否定/强约束标记（弱者：%s）" % (weak or "无"))

    # 位置哨兵：Gotchas 必须在执行入口之前（agent 动手前就该看到）
    i_got = s.find(ANCHOR)
    i_entry = s.find(NEXT_ANCHOR)
    t(i_got > 0 and i_entry > 0 and i_got < i_entry,
      "位置哨兵：Gotchas 位于「%s」之前（先看坑再动手）" % NEXT_ANCHOR)

    # ---- 逐条回源消解 ----
    doclist_n = doclist_ok()
    print("  doclist 实查份数 = %s" % doclist_n)
    bad_rows = []
    for r in rows:
        ok, why = resolve_source(r.get("出处", ""), s, doclist_n)
        if not ok:
            bad_rows.append("%s <%s>：%s" % (r.get("#"), r.get("出处", ""), why))
        else:
            print("    %s 出处可溯源：%s" % (r["#"], why))
    t(not bad_rows, "逐条出处可消解（不可消解：%s）" % (bad_rows or "无"))

    # ---- 数字级回源：编码对不等于数字对（曾放过 308.05/570.60 这种旧快照值）----
    num_bad = []
    for r in rows:
        ok, why = check_numbers(r)
        if not ok:
            num_bad.append("%s：%s" % (r.get("#"), why))
        else:
            print("    %s 数字级：%s" % (r["#"], why))
    t(not num_bad, "逐条数字级回源（不符：%s）" % (num_bad or "无"))

    # ---- 反向哨兵：检查器必须真的会判 FAIL ----
    empty_block = "## 易错点（Gotchas）\n\n（暂无）\n\n## 执行入口\n"
    _, r0 = parse_rows(extract_block(empty_block, ANCHOR, NEXT_ANCHOR))
    t(len(r0) < MIN_ROWS, "反向：空 Gotchas 节必须判条数不足")

    fake_src_block = ("| # | 反常识事实 | 正确做法 | 出处 |\n|---|---|---|---|\n"
                      "| G1 | 不存在的事实 | 不做 | 99-999 |\n")
    _, r1 = parse_rows(extract_block("## 易错点（Gotchas）\n" + fake_src_block + "\n## 执行入口\n",
                                     ANCHOR, NEXT_ANCHOR))
    t(r1 and not resolve_source(r1[0]["出处"], s, doclist_n)[0],
      "反向：编造的定额编码 99-999 必须消解失败")

    fake_row = {"出处": "9-17 / 10-167", "反常识事实": "消防沟槽 999.99 vs 给排水螺纹 888.88（**1.85 倍**）"}
    t(not check_numbers(fake_row)[0], "反向：编码真实但单价编造，数字级回源必须判失败")
    fake_row2 = {"出处": "9-17 / 10-167", "反常识事实": "基价 281.01 vs 529.15（**9.99 倍**）"}
    t(not check_numbers(fake_row2)[0], "反向：倍数与库内实值不符必须判失败")
    t(check_numbers({"出处": "9-17 / 10-167",
                     "反常识事实": "基价 281.01 vs 529.15（**1.88 倍**）"})[0],
      "反向哨兵自身可信：真实数字判为通过（t() 未写反）")

    # G3 型：出处是总量口径、编码写在正文列 —— 正文编码也必须校验存在性
    t(not check_numbers({"出处": "15206 条/15206 唯一编码",
                         "反常识事实": "「制作」「安装」是两个独立编码（如 10-382 / 99-999）"})[0],
      "反向：正文列（非出处列）编造的编码 99-999 必须判失败")
    t(not check_numbers({"出处": "9-17 / 10-167",
                         "反常识事实": "另有 99-998 也是同径项"})[0],
      "反向：半真半假引用（9-17 真 + 99-998 假）必须判失败，不得只看查得到的那个")
    t(check_numbers({"出处": "15206 条/15206 唯一编码",
                     "反常识事实": "「制作」「安装」是两个独立编码（如 10-382 / 10-383）"})[0],
      "反向哨兵自身可信：G3 型真实正文编码判为通过（t() 未写反）")

    t(not resolve_source("", s, doclist_n)[0], "反向：空出处必须判失败")
    t(not resolve_source("凭经验", s, doclist_n)[0], "反向：白名单外出处必须判失败")
    t(not resolve_source("99999 条/99999 唯一编码", s, doclist_n)[0],
      "反向：定额库总量口径与库不符（99999/99999）必须判失败")
    t(resolve_source("15206 条/15206 唯一编码", s, doclist_n)[0],
      "反向哨兵自身可信：真实总量口径判为通过（t() 未写反）")
    t(resolve_source("荣民项目复盘", s, doclist_n)[0],
      "反向哨兵自身可信：白名单出处判为通过（t() 未写反）")

    print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
