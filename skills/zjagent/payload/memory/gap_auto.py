#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
造价师智能体框架 · 检索落空自动落库（v1.15.2 / F9-1）

【为什么要有它 —— 被五个版本的实测数据逼出来的】

v1.12.0 ~ v1.15.1 实测：`mandatory_index` 有 53 条，而 `gap_log` = **0 条**。
不是函数没写（六个写函数都好端端在），是"记录"这个动作**两处都靠人**：

  ① 挂在**低频节点**上：SKILL.md 第 8 步写「收尾固化（硬动作）」，
     但缺口发生在**检索的那一刻**，收尾时早忘了；且它是提示型要求，
     长对话 / 上下文压缩会把它吃掉（与 A1~A5 当年"靠提醒失败率很高"是同一类病）。
  ② 挂在**两道手**上：`mfind` 落空时打印「请按 gap 子命令记录缺口」，
     要求 agent 看到提示后**再手动跑一条命令** —— 看到提示本身就已经是额外的注意力成本。

结果：`mandatory_index` 有 9/53 张卡留下命中记录（"命中"有人调），
而 `gap_log` 连续 5 周为 0（"落空"没人管）。**"命中"有人调，"落空"没人管。**

【本模块的定位 —— 换钩子位置，不换人的习惯】

> 观察器不该挂在"需要养成新习惯"的位置，应挂在"本来就会被调用"的位置。

检索一落空，**就地记一条，不问不等**。零额外习惯，信号天然积累。

【三条硬约束】

1. **默认开启**，`COST_GAP_AUTO=0` 关闭。
2. **写库失败绝不影响检索结果**：异常一律就地吞掉，只在 stderr 打一行 ⚠️。
   理由：检索是主流程，记缺口是旁路；旁路挂掉不能把主流程带走 ——
   否则"观察器"反而成了新的故障点。
3. **幂等**：同 (asset_type, missing_item) 只要还有**未补齐**的记录，就不重复写。
   理由：用户会反复搜同一个库里没有的词，不去重的话 `gap_log` 会被同一个缺口刷满，
   台账反而看不清"到底缺几样东西"。

【为什么不动 schema】

`gap_log` 只有 (task / asset_type / missing_item / prompted_at / filled_at / resolution)，
**没有 `source` 字段**。自动写入用固定 `task = 自动(检索落空)` 与手动收尾区分即可，
不必加字段 —— 加字段要动 `init_db.py` 的 SCHEMA 与迁移路径，为一行标记不值当。

【调用点】（v1.15.2 起）

    scripts/query_quota.py  search 落空   → asset_type='quota'       （定额库查不到该工艺/规格）
    scripts/query_quota.py  volmap 落空   → asset_type='boq_prefix'  （清单前缀不在映射表内）
    memory/memory_io.py     mfind  落空   → asset_type='card'        （该场景暂无判定卡）
    scripts/query_kb.py     clause/rule/redline/qditem 落空 → asset_type='kb'

【注意：这是"只读工具变有副作用"】

