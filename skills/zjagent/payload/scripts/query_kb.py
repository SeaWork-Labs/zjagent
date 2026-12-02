#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 规范库检索脚本（v1.5.0）

【为什么必须用脚本，不能直接读 json】
  规范库 kb/rules.json 4.9MB / kb/clauses.json 7.9MB，整文件读进上下文既不现实也浪费。
  本脚本在库内过滤，只返回 Top-N 条带出处的命中结果，单次输出控制在 ~2k tokens。

【硬规范】
  - 每条结果必带"标准号 + 条款号"，供呈现期引用消解校验（无出处即判幻觉）
  - 检索策略：先 AND（全部关键词）→ 无命中再降级 OR（任一关键词），降级时明确提示

用法：
  python query_kb.py clause  "综合单价 风险"            # 检索条款原文
  python query_kb.py clause  "变更" --doc GBT50500-2024 # 限标准
  python query_kb.py clause  "3.1.2" --no 3.1.2 --doc GBT50500-2024   # 精确定位
  python query_kb.py rule    "不应 计算" --obligation prohibited
  python query_kb.py redline "防火阀"                    # 红线判定卡
  python query_kb.py qditem  "镀锌钢管"                  # 清单项
  python query_kb.py doclist                             # 列出全部 37 份标准

通用参数：
  -n / --top N      返回条数，默认 10
  --full            不截断长句（默认截断 140 字）

【退出码（v1.15.2 起分层）】
  0 = 有命中；2 = **检索落空**（已入缺口台账，须人工介入，不得当成"规范里没有规定"）；
  1 = 知识层缺失（规范库文件不存在，属环境不完整，必须停下装库）；
  3 = 用法/参数错误；4 = 执行异常（无法判定，须人工复核）。
  为什么必须分层：argparse 用法错误默认码就是 2、Python 崩溃默认码是 1 ——
  与业务码撞车后，"漏写关键词"与"查无此条"在返回值层面完全不可区分。
  （`3` 与 `4` 是 v1.15.2 新增；`1` 沿用 `load()` 既有的"库文件缺失"语义，不改。）
