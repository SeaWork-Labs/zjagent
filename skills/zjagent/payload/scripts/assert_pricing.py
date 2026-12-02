#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 组价红线程序化断言（v1.5.0 · P1-1）

【为什么要把红线做成代码，而不是写在 SKILL.md 里】
  纯提示约束会在长对话/上下文压缩中被悄悄吃掉，数值类规则靠"提醒"失败率很高。
  本脚本把五条红线变成可执行的硬断言：不过就是不过，退出码非 0。

【五条断言】
  A1 跨册同名分流 —— 每条清单必须有册号判定 + 定册依据；同名项跨册须显式确认；
                    **并交叉核验「子目真身册」与「清单声明册」**（v1.15.1 补，见下）
  A2 成对子目完整性 —— 「制作」与「安装」是**两个独立编码**（非重码，见 G3），清单要
                    "制作及安装"时两码都须计价，只套一码静默漏一半造价
                    （10-382 制作 537.24 + 10-383 安装 457.27 = 994.51）；
                    确实只做一侧的须显式声明 quota_scope，不得默认省略
  A3 系数按册分档 —— 系数必须带 (册号, 适用区间, 出处)，缺出处判定为 ❌（不得臆测）
  A4 计量单位换算 —— 单价单位 ≠ 工程量单位时，必须有换算系数与换算说明
  A5 基价≠综合单价 —— 综合单价不得直接等于定额库 unit_price（那是编制期基价）

【A1 为什么要补核验层（v1.15.1）】
  旧版 A1 只查两件事：`volume` 填没填、`volume_evidence` 空不空。四组对照实证
  （同一清单项 + 子目 10-164，库内真身册 volume_id = JS14-C10）：
      声明 C10 + 依据「给排水表→第10册，螺纹连接」 → ✅ 通过
      声明 C1  + 依据「随便填」                     → ✅ 通过
      声明 C7  + 依据「风管册，与本清单专业无关」    → ✅ 通过
      声明 C10 + 依据（留空）                       → ❌ 阻断
  ⇒ 旧版拦的是"忘填"，不是"填错"；`volume` 是**自述字段**，不是**核验字段**。
  核验层用库内 `quota_items.volume_id`（实测 10-164→JS14-C10、9-17→JS14-C9）
  交叉比对：不一致且依据未写「借用」→ ❌ 阻断；写了「借用」→ ⚠️ 留痕待人工确认。

【退出码（v1.15.1 起分层，业务结论与自身故障不再撞车）】
  0 = 全部通过        1 = 存在 ❌ 阻断项     2 = 只有 ⚠️ 警告
  3 = 用法/参数错误   4 = 断言自身执行异常（无法判定，须人工复核）
  ⚠ 旧版只有 0/1/2，与 argparse 默认的用法错误码 2、Python 崩溃码 1 撞车：
    漏写 --input 会得到「退出码 2 + 空输出」，与「有 4 条警告」在返回值上无法区分。

【用法】
  python assert_pricing.py check  --input 组价结果.json
  python assert_pricing.py cite   --doc GBT50500-2024 --no 3.1.2      # 引用消解（单条）
  python assert_pricing.py dup    7-240                                # 查编码形态与成对子目
  python assert_pricing.py unit   --from 10m --to m                    # 单位换算校验

