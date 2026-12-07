# 1) llm_client: 提示词追加已核对尺寸上下文
s = open('services/llm_client.py', encoding='utf-8').read()
anchor1 = "    def _build_requirement_prompt(self) -> str:"
assert anchor1 in s
old_head = '        return """你是专业的工程图纸技术要求提取专家。请仔细分析这张工程图纸，提取所有技术要求和质量标准。'
new_head = '''        ctx = getattr(self, "confirmed_dims_context", "")
        ctx_block = ("\\n\\n【已人工核对的尺寸数据（序号:标注原文）——解读技术要求时请引用这些确切数值，例如把'关键尺寸符合要求'具体化为哪些序号；不要更改这些数值】\\n" + ctx) if ctx else ""
        return """你是专业的工程图纸技术要求提取专家。请仔细分析这张工程图纸，提取所有技术要求和质量标准。'''
assert old_head in s
s = s.replace(old_head, new_head, 1)
# requirement prompt 结尾拼接ctx_block：找该return字符串的结尾
old_tail1 = "请仔细查看图纸，完整提取图纸中全部技术要求、质量标准和备注说明。\"\"\""
if old_tail1 in s:
    s = s.replace(old_tail1, "请仔细查看图纸，完整提取图纸中全部技术要求、质量标准和备注说明。\"\"\" + ctx_block", 1)
else:
    # 兜底：在材料prompt前找requirement return块结尾
    import re
    m = re.search(r'(def _build_requirement_prompt.*?)(\n    def _build_drawing_info_prompt)', s, re.S)
    assert m, 'requirement block not found'
    block = m.group(1)
    s = s.replace(block, block.replace('"""', '""" + ctx_block', 1) if block.rstrip().endswith('"""') else block, 1)

# material prompt 同样注入
old_head2 = '        return """你是专业的工程图纸材料信息提取专家。请仔细分析这张工程图纸，提取材料与镀层相关信息。'
new_head2 = '''        ctx2 = getattr(self, "confirmed_dims_context", "")
        ctx_block2 = ("\\n\\n【已人工核对的尺寸数据（供交叉参考，不要输出这些数据）】\\n" + ctx2) if ctx2 else ""
        return """你是专业的工程图纸材料信息提取专家。请仔细分析这张工程图纸，提取材料与镀层相关信息。'''
assert old_head2 in s
s = s.replace(old_head2, new_head2, 1)
import re
m2 = re.search(r'def _build_material_prompt.*?请仔细查看图纸，完整提取图纸中全部材料、镀层、磁性能信息。"""', s, re.S)
assert m2
s = s.replace(m2.group(0), m2.group(0) + " + ctx_block2", 1)
open('services/llm_client.py', 'w', encoding='utf-8').write(s)
import ast; ast.parse(s); print('llm_client ok')

# 2) extraction service 透传
e = open('services/extraction.py', encoding='utf-8').read()
old3 = "    def extract_stream(self, file_path: str, progress_callback=None, strategy: str = \"llm_only\") -> dict:"
new3 = """    def extract_stream(self, file_path: str, progress_callback=None, strategy: str = "llm_only",
                       confirmed_dims: str = "") -> dict:"""
assert old3 in e; e = e.replace(old3, new3, 1)
old4 = """            else:  # llm_only (default)
                result = self.client.extract_info_stream("""
new4 = """            else:  # llm_only (default)
                self.client.confirmed_dims_context = (confirmed_dims or "")[:3000]
                result = self.client.extract_info_stream("""
assert old4 in e; e = e.replace(old4, new4, 1)
open('services/extraction.py', 'w', encoding='utf-8').write(e)
import ast; ast.parse(e); print('extraction ok')

# 3) main.py: extract-stream 接收 confirmed_dims
m = open('main.py', encoding='utf-8').read()
old5 = '                result = extraction_service.extract_stream(str(temp_path), progress_callback, strategy)'
new5 = '''                result = extraction_service.extract_stream(
                    str(temp_path), progress_callback, strategy,
                    confirmed_dims=(form_confirmed_dims or ""))'''
assert old5 in m
m = m.replace(old5, new5, 1)
# 端点签名加Form参数（找到该端点定义）
import re
sig = re.search(r'async def extract_info_stream\(([^)]*)\):', m)
assert sig, 'endpoint sig not found'
if 'confirmed_dims' not in sig.group(1):
    m = m.replace(sig.group(0), sig.group(0).replace('):', ',\n    confirmed_dims: Optional[str] = Form(None)\n):'), 1)
# 函数体内定义form变量
m = m.replace(new5, '''                form_confirmed_dims = confirmed_dims or ""
                result = extraction_service.extract_stream(
                    str(temp_path), progress_callback, strategy,
                    confirmed_dims=form_confirmed_dims)''', 1)
open('main.py', 'w', encoding='utf-8').write(m)
import ast; ast.parse(m); print('main ok')

# 4) callouts_phased: 阶段2结果加"描述"字段（整页一次调用生成逐序号一句话描述）
p = open('callouts_phased.py', encoding='utf-8').read()
old6 = '''        # 粗糙度
        rough_rows = []'''
new6 = '''        # 逐行描述生成（一次调用：整页+行清单 → 每个序号一句话描述）
        try:
            if rows:
                DESC_PROMPT_TMPL = (
                    "这是工程图纸整页。下面是已提取的尺寸清单（格式：序号|标注原文）。"
                    "请为每个序号写一句简短描述（该尺寸控制零件的什么部位/什么特性，"
                    "可结合视图位置与整体解读；不超过30字，不确定就写'-'）。只输出：序号|描述 每行一条。\\n\\n清单：\\n{list_}"
                )
                rows_list = "\\n".join(f"{r['序号']}|{r['标注原文']}" for r in rows if r.get("序号") is not None)
                page0 = pages[0].copy()
                if max(page0.size) > 1400:
                    sc = 1400 / max(page0.size)
                    page0 = page0.resize((int(page0.size[0] * sc), int(page0.size[1] * sc)), Image.LANCZOS)
                out = self.svc._ask(DESC_PROMPT_TMPL.replace("{list_}", rows_list), _to_png_bytes(page0))
                import re as _redesc
                desc_map = {}
                for line in (out or "").splitlines():
                    dm = _redesc.match(r"^\\s*(\\d{1,2})\\s*\\|\\s*(.+?)\\s*$", line)
                    if dm:
                        desc_map[int(dm.group(1))] = dm.group(2)
                for r in rows:
                    r["描述"] = desc_map.get(r.get("序号"), r.get("尺寸标准", {}).get("note") or "")
                print(f"[阶段2] 生成行描述 {len(desc_map)} 条")
        except Exception as e:
            print(f"[阶段2] 描述生成失败(跳过): {e}")
            for r in rows:
                r.setdefault("描述", r.get("尺寸标准", {}).get("note") or "")

        # 粗糙度
        rough_rows = []'''
assert old6 in p
p = p.replace(old6, new6, 1)
open('callouts_phased.py', 'w', encoding='utf-8').write(p)
import ast; ast.parse(p); print('phased ok')