"""
import argparse
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
KB = os.path.join(SKILL, "规范库")

RULES = os.path.join(KB, "kb", "rules.json")
CLAUSES = os.path.join(KB, "kb", "clauses.json")
CARDS = os.path.join(KB, "cards", "红线判定卡.json")
DOCUMENTS = os.path.join(KB, "kb", "documents.json")   # v1.15.3：落空诊断要读它

MAXLEN = 140

# 退出码（v1.15.2 分层）
RC_OK, RC_LAYER, RC_MISS, RC_USAGE, RC_ERROR = 0, 1, 2, 3, 4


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
    """延迟加载 memory/gap_auto.py。找不到返回 None —— 检索本身必须照常工作。"""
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
    """落空就地记一条缺口 + 打一行留痕。返回 status（供三态对照验收）。"""
    g = _gap_auto()
    if g is None:
        return "no-module"
    return g.note(asset_type=asset_type, missing_item=missing_item)

# 加载结果缓存（同一次进程内复用；脚本一次跑完即退出，不做跨进程缓存以免脏数据）
_cache = {}


MISSING_HELP = {
    "rules": "规范规则库（rules.json）",
    "clauses": "条款原文库（clauses.json）",
    "cards": "红线判定卡（cards/红线判定卡.json）",
}


def load(path, key):
    """加载知识文件；文件缺失时按三铁律『拿不准就停』显式报 🔴 缺口并退出(1)，
    绝不返回空列表假装『无命中』——分享版不含原文层，空结果会被误读成『规范里没有规定』。"""
    if key in _cache:
        return _cache[key]
    if not os.path.exists(path):
        sys.stderr.write(
            "🔴 缺口/阻断\n"
            "  缺 %s：%s\n"
            "  下一步：挂载「完整数据库包」（见《数据库获取与挂载指引.md》），或改用计价体系解读层\n"
            "  现停在检索入口，不替你猜、不返回空结果充数。\n"
              % (MISSING_HELP.get(key, key), path)
        )
        sys.exit(RC_LAYER)
    t0 = time.time()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    _cache[key] = data
    if os.environ.get("QUERY_KB_VERBOSE"):
        sys.stderr.write("[load %s %.2fs %d 条]\n" % (key, time.time() - t0, len(data)))
    return data


def _hit(text, kws, mode):
    """mode='and' 全部命中；mode='or' 任一命中"""
    if not text:
        return 0
    n = sum(1 for k in kws if k in text)
    if mode == "and":
        return len(kws) if n == len(kws) else 0
    return n


def _short(s, full):
    if full or not s:
        return s or ""
    s = s.replace("\n", " ").strip()
    return s if len(s) <= MAXLEN else s[:MAXLEN] + "…"


def _norm(s):
    """标准号归一：去连字符/空格/下划线，统一大写。用于对照 documents.json。"""
    return (s or "").upper().replace("-", "").replace(" ", "").replace("_", "")


def load_docs():
    """读标准清单（43 条，很小，可整读）。

    **读不到就返回 {} —— 诊断层不许拖垮检索。**
    检索是本职，诊断是旁路；旁路拿到空表时诊断会退化成保守说法，
    绝不能因为读文档清单失败就让"查条文"这件事本身报错。
    """
    try:
        with open(DOCUMENTS, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {}
    items = raw if isinstance(raw, list) else list(raw.values())
    idx = {}
    for d in items:
        if not isinstance(d, dict):
            continue
        for k in (d.get("doc"), d.get("name")):
            if k:
                idx[_norm(k)] = d
    return idx


def _out(lines, n_total, mode_used, degraded, doc=None, kws=None):
    """打印检索结果。返回 True = 有命中 / False = 空。

    **返回布尔是 v1.15.2 的改动**：旧版落空时只打印「（无命中）」然后 `return`，
    调用链一路 return 到底 ⇒ **退出码 0**。于是"查无此条"与"查到了"在返回值上
    完全不可区分 —— 调用方（agent）既无法程序化判断，也就无法据此记缺口，
    只能靠"记得去看输出里有没有（无命中）"这种人工判读。

    **v1.15.3 追加**：落空时不再只回一句"先换同义词"，改为**三级诊断 + 替代路径**。
    见 `diagnose_miss()` 的注释。
    """
    if not lines:
        print("（无命中）")
        if degraded:
            print("提示：已尝试 AND/OR 两种模式均无结果，请换关键词。")
        diagnose_miss(doc, kws)
        return False
    head = "命中 %d 条，显示 %d 条" % (n_total, len(lines))
    if degraded:
        head += "  ⚠️ AND 模式无命中，已降级为 OR（结果相关度较低，请人工判断）"
    print(head)
    print("-" * 78)
    for ln in lines:
        print(ln)
    return True


def diagnose_miss(doc, kws):
    """落空三级诊断（v1.15.3 / F10）。

    【为什么必须分三级】
    检索落空其实是三件性质完全不同的事，**补救动作也完全不同**：

      L1 标准在库 + 条文已抽  → 是关键词没对上，换词有用
      L2 标准在库 + 条文未抽  → 换词**完全无用**，得先补原件做抽取
      L3 标准**不在库**       → 换词**完全无用**，得先取得标准

    而旧版对这三种情况输出**逐字相同**（都只说一句"先换同义词"）。
    对 L2 / L3，那是纯浪费；更糟的是，这个"你再去试试"的暗示，
    正是把人推向 **"试累了，就编一个看上去像真的"** 的那一步
    —— 也就是本框架立身之本那条根因链的**最后一环**。

    分不清 L1/L2/L3 的代价，就是"拿不准就停"停在了错的地方。
    """
    docs = load_docs()
    print("   " + "─" * 66)

    lvl, why = None, None
    if not doc:
        lvl = "L0"
        print("   🔎 诊断 L0：本次**未限定标准号**，无法判定是「关键词没对上」还是「库里没有」")
        print("      → 先用 `--doc <标准号>` 限定；或用 `doclist` 看库里到底有哪 37 份")
    else:
        d = docs.get(_norm(doc))
        if d is None:
            lvl = "L3"
            print("   🔎 诊断 L3：**该标准不在库内**（`documents.json` 里没有 `%s`）" % doc)
            print("      → 换关键词**没有用**，别在这上面耗 —— 库外的标准，检索永远不会命中")
        else:
            n_rules = d.get("n_rules") or 0
            st = d.get("status") or ""
            if n_rules <= 0 or st == "pending_ocr":
                lvl = "L2"
                print("   🔎 诊断 L2：**标准在库，但条文尚未抽取**")
                print("      库内条目：%s ｜ 状态：%s ｜ 已抽条款：%s 条"
                      % (d.get("name") or doc, st or "(未标)", n_rules))
                print("      → 换关键词**没有用**：这本的条文一条都没进库，不是词的问题")
            else:
                lvl = "L1"
                print("   🔎 诊断 L1：标准在库、条文已抽（%s 条），**是本条/本关键词没匹配上**" % n_rules)
                print("      → 换同义词、放宽关键词，或用 `--doc %s --no <条款号>` 精确定位" % doc)

    # 替代路径 —— 这一段是真正掐断"只能编一个"的地方
    print("   " + "─" * 66)
    print("   🚧 拿不准就停：**此处不得凭印象补一个条款号**。三条替代路径，按优先级选一条：")
    if lvl == "L1":
        print("      ① 换关键词 / 用精确定位再查一轮；仍无，按下面 ② ③")
        print("      ② 改引**其他已入库**的等效标准里能支撑同一结论的条文（先用 doclist 看有哪些）")
        print("      ③ 不引条文：把依据降级为「按现场实际做法」并写明**无规范依据可溯**")
    else:
        print("      ① **先补库**：取得该标准原文 → 按《规范库使用说明》抽取入 `kb/` → 再引用")
        print("          （注：`规范库/raw/` 当前为空，框架内**没有**原文可查，只能外部取得）")
        print("      ② 改引**已入库**的等效标准（如电气验收可用 GB55024-2022 等，先 doclist 确认）")
        print("      ③ 不引条文：依据降级为「按现场实际做法」，并写明**无规范依据可溯**")
    print("   …已按 🔴 缺口入台账（asset_type=kb），补齐后可回查。")
    return lvl


def _dedup(scored, keyfn):
    """源 json 存在整行重复（抽取时同一条款被写入多次），按内容指纹去重"""
    seen, out = set(), []
    for s, r in scored:
        fp = keyfn(r)
        if fp in seen:
            continue
        seen.add(fp)
        out.append((s, r))
    return out


def search(records, kws, builder, top, full, doc=None, keyfn=None):
    """通用检索：先 AND，无命中降级 OR；结果按内容指纹去重"""
    pool = records
    if doc:
        d = doc.upper().replace("-", "").replace(" ", "")
        pool = [r for r in pool if (r.get("doc") or r.get("标准号") or "").upper()
                .replace("-", "").replace(" ", "") == d]
        if not pool:
            # 退化为模糊匹配标准号
            pool = [r for r in records if d in (r.get("doc") or r.get("标准号") or "").upper()
                    .replace("-", "").replace(" ", "")]

    scored = []
    for r in pool:
        s = _hit(builder(r), kws, "and")
        if s:
            scored.append((s, r))
    mode = "AND"
    if not scored and len(kws) > 1:
        mode = "OR"
        for r in pool:
            s = _hit(builder(r), kws, "or")
            if s:
                scored.append((s, r))

    scored.sort(key=lambda x: -x[0])
    if keyfn:
        before = len(scored)
        scored = _dedup(scored, keyfn)
        scored = scored[:top * 3]   # 去重后仍保留足够候选
    return scored, mode


# ---------- 各子命令 ----------
def cmd_clause(a):
    data = load(CLAUSES, "clauses")
    kws = a.query
    kw_key = " ".join(kws) or (a.no or "?")     # 记缺口用的检索词
    if a.no:  # 精确条款号优先
        hits = [r for r in data if r.get("no") == a.no and
                (not a.doc or (r.get("doc") or "").upper().replace("-", "").replace(" ", "")
                 == a.doc.upper().replace("-", "").replace(" ", ""))]
        # 精确模式同样去重（源数据存在整行重复）
        seen, uniq = set(), []
        for r in hits:
            fp = (r.get("doc"), r.get("no"), (r.get("text") or "")[:80])
            if fp in seen:
                continue
            seen.add(fp); uniq.append(r)
        hits = uniq
        lines = []
        for r in hits[:a.top]:
            lines.append("[%s %s] （第%s章 %s）\n    %s" % (
                r.get("doc"), r.get("no"), r.get("chapter_no"), r.get("chapter_title") or "",
                _short(r.get("text"), a.full)))
            if r.get("qd"):
                lines.append("    清单项: %s" % _short(str(r["qd"]), a.full))
        if not _out(lines, len(hits), "EXACT", False, doc=a.doc, kws=({a.no} if a.no else None)):
            # 精确条款号查不到 = 典型"幻觉引用"或库未收录，就地记缺口
            note_gap("kb", "%s%s" % (a.doc + " " if a.doc else "", a.no))
            return RC_MISS
        return RC_OK

    if a.kind:
        data = [r for r in data if r.get("kind") == a.kind]
    scored, mode = search(data, kws, lambda r: (r.get("text") or "") + " " + str(r.get("qd") or ""),
                          a.top, a.full, a.doc,
                          keyfn=lambda r: (r.get("doc"), r.get("no"), (r.get("text") or "")[:80]))
    lines = []
    for s, r in scored[:a.top]:
        tag = "清单项" if r.get("kind") == "qd_item" else ("条文" if r.get("kind") == "clause" else "节")
        lines.append("[%s %s] %s（第%s章 %s）\n    %s" % (
            r.get("doc"), r.get("no"), tag, r.get("chapter_no"), r.get("chapter_title") or "",
            _short(r.get("text"), a.full)))
    if not _out(lines, len(scored), mode, mode == "OR", doc=getattr(a, "doc", None), kws=(a.query if getattr(a, "query", None) else None)):
        note_gap("kb", kw_key)
        return RC_MISS
    return RC_OK


def cmd_rule(a):
    data = load(RULES, "rules")
    if a.obligation:
        data = [r for r in data if r.get("obligation") == a.obligation]
    scored, mode = search(data, a.query,
                          lambda r: "%s %s %s" % (r.get("sentence") or "", r.get("condition") or "",
                                                  r.get("clause") or ""),
                          a.top, a.full, a.doc,
                          keyfn=lambda r: (r.get("doc"), r.get("clause"), (r.get("sentence") or "")[:80]))
    lines = []
    for s, r in scored[:a.top]:
        lines.append("[%s %s] obligation=%s\n    条件: %s\n    规定: %s" % (
            r.get("doc"), r.get("clause"), r.get("obligation"),
            _short(r.get("condition") or "—", a.full), _short(r.get("sentence"), a.full)))
    if not _out(lines, len(scored), mode, mode == "OR", doc=getattr(a, "doc", None), kws=(a.query if getattr(a, "query", None) else None)):
        note_gap("kb", " ".join(a.query))
        return RC_MISS
    return RC_OK


def cmd_redline(a):
    obj = load(CARDS, "cards")
    data = obj["cards"] if isinstance(obj, dict) else obj
    if a.type:
        data = [r for r in data if r.get("类型") == a.type]
    scored, mode = search(data, a.query,
                          lambda r: "%s %s %s" % (r.get("行为句") or "", r.get("条件") or "",
                                                  r.get("标准号") or ""),
                          a.top, a.full, a.doc,
                          keyfn=lambda r: (r.get("标准号"), r.get("条款号"), (r.get("行为句") or "")[:80]))
    lines = []
    for s, r in scored[:a.top]:
        lines.append("[%s] %s %s %s\n    条件: %s\n    红线: %s" % (
            r.get("id"), r.get("标准号"), r.get("条款号"), r.get("类型"),
            _short(r.get("条件") or "—", a.full), _short(r.get("行为句"), a.full)))
    if not _out(lines, len(scored), mode, mode == "OR", doc=getattr(a, "doc", None), kws=(a.query if getattr(a, "query", None) else None)):
        note_gap("kb", " ".join(a.query))
        return RC_MISS
    return RC_OK


def cmd_qditem(a):
    data = load(CLAUSES, "clauses")
    data = [r for r in data if r.get("kind") == "qd_item"]
    scored, mode = search(data, a.query,
                          lambda r: "%s %s" % (r.get("text") or "", r.get("qd") or ""),
                          a.top, a.full, a.doc,
                          keyfn=lambda r: (r.get("doc"), r.get("no"), (r.get("text") or "")[:80]))
    lines = []
    for s, r in scored[:a.top]:
        lines.append("[%s %s] 清单项 %s\n    %s" % (
            r.get("doc"), r.get("no"), _short(str(r.get("qd") or ""), a.full),
            _short(r.get("text"), a.full)))
    if not _out(lines, len(scored), mode, mode == "OR", doc=getattr(a, "doc", None), kws=(a.query if getattr(a, "query", None) else None)):
        note_gap("kb", " ".join(a.query))
        return RC_MISS
    return RC_OK


def cmd_doclist(a):
    data = load(CLAUSES, "clauses")
    import collections
    cnt = collections.Counter(r.get("doc") for r in data)
    cards = load(CARDS, "cards")
    card_list = cards["cards"] if isinstance(cards, dict) else cards
    cc = collections.Counter(r.get("标准号") for r in card_list)
    print("规范库共 %d 份标准（条款 %d 条 / 红线卡 %d 张）" % (len(cnt), len(data), len(card_list)))
    print("-" * 78)
    for doc, n in cnt.most_common():
        print("  %-34s 条款 %5d 条   红线卡 %4d 张" % (doc, n, cc.get(doc, 0)))
    return RC_OK


def main():
    ap = _UsageParser(description="规范库检索（禁止整文件读取 json）")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_UsageParser)

    def add(name, helptext):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("query", nargs="*", help="关键词，空格分隔（多词默认 AND，无命中降级 OR）")
        p.add_argument("-n", "--top", type=int, default=10)
        p.add_argument("--full", action="store_true", help="不截断长句")
        p.add_argument("--doc", default=None, help="限定标准号，如 GBT50500-2024")
        return p

    p = add("clause", "检索条款原文")
    p.add_argument("--no", default=None, help="精确条款号，如 3.1.2")
    p.add_argument("--kind", default=None, choices=["clause", "article", "qd_item"])

    p = add("rule", "检索义务性规则（应/不应/必须…）")
    p.add_argument("--obligation", default=None,
                   choices=["shall", "prohibited", "mandatory", "optional", "recommended", "not_recommended"])

    p = add("redline", "检索红线判定卡（禁止/必须）")
    p.add_argument("--type", default=None, choices=["禁止", "必须"])

    add("qditem", "检索清单项")
    sub.add_parser("doclist", help="列出全部标准及条款数")

    a = ap.parse_args()
    try:
        if not os.path.isdir(KB):
            print("❌ 找不到规范库目录: %s" % KB)
            return RC_LAYER
        if a.cmd == "doclist":
            return cmd_doclist(a)
        if not a.query:
            print("❌ 请给关键词，例如: python query_kb.py clause 综合单价 风险")
            return RC_USAGE
        # 归一化关键词：允许 `clause "综合单价 风险"` 这种带引号整体传参的写法。
        # 否则 nargs="*" 会把整串当一个关键词，AND 必落空且 len(kws)==1 不触发 OR 降级，
        # 直接输出"无命中"——比报错更危险（会让人误以为规范里没这条）。
        a.query = [k for tok in a.query for k in tok.split() if k]
        if not a.query:
            print("❌ 请给关键词，例如: python query_kb.py clause 综合单价 风险")
            return RC_USAGE
        return {"clause": cmd_clause, "rule": cmd_rule, "redline": cmd_redline,
                "qditem": cmd_qditem}[a.cmd](a)
    except SystemExit:
        raise
    except Exception as e:                                       # noqa: BLE001
        traceback.print_exc()
        sys.stderr.write("❌ 规范库检索执行异常（%s: %s）—— 无法判定，须人工复核（退出码 %d）\n"
                         % (type(e).__name__, e, RC_ERROR))
        return RC_ERROR


if __name__ == "__main__":
    sys.exit(main())