【输入 JSON 结构】
{
  "items": [{
    "name": "镀锌钢管 DN100 沟槽连接",
    "boq_code": "030901001001",
    "volume": 9,                                   // A1 册号（清单**实际所属**册，
                                                   //     不是子目所属册；跨册借用时两者不同）
    "volume_evidence": "清单编码前9位 030901001",    // A1 定册依据（必填）；
                                                   //     跨册借用须写明「借用」二字，否则 A1 核验层判 ❌
    "quota_codes": ["9-17"],
    "quota_names": {                               // 可选：逐码列出子目全名，供人工核对档位
      "9-17": ["镀锌钢管安装(沟槽式管件连接) 公称直径(mm以内) 100"]
    },
    "quota_scope": null,                           // A2：默认按「制作及安装」要求成对完整；
                                                   //     确实只做一侧时填 "仅制作" / "仅安装"
    "qty": 250.0, "qty_unit": "m",
    "price": 30.81, "price_unit": "m",             // A4
    "conversion": null,                            // A4 单位不一致时必填
    "coefficients": [                              // A3
      {"name": "超高费", "volume": 9, "range": "5~12m", "value": 1.10,
       "source": "第9册册说明"}
    ],
    "citations": [{"doc": "GBT50500-2024", "no": "3.1.6"}]   // 引用消解
  }]
}
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
DEFAULT_DB = os.path.join(SKILL, "定额库", "江苏2014安装定额_精确版.db")
DB = os.environ.get("JS2014_QUOTA_DB") or DEFAULT_DB
CLAUSES = os.path.join(SKILL, "规范库", "kb", "clauses.json")
CARDS = os.path.join(SKILL, "规范库", "cards", "红线判定卡.json")

OK, WARN, FAIL = "✅", "⚠️", "❌"


def _unit_factor(quota_unit, price_unit):
    """定额单位 → 清单单价单位 的换算因子。

    返回 (factor, convertible)：
      factor      —— 1 个定额单位 = factor 个 price_unit（如 10m→m 为 10）
      convertible —— 基础单位一致才可换算；不一致返回 False，由调用方决定如何处理

    【为什么必须有这个函数】
    定额普遍按 10m / 100m / 10m² / 100kg 计量，清单按 m / m² / kg。
    A5 原先只做 `abs(price - unit_price) < 0.01` 数值直比，于是
    "把库内基价 529.15 元/10m 直接 ÷10 = 52.92 元/m 当综合单价" 这种错，
    因为 52.92 与 529.15 相差十几倍，断言判定"不相等"而静默放行。
    —— 单位不一致恰恰是最容易犯该错的场景，原实现在该场景下 100% 失效。
    修法：先归一到定额单位再比较（52.92 × 10 = 529.2 ≈ 529.15 → 应报警）。
    """
    qu, pu = (quota_unit or "").strip(), (price_unit or "").strip()
    if not qu or not pu:
        return 1.0, False
    if qu == pu:
        return 1.0, True
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(.+)$", qu)
    if not m:
        # 定额单位无数量前缀且不等于清单单位（如 t vs kg、台 vs 套），不敢猜
        return 1.0, False
    return float(m.group(1)), (m.group(2).strip() == pu)


def con_ro():
    if not os.path.exists(DB):
        print("%s 定额库不存在: %s" % (FAIL, DB)); sys.exit(1)
    c = sqlite3.connect(str(DB))
    c.execute("PRAGMA query_only = ON")
    c.row_factory = sqlite3.Row
    return c


def quota_rows(con, code):
    """返回该编码的**全部**子目（绝不 LIMIT 1）。

    ⚠ 2026-09-16 回 WORD 原文核实：全库已是 **一码一行**（15206 行 = 15206 唯一编码）。
    保留"不 LIMIT 1"是**防御**——旧库曾出现「同码两行」的列错位幽灵行。
    """
    return con.execute(
        "SELECT full_name, unit, unit_price, volume_id, chapter_name, section_name,"
        " work_mode"
        " FROM quota_items WHERE item_code=? ORDER BY rowid", (code,)).fetchall()


