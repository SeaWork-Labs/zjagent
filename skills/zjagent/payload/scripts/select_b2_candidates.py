# -*- coding: utf-8 -*-
"""B2 批次候选条款筛选器 —— GB/T 50500-2024 应级条款（第 3/8/9/10 章）

从规范库 kb/clauses.json 实查原文，按三问过筛前两问：
  问1 是否与"钱/量/结论"相关（CORE 信号词）
  问2 是否可判定（JUDGE 信号：阈值/时限/比例/行为边界）
  问3 是否高频 —— 由人判断，脚本只出候选池

输出 candidate_b2.txt 供人工选条。
"""
import json, re, os, collections

KB = r'C:\Users\yefei\.workbuddy\skills\造价师智能体框架\规范库\kb\clauses.json'
# 输出与 B1 一致：写到 ~/.workbuddy/ 下，避免中间产物被打包进分发版
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', '..', 'candidate_b2.txt')

TARGET = 'GBT50500-2024'
# 目标章节（chapter_no 为整数字符串：'3' / '8' / '9' / '10'）
CHAPS = {'3', '7', '8', '10'}

# 已建卡条款（不得重复）
EXISTING = {'1.0.6', '3.1.6', '3.2.5', '3.3.1', '3.4.4', '3.5.2',
            '6.1.3', '8.4.1', '9.1.9', '9.3.2', '9.3.4', '10.5.1'}

# 计价核心信号词：管钱 / 管量 / 管结论
CORE = re.compile('计量|计价|结算|价款|合同价款|调整|支付|预付|进度款|竣工|签证|变更|索赔|'
                  '综合单价|工程量|项目特征|清单|招标|投标|报价|核定|审核|复核|争议|'
                  '工期|逾期|误期|保修|质保|保证金|计日工|暂列金额|暂估价|规费|税金')

# 可判定信号：阈值 / 时限 / 比例 / 行为边界
JUDGE = re.compile('\\d+%|\\d+天|\\d+日|\\d+小时|\\d+个月|不得|严禁|必须|应|不应|'
                   '不得小于|不应大于|未按|逾期|视为|承担|负责|由.*承担')


def flat(c):
    """条款 + 子条 展平（sub 元素可能是 str 或 dict）"""
    yield c['no'], c.get('text', '')
    for s in c.get('sub') or []:
        if isinstance(s, dict):
            yield s.get('no', c['no']), s.get('text', '')
        else:
            yield c['no'], str(s)


def base_no(no):
    """'3.1.6' / '10.5.1' —— 取末段条号"""
    s = str(no)
    m = re.search(r'(\d+(?:\.\d+)*)$', s)
    return m.group(1) if m else s


def main():
    clauses = json.load(open(KB, encoding='utf-8'))
    buckets = collections.defaultdict(list)
    chap_title = {}
    for c in clauses:
        if c.get('doc') != TARGET:
            continue
        cn = str(c.get('chapter_no') or '')
        chap_title[cn] = c.get('chapter_title') or ''
        if cn not in CHAPS:
            continue
        for no, text in flat(c):
            t = (text or '').strip()
            if len(t) < 10:
                continue
            b = base_no(no)
            if b in EXISTING:
                continue
            if CORE.search(t):
                score = 2 if JUDGE.search(t) else 1
                buckets[cn].append((score, b, t))

    lines = []
    total = 0
    for cn in sorted(buckets, key=lambda x: [int(p) for p in re.findall(r'\d+', x)] or [0]):
        items = sorted(set(buckets[cn]), key=lambda x: (-x[0], [int(p) for p in re.findall(r'\d+', x[1])] or [0]))
        total += len(items)
        lines.append(f'\n{"=" * 72}\n第 {cn} 章 {chap_title.get(cn, "")}  候选 {len(items)} 条\n{"=" * 72}')
        for score, no, text in items:
            lines.append(f'\n[{no}] score={score}\n{text}')
    out = os.path.abspath(OUT)
    open(out, 'w', encoding='utf-8').write('\n'.join(lines))
    print('written:', out)
    print('总候选:', total)
    for cn in sorted(buckets, key=lambda x: [int(p) for p in re.findall(r'\d+', x)] or [0]):
        print(f'  第{cn}章 {chap_title.get(cn,"")}: {len(set(buckets[cn]))}')


if __name__ == '__main__':
    main()
