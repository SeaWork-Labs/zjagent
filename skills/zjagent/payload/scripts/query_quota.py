#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 江苏2014安装定额检索脚本（v1.5.0）

【硬规范 1 · 四元组必带】
  每条结果必须返回 (册号, 章/节, 适用地区, 定额版本)，缺一不可。
  跨册同名清单项（如"镀锌钢管 DN100"在第9册消防和第10册给排水都有，同径不同价
  实测基价 281.01 vs 529.15，差 1.88 倍），没有册号就无法分流 —— 册号不是装饰，是判定依据。

【硬规范 2 · 成对子目要全取】
  全库实测 **15206 条子目 = 15206 个唯一编码（无重码）**。
  「制作」与「安装」是**两个独立编码**（如 10-382 制作 / 10-383 安装），
  清单要"制作及安装"时必须两码都套，只套一码会静默漏掉一半造价。
  防旧库：若同码真出现多行，本脚本返回**全部**并标 *N，提示疑为幽灵行。

【硬规范 3 · 不整表读取】
  定额库 30MB，禁止把整表读进上下文。本脚本在 SQL 层过滤，只回 Top-N。

用法：
  python query_quota.py vol                              # 列出 11 个分册
  python query_quota.py search "镀锌钢管 沟槽"            # 按名称检索（多词 AND→OR 降级）
  python query_quota.py search "风管" --vol 7 -n 5        # 限第 7 册
  python query_quota.py code 7-240                       # 精确查编码（同码多行时全部返回）
  python query_quota.py code 9-17 --detail               # 带人材机明细
  python query_quota.py volmap 030109001                 # 清单编码 → 应套册（标准 4/9/12 位均可）
  python query_quota.py volmap 2010                      # 项目自编编码 → 给不出册号，则给降级指引

【v1.15.2 · 检索落空不再"死路"】

真实项目的清单**几乎全用项目自编编码**（DK20110041 全 21 个工作表约 1400 条都是），
而映射表只收录 GB50856 标准前缀（0301~0312）。旧版落空只打印「（无匹配）」
+ 把 12 条标准映射重复列一遍 —— agent 看到的是"查不到"，**不知道"那该怎么定册"**；
而 A1 断言又硬性要求每条清单项填 `volume_evidence`，
于是形成：**工具查不到 → 断言逼着填 → 只能凭感觉填**。这正是"自述即通过"的温床。

现在落空时分两步：
  F8-2 先判**编码形态**（标准 / 疑似标准但表缺 / 项目自编），三种情形处置完全不同；
  F8-1 再给**结构化降级指引**（三条替代判据，按可靠性排序）+ 明示"停在定册，不猜"。
  F9-1 同时把这次落空**就地记入缺口台账**（见 memory/gap_auto.py），不问不等。

【退出码（v1.15.2 起分层）】
  0 = 查到；2 = **落空**（已入缺口台账，须人工介入，不得当成"库里没有规定"）；
  3 = 用法/参数错误；4 = 执行异常（无法判定，须人工复核）。
  为什么必须分层：argparse 用法错误默认码就是 2、Python 崩溃默认码是 1 ——
  与"落空=2"撞车后，"漏写参数"与"查无此条"在返回值层面完全不可区分。

参数：
  -n / --top N      默认 10
  --vol N           限册号（1-11）
  --detail          带出人工/材料/机械费
"""
import argparse
import os
import re
import sqlite3
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
DEFAULT_DB = os.path.join(SKILL, "定额库", "江苏2014安装定额_精确版.db")
DB = os.environ.get("JS2014_QUOTA_DB") or DEFAULT_DB

# 退出码（v1.15.2 分层）：必须错开 argparse 默认的 2 与 Python 崩溃的 1，
# 否则"漏写参数"与"检索落空"在返回值层面不可区分。
RC_OK, RC_MISS, RC_USAGE, RC_ERROR = 0, 2, 3, 4


class _UsageParser(argparse.ArgumentParser):
    """用法/参数错误单独退出码 3（v1.15.2 分层）。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        sys.exit(RC_USAGE)


# ---------- 缺口自动落库（v1.15.2 / F9-1）----------
_GAP_MOD = None
_GAP_TRIED = False