def paired_codes(con, code):
    """找同一子目的「制作 / 安装」对码，返回 (对码列表, 本码 work_mode)。

    依据（铁律 23）：**「制作」与「安装」是两个独立编码**，不是同一编码的两行。
    WORD 定额表是「先制作块、后安装块」，偏移量 = 该表档位个数、**不固定**
    （7-240→7-241 偏 1；1-1403→1-1405 偏 2），所以**不能用 ±1 硬推**。
    可靠判据 = 同 volume_id 内 full_name 去掉「制作/安装」后相同、work_mode 相反。
    """
    r0 = con.execute("SELECT volume_id, full_name, work_mode FROM quota_items"
                     " WHERE item_code=? ORDER BY rowid LIMIT 1", (code,)).fetchone()
    if not r0:
        return [], ""
    vol = r0["volume_id"]
    wm = (r0["work_mode"] or "").strip()
    if wm not in ("制作", "安装"):
        return [], wm
    base = (r0["full_name"] or "").replace("制作", "").replace("安装", "").strip()
    opp = "安装" if wm == "制作" else "制作"
    out = []
    for r in con.execute("SELECT item_code, full_name FROM quota_items"
                         " WHERE volume_id=? AND work_mode=? ORDER BY item_code",
                         (vol, opp)):
        if (r["full_name"] or "").replace("制作", "").replace("安装", "").strip() == base:
            out.append(r["item_code"])

    def _dist(c):
        """码位就近度：先按册内序号差，再按册号差。"""
        def n(x):
            a, _, b = x.partition("-")
            try:
                return int(a), int(b)
            except ValueError:
                return 0, 0
        ca, cb = n(c)
        ka, kb = n(code)
        return abs(cb - kb) + 1000 * abs(ca - ka)

    # ⚠ full_name 丢了「档位」维 ⇒ 同册同名可能命中多个候选，
    #   只能按码位就近**推定**（WORD 表是逐档位「制作→安装」相邻排的），
    #   精确配对须回 WORD 表头按档位对齐 —— 故返回值带"是否唯一"信息由调用方如实标注。
    out.sort(key=_dist)
    return out, wm


