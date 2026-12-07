"""描述字段改为在逐符号尺寸识别时一并输出（两行格式）"""
NL = chr(10)
c = open('services/callout_extraction.py', encoding='utf-8').read()

# 1) DIM_PROMPT 改两行输出
old_tail = '看不清写"看不清"，禁止编造。只输出标注原文，不要解释。"""'
assert old_tail in c
c = c.replace(old_tail,
    '看不清写"看不清"，禁止编造。' + NL +
    '输出两行：' + NL +
    '第1行=标注原文；' + NL +
    '第2行=以"描述："开头，一句话（≤30字）说明该尺寸控制零件的什么部位/特性，不确定写"-"。"""', 1)

# 2) 新增描述解析helper（放_parse_dim之后）
anchor = 'def _parse_dim_structured(dim_text: str) -> dict:'
assert anchor in c
helper = '''def _parse_dim_desc(text: str) -> str:
    """从两行格式的尺寸识别输出中提取描述行"""
    import re as _re
    for line in (text or '').splitlines():
        m = _re.match(r'^\\s*描述[：:]\\s*(.+?)\\s*$', line)
        if m:
            d = m.group(1)
            return '' if d == '-' else d
    return ''


''' + anchor
c = c.replace(anchor, helper, 1)

# 3) extract_stream投票后补描述（dim答案全文在results里）
old3 = """            dim_counts = Counter(dims)
            dim_top, dim_votes = dim_counts.most_common(1)[0]
            low_conf = (digit_top < len(digits)) or (dim_votes < len(dims))
            parsed = _parse_dim_structured(dim_top)"""
new3 = """            dim_counts = Counter(dims)
            dim_top, dim_votes = dim_counts.most_common(1)[0]
            low_conf = (digit_top < len(digits)) or (dim_votes < len(dims))
            parsed = _parse_dim_structured(dim_top)
            # 描述：从该符号的全部识别输出中取第一条非空描述
            desc = next((d for d in (_parse_dim_desc(t) for t in results[sym_idx]["dim"]) if d), '')"""
assert old3 in c
c = c.replace(old3, new3, 1)

# 行dict加描述
old4 = '''                "dim_votes": dim_votes,
                "low_confidence": bool(low_conf),
            })'''
cnt = c.count(old4)
c = c.replace(old4, '''                "dim_votes": dim_votes,
                "low_confidence": bool(low_conf),
                "描述": desc or (parsed.get("note") or ""),
            })''')
open('services/callout_extraction.py', 'w', encoding='utf-8').write(c)
import ast; ast.parse(c)
print(f'callout_extraction ok (行dict补描述 {cnt} 处)')

# 4) phased: dim_votes 存(raw, desc)，行取winner的desc；整页pass降级为缺描述时的兜底
p = open('callouts_phased.py', encoding='utf-8').read()
old5 = """        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            for idx, text in ex.map(ask_dim, round1):
                m = _parse_dim(text)
                if m:
                    dim_votes[idx].append(m)"""
new5 = """        dim_descs = defaultdict(list)
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            for idx, text in ex.map(ask_dim, round1):
                m = _parse_dim(text)
                if m:
                    dim_votes[idx].append(m)
                dsc = _parse_dim_desc(text)
                if dsc:
                    dim_descs[idx].append(dsc)"""
assert old5 in p; p = p.replace(old5, new5, 1)

old6 = """            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for idx, text in ex.map(ask_dim_wide, retry_targets):
                    m = _parse_dim(text)
                    if m:
                        dim_votes[idx].append(m)"""
new6 = """            with cf.ThreadPoolExecutor(max_workers=4) as ex:
                for idx, text in ex.map(ask_dim_wide, retry_targets):
                    m = _parse_dim(text)
                    if m:
                        dim_votes[idx].append(m)
                    dsc = _parse_dim_desc(text)
                    if dsc:
                        dim_descs[idx].append(dsc)"""
assert old6 in p; p = p.replace(old6, new6, 1)

# 行构造加描述
old7 = '''                        "dim_votes": votes, "low_confidence": votes < len(dims),
                    })'''
if old7 not in p:
    import re
    m7 = re.search(r'"dim_votes": votes, "low_confidence": votes < len\(dims\),\s*\n(\s*)\}\)', p)
    assert m7
    p = p.replace(m7.group(0), '"dim_votes": votes, "low_confidence": votes < len(dims),' + NL + m7.group(1) + '"描述": next(iter(dim_descs.get(t["idx"], [])), ""),' + NL + m7.group(1) + '})', 1)
else:
    p = p.replace(old7, old7.replace('"low_confidence": votes < len(dims),', '"low_confidence": votes < len(dims), "描述": next(iter(dim_descs.get(t["idx"], [])), ""),'), 1)

# 整页描述pass改为只补缺描述的行
old8 = "        # 逐行描述生成（一次调用：整页+行清单 → 每个序号一句话描述）\n        try:\n            if rows:"
new8 = "        # 描述兜底：仅对逐符号识别时未产出描述的行，用整页+清单补一次\n        try:\n            _need_desc = [r for r in rows if not r.get('描述')]\n            if _need_desc:"
assert old8 in p; p = p.replace(old8, new8, 1)
old9 = '                rows_list = NL1.join'
# 上面字符串是生成器写法，直接查实际文本
import re
m9 = re.search(r"rows_list = (\S+)\.join\(f\"\{r\.get\('序号'\)}\|\{r\.get\('标注原文','')\}\" for r in rows if r\.get\('序号'\) is not None\)", p)
assert m9, 'rows_list line not found'
p = p.replace(m9.group(0), m9.group(0).replace("for r in rows if", "for r in _need_desc if"), 1)
# 兜底赋值只对_need_desc
m10 = re.search(r"for r in rows:\s*\n\s*r\['描述'\] = desc_map\.get\(r\.get\('序号'\), \(r\.get\('尺寸标准'\) or \{\}\)\.get\('note'\) or ''\)", p)
assert m10
p = p.replace(m10.group(0), "for r in _need_desc:" + NL + "                    r['描述'] = desc_map.get(r.get('序号'), (r.get('尺寸标准') or {}).get('note') or '')", 1)

# 导入_parse_dim_desc
if '_parse_dim_desc' not in p.split('class')[0]:
    p = p.replace("from services.callout_extraction import (",
                  "from services.callout_extraction import (\n    _parse_dim_desc,", 1)
open('callouts_phased.py', 'w', encoding='utf-8').write(p)
import ast; ast.parse(p)
print('phased ok')