def _gap_auto():
    """延迟加载 memory/gap_auto.py。

    找不到就返回 None —— 分享版若剥离 memory/，**检索本身必须照常工作**，
    不能因为旁路能力缺失把主流程带走。
    """
    global _GAP_MOD, _GAP_TRIED
    if _GAP_TRIED:
        return _GAP_MOD
    _GAP_TRIED = True
    try:
        mem = os.path.join(SKILL, "memory")
        if mem not in sys.path:
            sys.path.insert(0, mem)
        import gap_auto as _g
        _GAP_MOD = _g
    except Exception as e:                                       # noqa: BLE001
        sys.stderr.write("⚠️ 缺口自动记录不可用（%s: %s），检索结果不受影响\n"
                         % (type(e).__name__, e))
    return _GAP_MOD


def note_gap(asset_type, missing_item):
    """落空就地记一条缺口 + 打一行留痕。返回 status（供测试做三态对照）。

    **退出码与留痕都不依赖它** —— 写库失败只影响这一行提示，不影响检索结论。
    """
    g = _gap_auto()
    if g is None:
        return "no-module"
    return g.note(asset_type=asset_type, missing_item=missing_item)


def con_ro():
    if not os.path.exists(DB):
        print("❌ 定额库不存在: %s" % DB)
        print("   可用环境变量 JS2014_QUOTA_DB 指定路径")
        sys.exit(1)
    # 注意：Windows 中文路径不能用 file: URI 百分号编码，直接传字符串
    c = sqlite3.connect(str(DB))
    c.execute("PRAGMA query_only = ON")   # 只读保护，杜绝误写
    c.row_factory = sqlite3.Row
    return c


def vol_meta(con):
    """册号 → (册号, 册名, 地区, 版本)"""
    m = {}
    for r in con.execute("SELECT volume_id, volume_code, volume_name, edition, region FROM volumes"):
        code = r["volume_code"] or ""
        num = code.split(".")[-1].replace("C", "") if "." in code else ""
        m[r["volume_id"]] = {"num": num, "name": r["volume_name"],
                             "region": r["region"], "edition": r["edition"]}
    return m


def warn_no_section(con):
    """库内 section_name 若全空，四元组里的『节』这一维永远缺失。
    必须显式说一次：静默省略会让每条结果看着四段齐全，实际少一个定位维度。"""
    try:
        n = con.execute("SELECT COUNT(*) FROM quota_items WHERE section_name IS NOT NULL"
                        " AND TRIM(section_name)<>''").fetchone()[0]
    except Exception as e:
        sys.stderr.write("⚠️ 无法判定 section_name 是否为空(%s: %s)，四元组定位精度未知\n"
                         % (type(e).__name__, e))
        return
    if n == 0:
        print("⚠️ 本库 section_name 全为空 —— 四元组中的『节』缺失，定位精度只到章"
              "（子目编码仍唯一，不影响计价结果）")


def fmt_quad(meta, volume_id, chapter=None, section=None):
    """格式化四元组：册号 / 章·节 / 地区 / 版本"""
    v = meta.get(volume_id, {})
    ch = " / ".join([x for x in (chapter, section) if x]) or "—"
    return "册C%s(%s) · %s · %s · %s" % (
        v.get("num", "?"), v.get("name", "?"), ch,
        v.get("region", "?"), v.get("edition", "?"))


def where_kws(cols, kws, mode):
    """构造 SQL：AND 模式全词命中；OR 模式任一命中"""
    if mode == "and":
        conds, params = [], []
        for k in kws:
            conds.append("(" + " OR ".join("%s LIKE ?" % c for c in cols) + ")")
            params += ["%%%s%%" % k] * len(cols)
        return " AND ".join(conds), params
    conds, params = [], []
    for k in kws:
        conds.append("(" + " OR ".join("%s LIKE ?" % c for c in cols) + ")")
        params += ["%%%s%%" % k] * len(cols)
    return " OR ".join(conds), params


def cmd_vol(a):
    con = con_ro()
    print("江苏2014安装定额 · 共 11 册")
    print("-" * 90)
    rows = con.execute(
        "SELECT v.volume_id, v.volume_code, v.volume_name, v.discipline, v.edition, v.region,"
        " (SELECT COUNT(*) FROM quota_items q WHERE q.volume_id=v.volume_id) cnt"
        " FROM volumes v ORDER BY CAST(replace(v.volume_code,'CJS14-C','') AS INTEGER)")
    for r in rows:
        print("  第%-2s册  %-26s %-10s 子目 %5d 条   [%s / %s]" % (
            (r["volume_code"] or "").split(".")[-1].replace("C", ""),
            r["volume_name"], r["discipline"] or "", r["cnt"], r["region"], r["edition"]))
    tot = con.execute("SELECT COUNT(*) FROM quota_items").fetchone()[0]
    uni = con.execute("SELECT COUNT(DISTINCT item_code) FROM quota_items").fetchone()[0]
    print("-" * 90)
    print("  合计子目 %d 条 / 唯一编码 %d 个 / 多行编码 %d 个（一码一行，>1 即幽灵行须剔除）" % (tot, uni, tot - uni))
    con.close()
    return RC_OK