def _tail_name(s, n=8):
    """取子目名尾部关键词供人读（成对子目是『制作/安装』，关键看尾词）。
    必须先剥掉规格括号段（周长(mm) / 直径(mm) 等），否则从尾部硬截会截出
    'mm) 制作' 这种半截词——成对子目提示就看不出到底是制作还是安装。"""
    s = re.sub(r"[（(][^）)]*[)）]", " ", s or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s[-n:] if len(s) > n else s


def _vol_key(v):
    """册号归一为纯数字串：10 / "10" / "C10" / "JS14-C10" 一律 → "10"。
    两侧（清单声明的 volume 与库内 volume_id）都用它归一后再比，避免因
    int/str、带不带 C 前缀而误判为「不一致」。"""
    s = str(v if v is not None else "").strip().upper()
    s = s.replace("JS14-C", "").replace("C", "")
    return s.strip()


def quota_volume(con, code):
    """取子目**真身**所属册号（库内 volume_id，形如 JS14-C10），归一为纯数字串。
    查不到（编码不存在 / 库无该列）返回 None —— 由 A2 去报"编码不存在"，此处不重复报。"""
    try:
        r = con.execute("select volume_id from quota_items where item_code=?",
                        (code,)).fetchone()
    except sqlite3.Error:
        return None
    if not r or not r[0]:
        return None
    return _vol_key(r[0]) or None


# ---------- 单条引用消解 ----------
def resolve_citation(doc, no):
    """在 clauses.json 精确命中 (标准号, 条款号)。未命中即判幻觉。"""
    if not os.path.exists(CLAUSES):
        return None, "clauses.json 不存在"
    with open(CLAUSES, "r", encoding="utf-8") as f:
        data = json.load(f)
    d = (doc or "").upper().replace("-", "").replace(" ", "")
    for r in data:
        rd = (r.get("doc") or "").upper().replace("-", "").replace(" ", "")
        if rd == d and r.get("no") == no:
            return r, None
    return None, "未命中"


def resolve_redline(doc, no):
    if not os.path.exists(CARDS):
        return None
    with open(CARDS, "r", encoding="utf-8") as f:
        obj = json.load(f)
    cards = obj["cards"] if isinstance(obj, dict) else obj
    d = (doc or "").upper().replace("-", "").replace(" ", "")
    for r in cards:
        if (r.get("标准号") or "").upper().replace("-", "").replace(" ", "") == d and r.get("条款号") == no:
            return r
    return None


# ---------- 五条断言 ----------
def check_items(path):
    # ⚠ 类型分支必须写在调用**之前**（v1.15.1 修）。
    #   旧写法：`items = data.get("items", data if isinstance(data, list) else [])`
    #   把 isinstance 分支塞进 `.get()` 的**默认参数**里 —— 而 `data.get` 这个属性访问
    #   在 list 上**先**抛 AttributeError，默认值表达式根本求不到 ⇒
    #   「兼容裸数组」是一个**永不可达的分支**：裸数组输入直接崩，
    #   退出码 1 还冒充"有阻断"，使用者以为库里有问题，其实是脚本自己崩了。
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("items") or []
    else:
        print("%s 输入格式错误：应为 {\"items\": [...]} 或裸数组，实为 %s"
              % (FAIL, type(data).__name__))
        sys.exit(3)
    if not items:
        print("%s 输入为空（items 为空数组，无法判定任何一条红线）" % FAIL)
        sys.exit(1)

    con = con_ro()
    n_fail = n_warn = 0
    by_name = {}

    print("组价红线断言 · 共 %d 条清单项" % len(items))
    print("=" * 86)

    for idx, it in enumerate(items, 1):
        name = it.get("name", "(未命名)")
        print("\n[%d] %s" % (idx, name))
        fails, warns = [], []

        # ---- A1 跨册同名分流 ----
        vol = it.get("volume")
        evi = it.get("volume_evidence")
        if vol is None:
            fails.append("A1 跨册分流: 未定册号，同名清单跨册同径不同价（实测差 1.88 倍）")
        elif not evi:
            fails.append("A1 跨册分流: 有册号但无定册依据（应为清单编码前9位 / 专业信号词 / 连接方式）")
        else:
            vol_k = _vol_key(vol)
            print("   %s A1 册号 C%s，依据: %s" % (OK, vol_k, evi))
            # 同名归一去空白后再比：旧版逐字比，'镀锌钢管 DN100' 与 '镀锌钢管DN100'
            # 差一个空格就漏检（2026-10-14 实证：告警不触发、退出码 0）。
            key = re.sub(r"\s+", "", name or "").strip()
            by_name.setdefault(key, set()).add(vol_k)
            if len(by_name[key]) > 1:
                warns.append("A1 同名项 '%s' 出现在多个册（%s），请确认是否为不同部位/专业"
                             % (name or key,
                                sorted(by_name[key],
                                       key=lambda x: int(x) if x.isdigit() else 999)))
            # ---- A1 核验层（v1.15.1 补）：子目真身册 ↔ 清单声明册 ----
            # ⚠ 旧版到此为止：只查「volume 填没填 + 依据空不空」，而 volume 是**自述字段**。
            #   四组对照实证（子目 10-164 真身册 volume_id=JS14-C10）：
            #     声明 C10 + 依据「给排水表→第10册」        → ✅
            #     声明 C1  + 依据「随便填」                  → ✅
            #     声明 C7  + 依据「风管册，与本清单专业无关」 → ✅
            #     声明 C10 + 依据（留空）                    → ❌
            #   ⇒ 旧版拦的是"忘填"，不是"填错"。下面把自述字段变成可交叉核验字段。
            #   注：本 for 是 A1 的**局部**循环，`continue` 只跳过本子目的册号核验，
            #       不会吞掉后面 A2~A5 的检查（与 A2 那个共用大循环的 continue 不同）。
            for _c in (it.get("quota_codes") or []):
                _real = quota_volume(con, _c)
                if not _real or _real == vol_k:
                    continue                    # 编码不存在 → 交给 A2 报错；一致 → 放行
                _detail = "子目 %s 真身属第%s册，清单声明第%s册" % (_c, _real, vol_k)
                if "借用" in (evi or ""):
                    warns.append("A1 跨册借用已声明：%s —— 借用事实须由用户确认后留痕" % _detail)
                else:
                    fails.append(
                        "A1 跨册核验: %s —— 声明册与子目真身册不一致，且依据未写「借用」。"
                        "要么改正册号，要么把跨册借用理由写进 volume_evidence 并显式写明「借用」"
                        % _detail)

        # ---- A2 成对子目完整性 ----
        # ⚠ 2026-09-17 语义升级：旧判据是「同码多行 ⇒ 须逐条计价」。而全库已是一码一行
        #   （15206 行 = 15206 唯一编码，data_quality 全 ok），`len(rows) > 1` **恒为假** ⇒
        #   A2 永远走 else 打印"单条子目"、从不拦截 —— 名为红线，实为死规则。
        #   真实违规模式是**成对子目只套一码**：「制作」「安装」是两个独立编码，
        #   10-382 制作 537.24 套了、10-383 安装 457.27 没套 ⇒ 合价 994.51 变 537.24，少 46%。
        codes = list(it.get("quota_codes") or [])
        scope = (it.get("quota_scope") or "").strip()
        if not codes:
            # ⚠ 缺输入必须留痕（v1.15.1 补，与 A4/A5 口径统一）。
            #   旧版此处 `for code in codes` 直接空转 —— 输出里 A2 一行不见，
            #   而这恰是最严重的情形：清单项没套任何子目 = 这笔钱根本没算。
            #   （v1.15.1 三态验收器把"A2 缺输入静默"暴露出来后一并修掉。）
            fails.append("A2 缺数据: 未给 quota_codes —— 无子目即无组价依据，禁止输出结论"
                         "（清单项若确为不计价项，须显式说明理由）")
        # ⚠ 多条红线共用一个 for 循环 —— **除『数据缺失无法继续』外一律不许 continue**。
        #   实证：A2 曾对「非成对子目」提前 continue，把后面的 A5 一起吞掉，
        #   于是 10-167（work_mode 为空→非成对）的「基价当综合单价」用例反而被放行，
        #   连『合规项放行』的断言也成了假通过（A5 压根没跑）。
        for code in codes:
            rows = quota_rows(con, code)
            if not rows:
                fails.append("A2 定额编码 %s 在库中不存在" % code)
                continue                      # 允许：无数据，后续检查无意义
            # L1 幽灵行防御：一码多行 = 旧库列错位幽灵行，须剔除
            if len(rows) > 1:
                fails.append(
                    "A2 幽灵行: %s 库中有 %d 条（%s）—— 一码应一行；『同码多行』是旧库"
                    "列错位产生的幽灵行（data_quality='ghost'），须剔除，不可与真身同时计价"
                    % (code, len(rows),
                       " / ".join(_tail_name(r["full_name"]) for r in rows)))
                continue                      # 允许：数据已污染，停止该项检查
            # L3 显式豁免：本项确实只做一侧（成品甲供只安装等），须书面声明不得默认省略
            if scope in ("仅制作", "仅安装"):
                print("   %s A2 %s 已显式声明『%s』，豁免成对校验" % (OK, code, scope))
            else:
                # L2 成对完整性：mates 是**候选集**（full_name 丢档位维，同册同 base 常
                #    有多档），故判据取「至少一个对码已套」；档位对齐是另一层问题，不在此拦。
                mates, wm = paired_codes(con, code)
                if wm not in ("制作", "安装") or not mates:
                    print("   %s A2 %s 非成对子目" % (OK, code))
                else:
                    hit = [m for m in mates if m in codes]
                    if hit:
                        print("   %s A2 %s 成对子目完整（本码「%s」档，已配 %s）"
                              % (OK, code, wm, " / ".join(hit)))
                    else:
                        opp = "安装" if wm == "制作" else "制作"
                        fails.append(
                            "A2 成对子目: %s 是「%s」档，其「%s」档 %s 未出现在本项 quota_codes —— "
                            "清单写『制作及安装』时两码都要套，只套一码静默漏一半造价。"
                            "若本项确实只做一侧（成品甲供等），须在清单项显式加 "
                            "\"quota_scope\": \"仅%s\"，不得默认省略"
                            % (code, wm, opp, " / ".join(mates[:3]), wm))

            # ---- A5 基价≠综合单价（顺便查）----
            price = it.get("price")
            if os.environ.get("ASSERT_DEBUG"):
                sys.stderr.write("[DBG] code=%s price=%r rows=%d ups=%s\n"
                                 % (code, price, len(rows), [r["unit_price"] for r in rows]))
            if price is not None:
                pu = it.get("price_unit")
                for r in rows:
                    try:
                        up = float(r["unit_price"])
                        p = float(price)
                        hit, why = False, ""
                        # ① 单位一致且数值完全相同（原检查，保留）
                        if abs(p - up) < 0.01:
                            hit, why = True, "数值与库内基价完全相同"
                        # ② 单位归一后比较（P0 修复）
                        #    定额按 10m/100m/10m² 计量、清单按 m/m² 时，
                        #    "基价÷倍数 当综合单价"数值上与原基价差十几倍，只做直比会静默放过。
                        # sqlite3.Row 不支持 .get()，且缺列时抛 IndexError —— 缺单位则不折算
                        try:
                            qu = r["unit"]
                        except (IndexError, KeyError):
                            qu = None
                        factor, ok = _unit_factor(qu, pu)
                        if ok and factor != 1.0:
                            norm = p * factor
                            if abs(norm - up) <= max(0.01 * factor, abs(up) * 0.002):
                                hit = True
                                why = ("按 %s→%s 折算后 %.2f 与库内基价 %.2f 一致（相对偏差 %.3f%%）"
                                       % (qu, pu, norm, up,
                                          (abs(norm - up) / up * 100) if up else 0.0))
                        if hit:
                            # 注意：文案里的百分号必须写成 %%，否则 % 格式化会抛
                            # ValueError: unsupported format character，导致断言静默失效
                            fails.append(
                                "A5 基价≠综合单价: %s 综合单价 %s%s —— %s。"
                                "基价是编制期取定费率（人工×39%%管理+人工×14%%利润），"
                                "综合单价须按锁定口径（人工+机械）×44%%/14%% 另行计算"
                                % (code, price, (" 元/%s" % pu) if pu else "", why))
                        else:
                            # ⚠ 必须打印「已校验」——否则 A5 通过与被跳过在输出上无法区分。
                            #   实证：上版 A2 对「非成对子目」提前 continue，把 A5 整段吞掉，
                            #   而 A5 通过时不打印任何东西 ⇒ 缺陷无痕，靠断言才抓出来。
                            print("   %s A5 %s 综合单价 %s%s ≠ 库内基价 %.2f（不同源，合规）"
                                  % (OK, code, price, (" 元/%s" % pu) if pu else "", up))
                    except (TypeError, ValueError) as e:
                        # 断言本身出错绝不能静默 —— 静默 = 虚假的安全感
                        fails.append("A5 断言执行异常(%s: %s)，无法判定，须人工复核"
                                     % (type(e).__name__, e))
            else:
                # ⚠ 缺输入必须留痕（v1.15.1 补）。旧版此处**静默跳过**：输出里 A5 一行不见，
                #   末尾却照报「阻断 0 条」—— 读者以为五条红线都过了，实际只跑了 4 条。
                #   实证（2026-10-14 对照）：同一份清单项去掉 price 字段，A1/A2/A3/A4 都在、
                #   A5 消失，而结论仍是「阻断 0 条 / 警告 4 条」，从输出看不出 A5 没参与。
                #   A5 自己的注释写着"必须打印『已校验』否则通过与被跳过无法区分"——
                #   作者防住了「跑通不留痕」，没防住「没跑不留痕」。此处补上。
                #   与 A4 的缺字段处理保持一致（A4 会 warns.append）。
                if not any("A5 未校验" in w for w in warns):
                    warns.append("A5 未校验: 缺 price（综合单价），"
                                 "『基价≠综合单价』本条未执行，不得当作已通过")

        # ---- A3 系数按册分档 ----
        for cf in it.get("coefficients", []):
            cname = cf.get("name", "?")
            if cf.get("volume") is None:
                fails.append("A3 系数分档: '%s' 未标册号（各册起算高度/基数/系数全不同）" % cname)
            if not cf.get("range"):
                fails.append("A3 系数分档: '%s' 未标适用区间（如 5~12m）" % cname)
            src = cf.get("source")
            if not src:
                fails.append("A3 系数分档: '%s' 无出处 —— 系数入规则库前必须标册号+区间+出处，"
                             "无出处标『待核实』，不得臆测" % cname)
            elif src == "待核实":
                warns.append("A3 '%s' 出处为『待核实』，正式报价前须落实" % cname)
        if not it.get("coefficients"):
            print("   %s A3 未使用系数" % OK)
        elif not any("A3" in f for f in fails):
            print("   %s A3 系数均带册号/区间/出处" % OK)

        # ---- A4 计量单位换算 ----
        pu, qu = it.get("price_unit"), it.get("qty_unit")
        if pu and qu and pu != qu:
            conv = it.get("conversion")
            if not conv:
                fails.append("A4 单位换算: 单价单位『%s』≠ 工程量单位『%s』，未给换算系数 —— "
                             "合价=单价×工程量 之前必须先校验单位" % (pu, qu))
            else:
                print("   %s A4 单位换算 %s→%s，系数 %s" % (OK, pu, qu, conv))
        elif pu and qu:
            print("   %s A4 单位一致（%s）" % (OK, pu))
        else:
            warns.append("A4 缺 price_unit 或 qty_unit，无法校验单位")

        # ---- 引用消解 ----
        for c in it.get("citations", []):
            doc, no = c.get("doc"), c.get("no")
            row, err = resolve_citation(doc, no)
            if row:
                print("   %s 引用消解: [%s %s] 命中 —— %s" % (
                    OK, doc, no, (row.get("text") or "")[:60]))
            else:
                fails.append("引用消解: [%s %s] %s —— 未命中即判幻觉，不得作为结论输出"
                             % (doc, no, err or ""))

        for w in warns:
            print("   %s %s" % (WARN, w)); n_warn += 1
        for f in fails:
            print("   %s %s" % (FAIL, f)); n_fail += 1

    print("\n" + "=" * 86)
    print("断言结果：❌ 阻断 %d 条 / ⚠️ 警告 %d 条" % (n_fail, n_warn))
    if n_fail:
        print("%s 存在阻断项，禁止输出组价结论。请修正后重跑。" % FAIL)
        sys.exit(1)
    if n_warn:
        print("%s 无阻断项，但有警告须人工确认。" % WARN)
        sys.exit(2)
    print("%s 五条红线全部通过。" % OK)
    con.close()


def cmd_cite(a):
    row, err = resolve_citation(a.doc, a.no)
    if row:
        print("%s 命中 [%s %s]（第%s章 %s）" % (OK, a.doc, a.no,
                                            row.get("chapter_no"), row.get("chapter_title") or ""))
        print("   %s" % (row.get("text") or ""))
    else:
        rc = resolve_redline(a.doc, a.no)
        if rc:
            print("%s 红线卡命中 [%s %s] %s" % (OK, a.doc, a.no, rc.get("类型")))
            print("   %s" % rc.get("行为句"))
        else:
            print("%s 未命中 [%s %s] —— 判定为幻觉引用，禁止输出" % (FAIL, a.doc, a.no))
            sys.exit(1)


def cmd_dup(a):
    con = con_ro()
    rows = quota_rows(con, a.code)
    if not rows:
        print("%s 库中无此编码: %s" % (FAIL, a.code)); sys.exit(1)
    print("%s [%s] 库中有 %d 条子目" % (OK if len(rows) == 1 else WARN, a.code, len(rows)))
    for i, r in enumerate(rows, 1):
        wm = " [%s]" % r["work_mode"] if r["work_mode"] else ""
        print("   %d. %-52s %-8s %s 元%s"
              % (i, r["full_name"][:52], r["unit"], r["unit_price"], wm))
    if len(rows) > 1:
        print("   ⚠️ 同码多行：**不是**两个合法子目，是旧库遗留的列错位幽灵行"
              "（data_quality='ghost'），必须先剔除，不可与真身同时计价")
        con.close()
        return
    print("   ✅ 一码一行（全库 15206 条 = 15206 唯一编码，无重码）")
    pairs, wm = paired_codes(con, a.code)
    if wm in ("制作", "安装"):
        other = "安装" if wm == "制作" else "制作"
        if pairs:
            extra = ("（同册同名同档位共 %d 个候选，此处按码位就近推定；"
                     "精确配对须回 WORD 表头按档位对齐）" % len(pairs)) if len(pairs) > 1 else ""
            print("   ⚠️ 本码是「%s」档；「制作」与「安装」是**两个独立编码** —— "
                  "清单写「制作及安装」时必须**两码都要套**，推定配对码 %s（%s）%s，"
                  "只套一码会漏掉一半造价" % (wm, pairs[0], other, extra))
        else:
            print("   ⚠️ 本码是「%s」档；「制作」与「安装」是**两个独立编码**，"
                  "清单写「制作及安装」时两码都要套。本册未找到配套的「%s」码，"
                  "请回 WORD 表头核对" % (wm, other))
    con.close()


def cmd_unit(a):
    if a.frm == a.to:
        print("%s 单位一致，无需换算" % OK); return
    conv = a.factor
    if not conv:
        print("%s 单位不一致（%s → %s），必须给出换算系数，不得臆测" % (FAIL, a.frm, a.to))
        print("   常见：定额 10m / 清单 m → 工程量 ÷10 或 单价 ÷10；定额 100m 同理")
        sys.exit(1)
    print("%s %s → %s，换算系数 %s" % (OK, a.frm, a.to, conv))


class _UsageParser(argparse.ArgumentParser):
    """用法/参数错误单独退出码 3（v1.15.1 分层）。

    ⚠ argparse 默认的用法错误退出码是 **2**，与框架自定义的「仅警告=2」撞车。
      实证（2026-10-14）：漏写 --input 得到「退出码 2 + 空输出」，
      与「有 4 条警告」在返回值层面完全无法区分 —— 使用者会以为清单有警告，
      实际是命令拼错了。故把用法错误挪到 3。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        sys.exit(3)


def main():
    ap = _UsageParser(description="组价红线程序化断言")
    # 子解析器复用同一类（add_subparsers 默认取 type(self)），显式写出以免日后被改掉
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_UsageParser)

    p = sub.add_parser("check", help="校验组价结果 JSON")
    p.add_argument("--input", required=True)

    p = sub.add_parser("cite", help="单条引用消解")
    p.add_argument("--doc", required=True)
    p.add_argument("--no", required=True)

    p = sub.add_parser("dup", help="查编码形态（一码一行 / 成对子目 / 幽灵行）")
    p.add_argument("code")

    p = sub.add_parser("unit", help="单位换算校验")
    p.add_argument("--from", dest="frm", required=True)
    p.add_argument("--to", dest="to", required=True)
    p.add_argument("--factor", default=None)

    a = ap.parse_args()
    try:
        if a.cmd == "check":
            check_items(a.input)
        else:
            {"cite": cmd_cite, "dup": cmd_dup, "unit": cmd_unit}[a.cmd](a)
    except SystemExit:
        raise          # 业务结论 0/1/2 与用法错误 3 原样透出，不吞
    except Exception as e:                                    # noqa: BLE001
        # ⚠ 断言自身崩溃绝不能冒充业务结论（v1.15.1）。旧版崩溃时 Python 退出码是 1，
        #   与框架自定义的「有阻断=1」撞车 —— 脚本自己崩了，使用者却以为库有问题。
        traceback.print_exc()
        sys.stderr.write("%s 断言执行异常（%s: %s）—— 无法判定，须人工复核（退出码 4）\n"
                         % (FAIL, type(e).__name__, e))
        sys.exit(4)


if __name__ == "__main__":
    main()
