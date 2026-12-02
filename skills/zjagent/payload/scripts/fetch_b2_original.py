# -*- coding: utf-8 -*-
"""B2 批次原文回源提取 —— 从 clauses.json 逐字取条款全文（含子条），供人工转译。

用法：python scripts/fetch_b2_original.py
输出：scripts/_b2_original.txt
"""
import json, re, os, sys

sys.stdout.reconfigure(encoding='utf-8')
KB = r'C:\Users\yefei\.workbuddy\skills\造价师智能体框架\规范库\kb\clauses.json'
HERE = os.path.dirname(os.path.abspath(__file__))
# 输出到 ~/.workbuddy/ 下：这是"条文实查"的审计凭证，有留存价值，但不该进分发版
OUT = os.path.join(HERE, '..', '..', '..', 'b2_original.txt')

# B2 选定 13 条（人工三问过筛结果）
WANT = ['3.1.8', '3.3.2', '3.3.3',
        '7.1.4', '7.1.5', '7.6.1',
        '8.9.1', '8.9.2', '8.11.3',
        '10.2.4', '10.3.2', '10.3.8', '10.3.13']


def norm(s):
    """压缩抽取文本中的多余空白（OCR 断行残留）"""
    return re.sub(r'\s+', ' ', (s or '')).strip()


def main():
    clauses = json.load(open(KB, encoding='utf-8'))
    idx = {}
    for c in clauses:
        if c.get('doc') != 'GBT50500-2024':
            continue
        no = str(c.get('no') or '')
        if no in WANT:
            idx[no] = c
    out = []
    for no in WANT:
        c = idx.get(no)
        if not c:
            out.append(f'\n{"!" * 60}\n[缺失] {no} 未在 clauses.json 中找到\n{"!" * 60}')
            continue
        out.append(f'\n{"=" * 70}\n[{no}]  第{c.get("chapter_no")}章 {c.get("chapter_title")}\n{"=" * 70}')
        out.append(norm(c.get('text')))
        for s in c.get('sub') or []:
            if isinstance(s, dict):
                t = norm(s.get('text'))
                if t:
                    out.append('  · ' + t)
            elif str(s).strip():
                out.append('  · ' + norm(str(s)))
    p = os.path.abspath(OUT)
    open(p, 'w', encoding='utf-8').write('\n'.join(out))
    print('written:', p)
    print('命中:', len(idx), '/', len(WANT))
    miss = [n for n in WANT if n not in idx]
    if miss:
        print('缺失:', miss)


if __name__ == '__main__':
    main()