def cmd_search(a):
    con = con_ro()
    meta = vol_meta(con)
    cols = ["full_name", "main_name", "spec_description", "size_range", "work_content", "item_code"]
    kws = a.query
    vol_sql, vol_par = "", []
    if a.vol:
        vol_sql = "AND volume_id = ?"
        vol_par = ["JS14-C%s" % a.vol]

    def run(mode):
        w, p = where_kws(cols, kws, mode)
        sql = ("SELECT item_code, volume_id, chapter_name, section_name, full_name, main_name,"
               " unit, unit_price, labor_cost, material_cost, machinery_cost, size_range"
               " FROM quota_items WHERE (%s) %s ORDER BY item_code LIMIT ?" % (w, vol_sql))
        return con.execute(sql, p + vol_par + [a.top * 4]).fetchall()

    rows = run("and")
    mode = "AND"
    if not rows and len(kws) > 1:
        rows = run("or")
        mode = "OR"

    if not rows:
        print("🔴 缺口：定额库无命中 —— 先换同义词，再放宽册号限制。")
        print("   注意：『库里查不到』≠『定额里没有』—— 不得据此当作无需计价。")
        # v1.15.2（F9-1）：落空**就地**记缺口，不问不等。
        #   旧设计靠文档提醒"记得跑 gap"，实测连续 5 周 gap_log 为 0 条 ——
        #   观察器挂在"需要养成新习惯"的位置等于没有。
        note_gap("quota", " ".join(kws))
        con.close()
        return RC_MISS

    # 一码一行校验：统计每个编码在本库的子目数（>1 = 旧库列错位幽灵行）
    codes = list(set(r["item_code"] for r in rows))
    ph = ",".join("?" * len(codes))
    dupmap = dict((r["item_code"], r["c"]) for r in con.execute(
        "SELECT item_code, COUNT(*) c FROM quota_items WHERE item_code IN (%s) GROUP BY item_code" % ph,
        codes))

    warn_no_section(con)
    head = "命中 %d 条（显示 %d 条）" % (len(rows), min(len(rows), a.top))
    if mode == "OR":
        head += "  ⚠️ AND 无命中，已降级 OR，相关度较低请人工判断"
    print(head)
    print("=" * 92)
    for r in rows[:a.top]:
        n = dupmap.get(r["item_code"], 1)
        flag = "  *%d ⚠️幽灵行" % n if n > 1 else ""
        print("[%s]%s" % (r["item_code"], flag))
        print("    %s" % (r["full_name"] or r["main_name"] or ""))
        print("    四元组: %s" % fmt_quad(meta, r["volume_id"], r["chapter_name"], r["section_name"]))
        if r["size_range"]:
            print("    规格档: %s" % r["size_range"])
        print("    单位 %-8s 基价 %s 元   (人工 %s / 材料 %s / 机械 %s)" % (
            r["unit"], r["unit_price"], r["labor_cost"], r["material_cost"], r["machinery_cost"]))
        if n > 1:
            print("    ⚠️ 该编码有 %d 条子目（制作/安装成对），必须逐条计价，不可只取第一条" % n)
        print("-" * 92)
    con.close()
    return RC_OK


