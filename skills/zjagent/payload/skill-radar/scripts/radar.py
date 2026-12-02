#!/usr/bin/env python3
"""造价技能雷达：画像采集、检索、加权推荐。

用法:
  python radar.py profile --show
  python radar.py profile --set major=安装机电,BIM通用 stage=招标清单,结算审计 region=江苏 spec=GB/T50500-2024 software=广联达,Excel
  python radar.py search --stage 结算审计 --major 安装机电
  python radar.py recommend --top 12
  任意子命令加 --json 输出机器可读结果
"""
import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "assets" / "catalog.json"
PROFILE_DIR = Path.home() / ".workbuddy" / "cost-skill-radar"
PROFILE = PROFILE_DIR / "profile.json"

WEIGHTS = {
    "major": 4.0,
    "major_generic": 1.5,
    "stage": 3.0,
    "stage_extra": 0.5,
    "stage_cap": 4.5,
    "fit_cn": 3.0,
    "fit_province_mismatch": 0.5,
    "fit_overseas": -3.0,
    "action": 2.0,
    "heat_cap": 2.5,
    "stale_penalty": -2.0,
    "unknown_date_penalty": -1.0,
    "unverified_install_penalty": -2.0,
    "bim_software_bonus": 0.5,
}
STALE_DAYS = 183
PROFILE_KEYS = ["major", "stage", "action", "region", "spec", "software"]


def load_catalog():
    if not CATALOG.exists():
        sys.exit(f"名录不存在: {CATALOG}")
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def load_profile():
    if not PROFILE.exists():
        return None
    return json.loads(PROFILE.read_text(encoding="utf-8"))


def save_profile(p):
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    p["updated_at"] = date.today().isoformat()
    PROFILE.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
    return PROFILE


def days_since(s):
    if not s:
        return None
    try:
        return (date.today() - datetime.strptime(s, "%Y-%m-%d").date()).days
    except ValueError:
        return None


def score_item(item, prof):
    pts, why, risk = 0.0, [], []

    p_major = set(prof.get("major") or [])
    i_major = set(item.get("major") or [])
    if p_major & i_major:
        pts += WEIGHTS["major"]
        why.append("专业对口 " + "/".join(sorted(p_major & i_major)))
    elif "BIM通用" in i_major:
        pts += WEIGHTS["major_generic"]
        why.append("泛用型可跨专业")

    p_stage = set(prof.get("stage") or [])
    hit_stage = p_stage & set(item.get("stage") or [])
    if hit_stage:
        s = WEIGHTS["stage"] + WEIGHTS["stage_extra"] * (len(hit_stage) - 1)
        pts += min(s, WEIGHTS["stage_cap"])
        why.append("覆盖阶段 " + "/".join(sorted(hit_stage)))

    p_action = set(prof.get("action") or [])
    hit_action = p_action & set(item.get("action") or [])
    if hit_action:
        pts += WEIGHTS["action"]
        why.append("动作命中 " + "/".join(sorted(hit_action)))

    fit = item.get("fit")
    region = (prof.get("region") or "").strip()
    if fit == "国标2024":
        pts += WEIGHTS["fit_cn"]
        why.append("国标口径")
    elif fit == "省级定额":
        note = item.get("note", "")
        if region and region[:2] in note:
            pts += WEIGHTS["fit_cn"]
            why.append(f"{region}定额口径")
        else:
            pts += WEIGHTS["fit_province_mismatch"]
            risk.append("绑定的是外省定额知识库，换省要重建，只能借流程")
    elif fit == "海外体系":
        pts += WEIGHTS["fit_overseas"]
        risk.append("单价库非国内口径，只能取方法论与数据管道，价格必须换本地信息价")

    heat = item.get("heat") or 0
    pts += min(math.log10(heat + 1), WEIGHTS["heat_cap"])

    d = days_since(item.get("updated"))
    if d is None:
        pts += WEIGHTS["unknown_date_penalty"]
        risk.append("源页面未给更新时间，兼容性未知")
    elif d > STALE_DAYS:
        pts += WEIGHTS["stale_penalty"]
        risk.append(f"已 {d} 天未更新，装前先小文档试跑")

    if not item.get("install_verified"):
        pts += WEIGHTS["unverified_install_penalty"]
        risk.append("安装方式未实测，需自行核验仓库路径")

    sw = " ".join(prof.get("software") or [])
    if ("BIM" in sw or "Revit" in sw) and "BIM通用" in i_major:
        pts += WEIGHTS["bim_software_bonus"]
        why.append("与在用 BIM 工具链衔接")

    return round(pts, 2), why, risk


def match_filters(item, args):
    for key, field in (("stage", "stage"), ("action", "action"), ("major", "major")):
        want = getattr(args, key, None)
        if want and want not in (item.get(field) or []):
            return False
    if getattr(args, "fit", None) and args.fit != item.get("fit"):
        return False
    if getattr(args, "source", None) and args.source != item.get("source"):
        return False
    return True


