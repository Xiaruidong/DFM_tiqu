# PDF支持说明

## 概述
系统现在支持图片（PNG、JPG）和PDF格式的工程图纸信息提取。

## PDF处理流程

```
PDF上传 → pdf2image转换 → 多页图片 → 逐页识别 → 结果合并
```

## 技术实现

### 依赖安装
```bash
# Python依赖
pip install pdf2image Pillow

# 系统依赖（Windows）
# 下载并安装 poppler：http://blog.alivate.com.au/poppler-windows/
# 添加到系统PATH

# 系统依赖（Linux）
sudo apt-get install poppler-utils

# 系统依赖（macOS）
brew install poppler
```

### 配置参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| dpi | 200 | 转换DPI，影响清晰度和处理速度 |
| format | png | 输出图片格式 |
| threads | 1 | 并发处理线程数 |

### API调用示例

```bash
# 单页PDF
curl -X POST http://localhost:8000/api/extract \
  -F "file=@drawing.pdf"

# 多页PDF（自动处理所有页）
# 返回结果包含每页的提取信息

# 指定页码（待实现）
curl -X POST "http://localhost:8000/api/extract?page=1" \
  -F "file=@drawing.pdf"
```

## 输出格式差异

### 图片输出
```json
{
  "extracted_data": {
    "metadata": {...},
    "dimensions": {...},
    "material_coating": {...},
    "technical_requirements": [...]
  }
}
```

### PDF输出（多页）
```json
{
  "extracted_data": {
    "metadata": {
      "document_type": "工程图纸（PDF）",
      "total_pages": 3,
      "processed_pages": 3,
      "pages": [
        {
          "metadata": {"page_number": 1, ...},
          "dimensions": {...},
          "material_coating": {...},
          "technical_requirements": [...]
        },
        {
          "metadata": {"page_number": 2, ...},
          ...
        }
      ]
    }
  }
}
```

## 性能考虑

| PDF页数 | 预计处理时间 | 内存占用 |
|---------|-------------|----------|
| 1-3页 | 5-15秒 | ~200MB |
| 4-10页 | 20-60秒 | ~500MB |
| 10+页 | 需要分批处理 | 建议1GB+ |

## 错误处理

- **PDF损坏**: 返回400错误
- **转换失败**: 返回500错误，包含详细错误信息
- **部分页面失败**: 继续处理其他页面，标记失败页码

## 优化建议

1. **大PDF文件**: 
   - 使用分页上传
   - 降低DPI（150而非200）
   - 考虑异步处理

2. **性能优化**:
   - 缓存已转换的图片
   - 使用多线程转换
   - 并行调用LLM API

3. **用户体验**:
   - 显示处理进度
   - 提供预览功能
   - 支持取消操作
