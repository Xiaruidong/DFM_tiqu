---
name: dfm-extraction
description: 工程图纸信息提取（DFM）。分步调用图纸提取服务的原子接口：上传图纸→符号检测与圈号识别→校验→尺寸精读→完整提取，产出尺寸公差/形位公差/材料镀层/磁性能/技术要求等结构化数据。适用于需要从工程图纸（PDF/图片）提取制造与检验信息的场景。
---

# 工程图纸信息提取 Skill（DFM Extraction）

## 服务地址

- 后端基址：`http://<后端IP>:8002`（下称 `{BASE}`）
- 所有接口返回 JSON；除 upload/detect 为 multipart 外均为 JSON body
- 长耗时步骤（detect / dimensions / full_extract / reread）**必须用异步模式**：请求时带 `"async_run": true`（或 Form 字段），立即返回 `job_id`，然后轮询 `GET {BASE}/tools/steps/job/{job_id}`，`status=done` 后取 `result`

## 标准流程

```
① upload ──► ② detect(异步) ──► ③ 校验rows ──► ④ confirm ──► ⑤ dimensions(异步) ──► ⑥ full_extract(异步)
                                    │
                                    └─ 可疑符号 → reread(异步) 修正后再 confirm
```

### ① 上传图纸

```
POST {BASE}/tools/steps/upload        (multipart/form-data, 字段名 file)
→ { "file_key": "step_1734..._ab12cd.pdf", "filename": "A5.pdf", "size": 123456 }
```

支持 PNG/JPG/PDF，≤50MB。`file_key` 供后续步骤复用，无需重复上传。

### ② 符号检测 + 圈号识别（阶段1）

```
POST {BASE}/tools/steps/detect        (multipart, 字段: file_key, async_run=true)
→ { "async": true, "job_id": "job_xxx", "job_url": "/tools/steps/job/job_xxx" }
轮询 job_url，done 后 result 内含:
  - task_id        后续步骤凭此操作（state.json 已落盘，可跨请求恢复）
  - mode           callout=带圈序号图纸 / direct=无序号直接标注
  - rows[]         每个符号: {idx, digit(圈号), conf, crop(裁剪图URL), page, x, y, w, h}
  - annotated_image  标注图URL（灰框标记所有检测到的符号）
```

### ③ 校验 rows（智能体可代劳）

逐行检查：圈号是否重复/缺失、置信度低的行（conf 低或提示"未识别"）。
- 删错行：直接从 symbols 里去掉
- 改圈号：修改 digit
- 补漏：加到 added_points（需 page/x/y/w/h，PDF pt 坐标，可参考 annotated_image）
- 单个可疑符号可用 reread 换个大裁剪框重读：

```
POST {BASE}/tools/steps/reread        body: {task_id, page, x, y, w, h, async_run: true}
```

### ④ 保存核对结果

```
POST {BASE}/tools/steps/confirm       body: {source_file: "A5.pdf", rows: [...确认后的行...]}
→ { "history_id": "...", "saved_count": 13 }
```

### ⑤ 尺寸精读（阶段2）

```
POST {BASE}/tools/steps/dimensions    body: {
  task_id, async_run: true,
  symbols: [{idx, digit}, ...],          // 保留的符号（可改过圈号）
  added_points: [{page, x, y, w, h, digit}]  // 补漏的点
}
→ result.rows[]: {序号, 尺寸, 上公差, 下公差, 类型, 描述, 原文, 证据图}
```

内部流程：整图三视图解读 → few-shot 尺寸精读 → 未读出的自适应大窗口重读 → 文字型尺寸兜底 → 表面粗糙度。

### ⑥ 完整提取（材料/技术要求等）

```
POST {BASE}/tools/steps/full_extract  body: {file_key, async_run: true, confirmed_dims: [...可选，⑤的结果]}
→ result: {dimensions, material_coating(材料牌号/镀层/磁性能), technical_requirements[], drawing_info}
```

建议在 ⑤ 之后调用并把⑤的 rows 传入 confirmed_dims，核对过的尺寸会合入最终结果。

### 辅助接口

```
GET {BASE}/tools/steps/schema                      步骤自描述（参数/返回结构）
GET {BASE}/tools/steps/state?task_id=xxx           查询任务落盘状态（符号坐标/模式/进度）
GET {BASE}/tools/steps/history                     历史任务清单（?strategy=&filename=&limit= 倒序+摘要）
GET {BASE}/tools/steps/history/{history_id}        历史任务完整详情（尺寸/材料/技术要求等）
GET {BASE}/tools/steps/job/{job_id}                轮询异步作业
```

历史 strategy 口径：`callout_confirm`=符号级核对结果，`llm_only`=完整提取；同一图纸先有核对再有完整提取，用户问"上次提取的结果"时用 filename 过滤 history 再取最新一条详情。

## 使用守则

1. **图纸类型判断**：detect 返回的 mode 会自动判别；callout 走 ①→⑤ 全流程，direct 模式 rows 是锚点（尺寸文本位置），同样走流程但 digit 多为空
2. **不要跳过校验**：③ 是准确率的关键闭环——圈号错位会让尺寸对不上号；宁可 reread 也不要猜
3. **幂等/缓存**：同文件重复 full_extract 会命中 md5 缓存（秒回）；task_id 落盘，阶段2可断点恢复
4. **结果口径**：尺寸带公差上下限；类型含 linear/diameter/angular/平面度/平行度等；描述字段是润色后的一句话说明；置信度低的行会有 low_confidence 标记，提示人工复核
5. **失败处理**：job status=failed 时看 error 字段；401=模型token失效（联系管理员），404=task/file_key不存在（重新upload/detect）
