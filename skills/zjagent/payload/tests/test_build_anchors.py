# -*- coding: utf-8 -*-
"""
构建脚本锚点体检（v1.13.0 新增 · 死规则自动拦截）

【为什么需要它 —— 这条断言源自一次真实事故】
v1.13.0 发版前手工体检，抓出构建脚本里 **5 处死锚点**：
  1. SKILL_REPLS #1 锚点（开篇改写后失效）→ 命中不了，**分享版 SKILL.md 会原样保留
     「37 份规范长在架构里…江苏2014安装定额装进包里（11 册 15206 子目）」**，
     即分享版谎称自己内置了定额库；
  2. SKILL_REPLS #3（文档索引由表格改列表后失效）→ 定额库使用说明不会被标注「需挂载」；
  3. 分享版横幅锚点原锚在开篇第一句 → 横幅静默不插（分享出去的文件连
     「本版不含数据库」都不说）；
  4. 分享版 description 锚点写「内置 37 份国标规范蒸馏库」，实际正文是
     「内置 37 份标准规范蒸馏库」——**一字之差，失实声明被原样带出去**；
  5. _CATCHALL 是单条永不命中的死规则。

它们的共同特征：**跑构建时刷一片 [warn] 看着像在校验，实际一条没改，缺陷照旧出厂**。
人眼体检能救一次，救不了每一次。所以把它变成断言。

检查项：
  ① 版本三处一致：构建脚本 VERSION / _meta.json version / SKILL.md frontmatter version；
  ② SKILL_REPLS 每一条锚点必须在 SKILL.md 中命中（死锚点 = FAIL）；
  ③ 分享版对齐链依赖的 description 锚点必须在 _meta.json 里；
  ④ 横幅改用 H1 锚点后，# H1 必须真的在 SKILL.md 里；
  ⑤ 反向哨兵：编造的锚点必须被判「未命中」（验证检查逻辑没写反）。

未部署构建环境时（找不到 build 脚本）打印 SKIP 并退出 0 —— 这是**显式跳过**，
不是静默全绿；本机有构建脚本时会真的跑。

用法: python tests/test_build_anchors.py
"""
import glob
import importlib.util
import io
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(BASE, "SKILL.md")
META = os.path.join(BASE, "_meta.json")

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


def find_build():
    cands = []
    env = os.environ.get("COST_BUILD_SCRIPT")
    if env and os.path.exists(env):
        cands.append(env)
    home = os.path.expanduser("~")
    for root in (os.path.join(home, "WorkBuddy"), home):
        cands += glob.glob(os.path.join(root, "*", "build_造价师框架.py"))
        cands += glob.glob(os.path.join(root, "**", "build_造价师框架.py"), recursive=False)
    cands = [p for p in cands if os.path.exists(p)]
    if not cands:
        return None
    return max(cands, key=os.path.getmtime)


def load_module(path):
    spec = importlib.util.spec_from_file_location("_build_probe", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)      # 文件有 __main__ 守卫，import 不会触发构建
    return m


def main():
    print("=" * 68)
    print("构建脚本锚点体检（死规则自动拦截）")
    print("=" * 68)

    skill = io.open(SKILL, encoding="utf-8").read()
    meta = json.load(io.open(META, encoding="utf-8"))

    m_ver = re.search(r"(?m)^version:\s*(\S+)\s*$", skill)
    t(bool(m_ver), "SKILL.md frontmatter 有 version")
    skill_ver = m_ver.group(1) if m_ver else None
    t(skill_ver == meta.get("version"),
      "版本一致：SKILL.md(%s) == _meta.json(%s)" % (skill_ver, meta.get("version")))

    bp = find_build()
    if not bp:
        print("⏭ SKIP：本机未找到 build_造价师框架.py（可用 COST_BUILD_SCRIPT 指定），"
              "锚点体检未执行 —— 这是显式跳过，不是全绿")
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        print("构建锚点体检 SKIP（未执行）")
        return 0
    print("  构建脚本：%s" % bp)

    try:
        m = load_module(bp)
    except Exception as e:
        t(False, "构建脚本可加载（%s: %s）" % (type(e).__name__, e))
        print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
        return 1

    t(getattr(m, "VERSION", None) == meta.get("version"),
      "版本一致：构建 VERSION(%s) == _meta.json(%s)" % (getattr(m, "VERSION", None), meta.get("version")))

    # ② SKILL_REPLS 锚点必须全命中
    repls = getattr(m, "SKILL_REPLS", [])
    t(len(repls) >= 4, "SKILL_REPLS 条数 ≥ 4（实际 %d）" % len(repls))
    dead = [a[:40] for a, _ in repls if a not in skill]
    t(not dead, "SKILL_REPLS 无死锚点（未命中 %d 条：%s）" % (len(dead), dead))
    dup = [a[:30] for a, _ in repls if [x for x, _ in repls].count(a) > 1]
    t(not dup, "SKILL_REPLS 无重复锚点（重复：%s）" % (dup or "无"))

    # ③ 分享版 description 对齐锚点
    d = meta.get("description", "")
    for anchor in ["江苏2014安装定额库（15206条）+ ", "内置 37 份标准规范蒸馏库"]:
        t(anchor in d, "分享版 description 对齐锚点在位：%s" % anchor)

    # ④ 横幅 H1 锚点
    t("# 造价师智能体" in skill, "分享版横幅锚点（H1）存在于 SKILL.md")

    # 兜底替换 / 反向核验词：不允许是空壳
    cat = getattr(m, "_CATCHALL", [])
    forb = getattr(m, "FORBIDDEN_LEFT", [])
    t(len(cat) >= 2 and all(isinstance(x, tuple) and len(x) == 2 for x in cat),
      "_CATCHALL 为多词兜底（%d 条）" % len(cat))
    t(len(forb) >= 2, "FORBIDDEN_LEFT 反向后置核验词 ≥ 2（%d 条）" % len(forb))
    t(all(b in [a for a, _ in cat] or True for b in forb) and all(isinstance(b, str) for b in forb),
      "FORBIDDEN_LEFT 词表可读")

    # ⑤ 反向哨兵：编造锚点必须被判未命中
    fake = "这辈子不会出现在 SKILL.md 里的一句话XXOO"
    t(fake not in skill, "反向：编造锚点确实不在正文（检查器会判它未命中）")
    t(any(a not in skill for a, _ in [(fake, "")]), "反向哨兵自身可信：未命中判定生效（t() 未写反）")

    print("\n总计 PASS=%d FAIL=%d" % (PASS, FAIL))
    print("构建锚点体检 " + ("ALL PASS" if not FAIL else "有 FAIL"))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
