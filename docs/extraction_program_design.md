# 图片信息提取程序设计方案

## 项目概述
通过大模型（DeepSeek V4）识别并提取图片中的结构化信息，输出为标准JSON格式。

## 技术栈
- **后端**: Python + FastAPI + DeepSeek API
- **前端**: Vue3 + TypeScript + Element Plus
- **数据格式**: JSON Schema

## 核心流程
```
文件上传 → 格式检测 → 图片/PDF处理 → LLM识别 → 结构化解析 → JSON输出
                  ↓
              PDF转图片(pdf2image)
```

## 目录结构
```
DFM_TiQu/
├── backend/
│   ├── main.py              # FastAPI服务入口
│   ├── services/
│   │   ├── extraction.py   # 信息提取服务
│   │   └── llm_client.py   # DeepSeek API客户端（支持PDF）
│   └── requirements.txt    # Python依赖
├── frontend/
│   └── src/
│       ├── components/
│       │   └── ImageUploader.vue  # 文件上传组件
│       └── types/
│           └── extraction.ts      # TypeScript类型定义
└── docs/
    ├── image_extraction_schema.json  # JSON Schema
    ├── extraction_program_design.md   # 设计文档
    └── extraction_prompt.txt          # LLM提示词模板
├── frontend/
│   └── src/
│       ├── components/
│       │   └── ImageUploader.vue  # 图片上传组件
│       └── types/
│           └── extraction.ts      # TypeScript类型定义
└── docs/
    ├── image_extraction_schema.json  # JSON Schema
    └── extraction_prompt.txt        # LLM提示词模板
```

## DeepSeek API调用示例

```python
from openai import OpenAI

client = OpenAI(
    api_key="your-deepseek-api-key",
    base_url="https://api.deepseek.com"
)

response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "请提取这张图片中的结构化信息"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{base64_image}"
                    }
                }
            ]
        }
    ]
)
```

## Prompt设计要点
1. 明确输出格式（JSON Schema）
2. 指定字段类型和约束
3. 处理特殊情况（截断、符号）
4. 提供示例输出
