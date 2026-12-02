#!/usr/bin/env python3
"""名录入库与可读名录渲染。

白名单与字段定义见 references/taxonomy.md，改分类必须两边同步。

用法:
  python ingest.py --file new_items.json     合并新条目并重新渲染 catalog.md
  python ingest.py --render-only             只用现有 catalog.json 重渲染 catalog.md
  python ingest.py --file x.json --dry-run   只校验不写盘
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "assets" / "catalog.json"
CATALOG_MD = ROOT / "references" / "catalog.md"

STAGES = ["决策概算", "招标清单", "施工管控", "结算审计", "指标沉淀"]
ACTIONS = ["算量", "组价", "审图", "审核", "编标", "询价"]
MAJORS = ["土建结构", "安装机电", "市政交通", "装饰园林", "BIM通用"]
TECHS = ["图纸OCR", "文档解析", "定额RAG", "价格预测", "Agent开发"]
FITS = ["国标2024", "省级定额", "海外体系", "未知"]
REQUIRED = ["id", "name", "source", "url", "stage", "action", "fit", "note"]


def validate(item):
    errs = []
    for k in REQUIRED:
        if not item.get(k):
            errs.append(f"缺必填字段 {k}")
    for field, allow in (("stage", STAGES), ("action", ACTIONS), ("major", MAJORS), ("tech", TECHS)):
        for v in item.get(field) or []:
            if v not in allow:
                errs.append(f"{field} 出现白名单外的值 {v}")
    if item.get("fit") not in FITS:
        errs.append(f"fit 非法值 {item.get('fit')}")
    return errs


def render_md(cat):
    items = [i for i in cat["items"] if i["source"] != "builtin"]
    lines = [
        "# 造价技能名录（人可读版）",
        "",
        f"扫描日期 {cat['meta']['scanned_at']}　共 {len(items)} 条　分类规范见 taxonomy.md",
        "",
        f"> {cat['meta']['builtin_market_status']}",
        "",
        "适配列含义：国标2024 可直接用；省级定额 换省要重建知识库；海外体系 只取方法论、价格必须换本地信息价；未知 为技术中立工具，与定额口径无关。",
        "",
    ]
    for st in STAGES:
        group = [i for i in items if st in (i.get("stage") or [])]
        if not group:
            continue
        group.sort(key=lambda x: -(x.get("heat") or 0))
        lines += [f"## {st}（{len(group)} 条）", "", "| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |", "|---|---|---|---|---|---|---|"]
        for i in group:
            lines.append(
                f"| {i['name']} | {'/'.join(i.get('action') or [])} | {'/'.join(i.get('major') or []) or '-'} "
                f"| {i.get('fit')} | {i.get('heat')}{i.get('heat_unit','')} | {i['source']} | {i['note'].replace('|', '丨')} |"
            )
        lines.append("")
    lines += ["## 安装方式速查", "", "| 技能 | 安装 | 已验证 |", "|---|---|---|"]
    seen = set()
    for i in items:
        key = i["install"]
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"| {i['name']} | `{key}` | {'是' if i.get('install_verified') else '否，需核验'} |")
    lines += ["", f"_由 scripts/ingest.py 渲染，最后更新 {date.today().isoformat()}_", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cat = json.loads(CATALOG.read_text(encoding="utf-8"))

    if args.file:
        raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        new = raw["items"] if isinstance(raw, dict) else raw
        bad = False
        for it in new:
            errs = validate(it)
            if errs:
                bad = True
                print(f"[拒收] {it.get('id') or it.get('name')}: " + "；".join(errs))
        if bad:
            sys.exit("存在不合规条目，已中止入库。修好再来。")
        index = {i["id"]: n for n, i in enumerate(cat["items"])}
        added = updated = 0
        for it in new:
            if it["id"] in index:
                cat["items"][index[it["id"]]] = it
                updated += 1
            else:
                cat["items"].append(it)
                added += 1
        cat["meta"]["scanned_at"] = date.today().isoformat()
        print(f"校验通过：新增 {added} 条，更新 {updated} 条，合计 {len(cat['items'])} 条")

    if args.dry_run:
        print("dry-run 未写盘")
        return

    if args.file:
        CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {CATALOG}")
    CATALOG_MD.write_text(render_md(cat), encoding="utf-8")
    print(f"已渲染 {CATALOG_MD}")


if __name__ == "__main__":
    main()