落到 `~/.workbuddy/cost_agent/memory.db`（可用 `COST_AGENT_DB` 覆盖）。
**任何测试在跑这些检索的落空路径时，必须先指定临时库**，否则会把用户真库写脏。
见 `tests/test_gap_auto.py` 的「隔离哨兵」。
"""
import os
import sys

# 自动写入的 task 标记：与手动收尾（task=会话名）区分，且不依赖新增字段
AUTO_TASK = "自动(检索落空)"
ENV_SWITCH = "COST_GAP_AUTO"

_MEM_DIR = os.path.dirname(os.path.abspath(__file__))


def enabled():
    """自动落库是否开启。默认开启；`COST_GAP_AUTO=0/false/no/off` 关闭。"""
    v = os.environ.get(ENV_SWITCH)
    if v is None:
        return True
    return v.strip().lower() not in ("0", "false", "no", "off", "")


def _memory_io():
    """延迟导入 memory_io（本模块与它同目录）。

    不在模块顶层 import —— memory_io 在导入期会做路径与迁移判定，
    而"检索落空"多数时候并不需要写库（命中路径一条都不写），
    不该让所有只读检索都背这个启动成本。
    """
    if _MEM_DIR not in sys.path:
        sys.path.insert(0, _MEM_DIR)
    import memory_io  # noqa: E402
    return memory_io


def auto_log(asset_type, missing_item, task=None, db_path=None):
    """落空即记一条缺口。返回 `(status, detail)`。

    status 取值（**必须都是可区分的**，否则"记了"与"没记"输出上一样）：
      written   —— 新写入成功
      exists    —— 已有未补齐的同样记录，本次跳过（幂等）
      disabled  —— 用户关了自动记录（COST_GAP_AUTO=0）
      no-module —— 找不到记忆库模块（分享版剥离 memory/ 时会出现）
      error     —— 写库失败（原因在 detail）

    **本函数永不抛异常** —— 它是旁路，不能把主流程带走。
    """
    at = (asset_type or "").strip()
    mi = (missing_item or "").strip()
    if not at or not mi:
        return ("error", "缺 asset_type 或 missing_item（没有缺口内容可记）")
    if not enabled():
        return ("disabled", "%s=%s" % (ENV_SWITCH, os.environ.get(ENV_SWITCH)))

    try:
        M = _memory_io()
    except Exception as e:                                       # noqa: BLE001
        return ("no-module", "%s: %s" % (type(e).__name__, e))

    try:
        con = M._con(db_path)
        try:
            row = con.execute(
                "SELECT id FROM gap_log WHERE IFNULL(asset_type,'')=?"
                " AND IFNULL(missing_item,'')=? AND filled_at IS NULL",
                (at, mi)).fetchone()
        finally:
            con.close()
        if row:
            return ("exists", "已有未补齐缺口 #%s" % (row[0],))
        M.log_gap(db_path=db_path, task=task or AUTO_TASK,
                  asset_type=at, missing_item=mi)
        return ("written", "")
    except Exception as e:                                       # noqa: BLE001
        return ("error", "%s: %s" % (type(e).__name__, e))


def receipt_line(status, asset_type, missing_item, detail=""):
    """落空时打给调用方（agent / 人）看的一行留痕。

    **为什么每种状态都要有一行**：如果"记了"打印、"没记"不打印，
    那么"自动落库关着"与"正常记下了"在输出上就不可区分 ——
    这正是本项目反复踩的「通过分支不打印 ⇒ 跑了与被跳过无法区分」。
    """
    if status == "written":
        return "📝 缺口已自动入库：%s / %s" % (asset_type, missing_item)
    if status == "exists":
        return "📝 缺口已有未补齐记录，未重复写入：%s / %s" % (asset_type, missing_item)
    if status == "disabled":
        return "ℹ️ 缺口自动记录已关闭（%s=0），本条未入库" % ENV_SWITCH
    if status == "no-module":
        return "⚠️ 缺口自动记录不可用（%s），本条未入库；检索结果不受影响" % (detail or "找不到记忆库模块")
    return "⚠️ 缺口自动记录失败（%s），本条未入库；检索结果不受影响" % (detail or "未知原因")


def note(asset_type, missing_item, task=None, db_path=None, stream=None):
    """组合动作：记一条 + 打印留痕。返回 status 串（供调用方决定退出码/断言）。

    调用方拿到的 status 是**可区分的**，所以测试可以断言
    「落空 → written」「同一落空再跑 → exists」「关掉开关 → disabled」三态。
    """
    status, detail = auto_log(asset_type=asset_type, missing_item=missing_item,
                              task=task, db_path=db_path)
    out = stream or sys.stdout
    if status == "error":
        # 失败走 stderr：它不应该混在检索结果的正文里
        sys.stderr.write(receipt_line(status, asset_type, missing_item, detail) + "\n")
    else:
        out.write(receipt_line(status, asset_type, missing_item, detail) + "\n")
    return status