def fmt_item(i, item, pts=None, why=None, risk=None):
    tags = "·".join((item.get("stage") or []) + (item.get("action") or []))
    head = f"{i}. {item['name']}"
    if pts is not None:
        head += f"　得分 {pts}"
    lines = [head, f"   {item['note']}", f"   标签 {tags} ｜ 适配 {item.get('fit')} ｜ 源 {item['source']} ｜ 热度 {item.get('heat')}{item.get('heat_unit','')}"]
    if why:
        lines.append("   命中 " + "；".join(why))
    if risk:
        lines.append("   风险 " + "；".join(risk))
    lines.append(f"   安装 {item['install']}")
    return "\n".join(lines)


def cmd_profile(args, cat):
    prof = load_profile() or {}
    if args.set:
        for kv in args.set:
            if "=" not in kv:
                sys.exit(f"参数格式应为 key=value，收到 {kv}")
            k, v = kv.split("=", 1)
            if k not in PROFILE_KEYS:
                sys.exit(f"未知画像字段 {k}，可用 {PROFILE_KEYS}")
            prof[k] = [x.strip() for x in v.split(",") if x.strip()] if k in ("major", "stage", "action", "software") else v.strip()
        path = save_profile(prof)
        print(f"画像已写入 {path}")
    if not prof:
        print("画像不存在。请先问用户 4 题：专业分册、常做阶段、地区与规范版本、在用软件，再用 --set 写入。")
        return
    if args.json:
        print(json.dumps(prof, ensure_ascii=False, indent=2))
    else:
        for k in PROFILE_KEYS + ["updated_at"]:
            if prof.get(k):
                v = prof[k]
                print(f"{k}: {'、'.join(v) if isinstance(v, list) else v}")


def cmd_search(args, cat):
    hits = [i for i in cat["items"] if match_filters(i, args) and i["source"] != "builtin"]
    hits.sort(key=lambda x: -(x.get("heat") or 0))
    hits = hits[: args.top]
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return
    print(f"命中 {len(hits)} 条（按热度排序）\n")
    for n, it in enumerate(hits, 1):
        print(fmt_item(n, it), "\n")


def cmd_recommend(args, cat):
    prof = load_profile()
    if not prof:
        print("还没有画像，无法推荐。请先问用户这 4 题并写入画像：")
        print("  1 专业分册：土建结构/安装机电/市政交通/装饰园林/BIM通用")
        print("  2 常做阶段：决策概算/招标清单/施工管控/结算审计/指标沉淀")
        print("  3 地区与规范：省份 + 定额版本 + 清单规范版本")
        print("  4 在用软件：广联达/斯维尔/同望/纵横/Excel/Revit")
        print("写入示例：python radar.py profile --set major=安装机电 stage=招标清单,结算审计 region=江苏 spec=GB/T50500-2024 software=广联达")
        sys.exit(2)
    scored = []
    for it in cat["items"]:
        if it["source"] == "builtin" or not match_filters(it, args):
            continue
        pts, why, risk = score_item(it, prof)
        scored.append((pts, it, why, risk))
    scored.sort(key=lambda x: -x[0])
    scored = scored[: args.top]
    if args.json:
        print(json.dumps([
            {"score": p, "why": w, "risk": r, **it} for p, it, w, r in scored
        ], ensure_ascii=False, indent=2))
        return
    who = "、".join(prof.get("major") or []) + " / " + "、".join(prof.get("stage") or [])
    print(f"画像：{who}｜{prof.get('region','')} {prof.get('spec','')}")
    print(f"从 {len(cat['items'])-1} 条名录中推荐前 {len(scored)} 条\n")
    for n, (p, it, w, r) in enumerate(scored, 1):
        print(fmt_item(n, it, p, w, r), "\n")
    print(cat["meta"]["builtin_market_status"])


def main():
    ap = argparse.ArgumentParser(description="造价技能雷达")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("profile", help="查看或设置用户画像")
    p1.add_argument("--set", nargs="*", metavar="key=value")
    p1.add_argument("--show", action="store_true")
    p1.add_argument("--json", action="store_true")

    for name, helptext in (("search", "按标签检索名录"), ("recommend", "按画像加权推荐")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--stage")
        p.add_argument("--action")
        p.add_argument("--major")
        p.add_argument("--fit")
        p.add_argument("--source")
        p.add_argument("--top", type=int, default=12)
        p.add_argument("--json", action="store_true")

    args = ap.parse_args()
    cat = load_catalog()
    {"profile": cmd_profile, "search": cmd_search, "recommend": cmd_recommend}[args.cmd](args, cat)


if __name__ == "__main__":
    main()