def cmd_code(a):
    con = con_ro()
    meta = vol_meta(con)
    rows = con.execute("SELECT * FROM quota_items WHERE item_code=? ORDER BY rowid", (a.code,)).fetchall()
    if not rows:
        print("🔴 缺口：定额库无此编码 %s —— 请核对编码形态（册号-序号，如 10-167）。" % a.code)
        note_gap("quota", a.code)     # v1.15.2 / F9-1：查无此码也是缺口，就地记
        con.close()
        return RC_MISS
    if len(rows) > 1:
        print("⚠️ 该编码有 %d 条子目（一码应一行，>1 为旧库列错位幽灵行），须先剔除幽灵行再计价：" % len(rows))
    warn_no_section(con)
    print("=" * 92)
    for i, r in enumerate(rows, 1):
        print("[%s] 第 %d/%d 条" % (a.code, i, len(rows)))
        print("  名称    : %s" % (r["full_name"] or ""))
        if r["main_name"]:
            print("  主名    : %s" % r["main_name"])
        print("  四元组  : %s" % fmt_quad(meta, r["volume_id"], r["chapter_name"], r["section_name"]))
        if r["size_range"]:
            print("  规格档  : %s" % r["size_range"])
        print("  单位    : %s     基价: %s 元" % (r["unit"], r["unit_price"]))
        print("  人材机  : 人工 %s / 材料 %s / 机械 %s  | 管理费 %s / 利润 %s" % (
            r["labor_cost"], r["material_cost"], r["machinery_cost"], r["mgmt_fee"], r["profit"]))
        if r["work_content"]:
            print("  工作内容: %s" % str(r["work_content"])[:120])
        if a.detail:
            mats = con.execute(
                "SELECT mat_name, mat_unit, mat_qty, mat_price FROM material_details"
                " WHERE item_code=? ORDER BY id LIMIT 12", (a.code,)).fetchall()
            if mats:
                print("  --材料明细 (前12)--")
                for m in mats:
                    print("     %-28s %-6s %-10s × %s 元" % (
                        (m["mat_name"] or "")[:28], m["mat_unit"], m["mat_qty"], m["mat_price"]))
            machs = con.execute(
                "SELECT mach_name, mach_qty, mach_price FROM machinery_details"
                " WHERE item_code=? ORDER BY id LIMIT 8", (a.code,)).fetchall()
            if machs:
                print("  --机械明细 (前8)--")
                for m in machs:
                    print("     %-28s %-10s × %s 元" % (
                        (m["mach_name"] or "")[:28], m["mach_qty"], m["mach_price"]))
        if i < len(rows):
            print("-" * 92)
    print("=" * 92)
    print("提醒：基价 = 人工+材料+机械+管理费(人工×39%)+利润(人工×14%)，"
          "是定额编制期取定费率，≠清单综合单价。")
    con.close()
    return RC_OK


def std_shape(con):
    """从库内**实查**标准清单编码的形态（v1.15.2 / F8-2），不硬编码位数。

    为什么回源实查：本项目有过"凭旧版记忆写死规范位数/章节号/份数"的血债。
    标准编码长什么样就记在库里（`boq_codes` 全 9 位、首位全 '0'；`boq_categories` 全 6 位），
    问库比背 GB50856 的位数可靠 —— 库一更新，判据自动跟着走，不会失配。
    """
    try:
        rows = con.execute(
            "SELECT DISTINCT boq_code FROM boq_codes WHERE boq_code IS NOT NULL").fetchall()
    except sqlite3.Error:
        return None
    codes = [r[0] for r in rows if r[0]]
    if not codes:
        return None
    return {"lens": sorted({len(c) for c in codes}),
            "firsts": sorted({c[0] for c in codes}),
            "n": len(codes)}


def classify_prefix(prefix, shape, mapped):
    """判编码形态：三种情形的处置**完全不同**（v1.15.2 / F8-2）。

    返回 (形态, 说明)。形态取值：
      mapped_std        —— 前 4 位在映射表内（正常命中路径，一般走不到这里）
      std_table_missing —— 形如标准编码但映射表未收录 ⇒ 该**补表**，不是该走兜底
      project_custom    —— 不符合标准编码形态 ⇒ 属项目自编，该走降级指引

    为什么必须先分流：旧版一律打印「（无匹配）」，
    "表收录不全（补表就行）"与"编码非标（得换判据定册）"被压成同一个信号，
    使用者既不知道该补表，也不知道该换什么办法。
    """
    dig = re.sub(r"\D", "", prefix or "")
    if not dig:
        return ("project_custom", "不含数字，无法按编码形态判定")
    if shape is None:
        # 库内没有标准编码样本可比对 ⇒ 不敢断言是标准还是自编，保守归为自编
        return ("project_custom", "库内无标准编码样本可比对，形态无法判定")
    if dig[0] in shape["firsts"] and len(dig) >= 4:
        p4 = dig[:4]
        if p4 in mapped:
            return ("mapped_std", "前 4 位 %s 在映射表内" % p4)
        return ("std_table_missing",
                "首位与标准编码一致（'%s'）且长度 ≥4，但前 4 位 %s 未被映射表收录"
                % (dig[0], p4))
    return ("project_custom",
            "标准编码首位为 '%s'，本条首位为 '%s' ⇒ 不是 GB50856 标准编码"
            % ("/".join(shape["firsts"]), dig[0]))


