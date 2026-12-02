# -*- coding: utf-8 -*-
"""
判定卡 -> mandatory_index 批量登记
扫描 references/mandatory/*.md，解析 frontmatter，调用 memory_io.add_mandatory_index 幂等入库。
用法: python index_mandatory_cards.py [db_path]
默认 db_path = ~/.workbuddy/cost_agent/memory.db
"""
import os, re, sys, io

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from memory.memory_io import add_mandatory_index

CARD_DIR = os.path.join(BASE, "references", "mandatory")
DEFAULT_DB = os.path.expanduser(r"~\.workbuddy\cost_agent\memory.db")

def parse_fm(path):
    txt = io.open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", txt, re.S)
    if not m:
        return None
    fm = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        fm[k.strip()] = v.strip().strip('"')
    return fm

def main():
    db = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB
    n = 0
    for fn in sorted(os.listdir(CARD_DIR)):
        if not fn.endswith(".md") or fn.startswith("_"):
            continue
        fm = parse_fm(os.path.join(CARD_DIR, fn))
        if not fm:
            print("skip (no frontmatter):", fn)
            continue
        add_mandatory_index(
            db,
            clause_no=fm.get("clause_no", ""),
            spec_code=fm.get("spec_code", ""),
            spec_name=fm.get("spec_name", ""),
            profession=fm.get("profession", "通用"),
            stage=fm.get("stage", "全过程"),
            keywords=fm.get("keywords", ""),
            card_path=f"references/mandatory/{fn}",
            level=fm.get("level", "⚠️"),
            source=fm.get("source", ""),
        )
        n += 1
        print("indexed:", fn)
    print(f"total indexed: {n} -> {db}")

if __name__ == "__main__":
    main()
