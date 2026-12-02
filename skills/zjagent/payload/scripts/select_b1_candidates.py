# -*- coding: utf-8 -*-
"""B1 批次候选条款筛选器 —— 从规范库实查原文，按三问过筛初筛（第三问"高频"由人判断）。
输出 candidate_b1.txt 供人工选条。
"""
import json, re, os

KB = r'C:\Users\yefei\.workbuddy\skills\造价师智能体框架\规范库\kb\clauses.json'
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', '..', 'candidate_b1.txt')

# 计价相关信号词：管钱/管量/管结论
CORE = re.compile('验收|计量|计价|结算|价款|返修|检测|检验|试验|调试|合格|功能|安全|资料|记录|签证|变更|索赔')
# 可判定信号：阈值/时限/比例/行为边界
JUDGE = re.compile('\\d+%|\\d+天|\\d+日|\\d+小时|\\d+h|不得|严禁|必须|应|不应|不得小于|不应大于|未|前|后')

TARGET = ['GB55032-2022', 'GB55024-2022', 'GB55020-2021']
EXISTING = {
    'GB55032-2022': {'3.3.4', '3.4.1', '4.1.5', '4.2.3', '4.2.5', '4.2.6', '4.2.8', '4.3.4'},
    'GB55024-2022': set(),
    'GB55020-2021': set(),
}


def flat(c):
    """条款 + 子条 展平"""
    yield c['no'], c.get('text', '')
    for s in c.get('sub') or []:
        if isinstance(s, dict):
            yield s.get('no', c['no']), s.get('text', '')
        else:
            yield c['no'], str(s)


def main():
    clauses = json.load(open(KB, encoding='utf-8'))
    buckets = {t: [] for t in TARGET}
    for c in clauses:
        d = c.get('doc')
        if d not in TARGET:
            continue
        for no, text in flat(c):
            t = (text or '').strip()
            if len(t) < 8:
                continue
            base = no.split('-')[-1]
            if base in EXISTING.get(d, set()):
                continue
            if CORE.search(t):
                score = 2 if JUDGE.search(t) else 1
                buckets[d].append((score, base, t))
    lines = []
    for d in TARGET:
        items = sorted(set(buckets[d]), key=lambda x: (x[0] * -1, x[1]))
        lines.append(f'\n{"="*70}\n{d}  候选 {len(items)} 条（含子条）\n{"="*70}')
        for score, no, text in items:
            lines.append(f'\n[{no}] score={score}\n{text}')
    out = os.path.abspath(OUT)
    open(out, 'w', encoding='utf-8').write('\n'.join(lines))
    print('written:', out)
    for d in TARGET:
        print(d, len(buckets[d]))


if __name__ == '__main__':
    main()