def cmd_volmap(a):
    con = con_ro()
    prefix = (a.prefix or "").strip()
    if not prefix:
        print("❌ 缺清单编码/前缀")
        con.close()
        return RC_USAGE

    mapped = [r["boq_prefix"] for r in con.execute(
        "SELECT boq_prefix FROM boq_volume_map ORDER BY boq_prefix")]
    span = "%s~%s" % (min(mapped), max(mapped)) if mapped else "空"

    def hit(p):
        return con.execute(
            "SELECT boq_prefix, volume_id, volume_name FROM boq_volume_map"
            " WHERE boq_prefix LIKE ? ORDER BY boq_prefix", ("%s%%" % p,)).fetchall()

    rows, how = hit(prefix), "原样前缀"
    dig = re.sub(r"\D", "", prefix)
    if not rows and len(dig) >= 4:
        # v1.15.2：整条清单编码（9 / 12 位）在旧版**必然落空** ——
        #   库内只存 4 位专业码，而 `'0301' LIKE '030101001%'` 为假。
        #   真实项目里 agent 常直接贴整条编码，这层"按前 4 位专业码"的兜底能救回一大片。
        rows, how = hit(dig[:4]), "前 4 位专业码 %s" % dig[:4]

    if rows:
        print("清单编码 %s → 应套册（按%s匹配）：" % (prefix, how))
        for r in rows:
            num = (r["volume_id"] or "").replace("JS14-C", "")
            print("   %-8s → 第%s册 %s" % (r["boq_prefix"], num, r["volume_name"]))
        con.close()
        return RC_OK

    # ---- 落空：判形态 → 给结构化降级指引 → 就地记缺口（F8-2 + F8-1 + F9-1）----
    shape = std_shape(con)
    vols = con.execute(
        "SELECT volume_code, volume_name FROM volumes ORDER BY volume_code").fetchall()
    con.close()

    kind, why = classify_prefix(prefix, shape, mapped)
    print("🔴 缺口：清单编码 %s 不在标准映射表内（表内共 %d 条：%s）"
          % (prefix, len(mapped), span))
    print("   形态判定：%s" % why)

    if kind == "std_table_missing":
        print("   ⇒ 属「**疑似标准编码但映射表收录不全**」—— 该**补表**，不是该走兜底")
        print("   下一步：① 回 GB50856 附录核对该专业码属哪一册；"
              "② 把 (前缀 → 册) 补进 boq_volume_map；③ 本条已入缺口台账")
    else:
        print("   ⇒ 属「**项目自编编码**」（真实项目基本都用这种，本工具命中率天然低）")
        print("   下一步（按可靠性排序；选定后**必须写进 volume_evidence**，不得凭感觉填）：")
        print("     ① 清单所属**工作表名 / 目录名** —— 最稳（人写的、有语义），如「2 给排水工程」")
        print("     ② **专业信号词** —— 给水/排水/采暖/生活/雨水/污水→第10册；"
              "消防/喷淋/消火栓→第9册；通风/空调/风管→第7册")
        print("     ③ **连接方式反推** —— 沟槽→消防主流；给排水库内只有螺纹")
        print("     ④ 仍定不了 → 回问用户（**一次一问**，不抛清单）")
        print("   参考 · 本库 11 册：%s" % " ｜ ".join(
            "%s%s" % ((v["volume_code"] or "").split(".")[-1].replace("C", ""), v["volume_name"])
            for v in vols))
    print("   现停在定册，**不猜**。")
    note_gap("boq_prefix", prefix)      # v1.15.2 / F9-1
    return RC_MISS


def main():
    ap = _UsageParser(description="江苏2014安装定额检索（四元组必带 / 成对子目）")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_UsageParser)

    sub.add_parser("vol", help="列出 11 个分册与子目数")

    p = sub.add_parser("search", help="按名称检索子目")
    p.add_argument("query", nargs="+")
    p.add_argument("-n", "--top", type=int, default=10)
    p.add_argument("--vol", default=None, help="限册号 1-11")

    p = sub.add_parser("code", help="精确查编码（全部返回；>1 即幽灵行）")
    p.add_argument("code")
    p.add_argument("--detail", action="store_true", help="带人材机明细")

    p = sub.add_parser("volmap", help="清单编码前缀 → 册号")
    p.add_argument("prefix")

    a = ap.parse_args()
    try:
        return {"vol": cmd_vol, "search": cmd_search, "code": cmd_code,
                "volmap": cmd_volmap}[a.cmd](a)
    except SystemExit:
        raise           # 业务结论 0/2 与用法错误 3 原样透出，不吞
    except Exception as e:                                       # noqa: BLE001
        traceback.print_exc()
        sys.stderr.write("❌ 定额检索执行异常（%s: %s）—— 无法判定，须人工复核（退出码 %d）\n"
                         % (type(e).__name__, e, RC_ERROR))
        return RC_ERROR


if __name__ == "__main__":
    sys.exit(main())
