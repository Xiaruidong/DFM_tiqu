# 真实AI提取设置指南

## 🤖 获得真实AI识别结果的方法

### 方法1：OpenAI GPT-4 Vision（推荐）

#### 1. 获取API密钥
- 访问 https://platform.openai.com/
- 注册/登录账号
- 在API Keys页面创建新密钥
- 复制密钥

#### 2. 配置环境变量
编辑 `backend/.env` 文件：
```
OPENAI_API_KEY=sk-your-openai-key-here
ENABLE_REAL_AI=true
PRIMARY_VISION_MODEL=gpt-4-vision-preview
```

#### 3. 重启服务
```bash
cd backend
python main.py
```

#### 4. 测试真实提取
```bash
curl -X POST -F "file=@your-image.png" \
  http://localhost:8000/api/extract
```

### 方法2：Anthropic Claude Vision

#### 1. 获取API密钥
- 访问 https://console.anthropic.com/
- 注册/登录账号
- 在API Keys页面创建密钥

#### 2. 配置环境变量
```
ANTHROPIC_API_KEY=your-anthropic-key-here
ENABLE_REAL_AI=true
FALLBACK_MODEL=claude-3-opus-20240229
```

### 方法3：OCR集成方案

如果不想使用付费API，可以集成开源OCR：

#### Tesseract OCR
```bash
pip install pytesseract
pip install Pillow
```

#### 配置Tesseract
```python
import pytesseract
from PIL import Image

def extract_text_from_image(image_path):
    image = Image.open(image_path)
    text = pytesseract.image_to_string(image, lang='chi_sim+eng')
    return text
```

## 🔧 环境变量说明

| 变量名 | 说明 | 必需 |
|--------|------|------|
| `DEEPSEEK_API_KEY` | DeepSeek API密钥 | ✅ |
| `OPENAI_API_KEY` | OpenAI视觉模型密钥 | ❌ |
| `ANTHROPIC_API_KEY` | Anthropic Claude密钥 | ❌ |
| `ENABLE_REAL_AI` | 启用真实AI识别 | ❌ |
| `PRIMARY_VISION_MODEL` | 主视觉模型 | ❌ |

## 💡 推荐配置

### 开发环境
```
DEEPSEEK_API_KEY=your-key
OPENAI_API_KEY=your-openai-key
ENABLE_REAL_AI=true
PRIMARY_VISION_MODEL=gpt-4-vision-preview
```

### 演示环境（当前）
```
DEEPSEEK_API_KEY=sk-你的DeepSeek API Key
ENABLE_REAL_AI=false
```

## 🎯 真实vs测试数据对比

### 真实AI提取（ENABLE_REAL_AI=true）
- ✅ 实际识别图片内容
- ✅ 提取真实表格数据
- ✅ 准确的材料规格
- ✅ 真实的技术要求

### 测试数据（ENABLE_REAL_AI=false）
- ⚠️ 模拟的结构化数据
- ⚠️ 固定的示例值
- ⚠️ 仅用于功能演示

## 🚀 快速启用真实AI

1. 编辑 `backend/.env` 文件
2. 添加你的OpenAI API密钥
3. 设置 `ENABLE_REAL_AI=true`
4. 重启后端服务
5. 上传真实图片测试

## ⚠️ 注意事项

- OpenAI API按使用量计费
- GPT-4 Vision价格相对较高
- 建议设置使用限制和监控
- 定期检查API费用

## 🔍 验证配置

检查API是否正确配置：
```bash
curl -X POST -F "file=@test.png" \
  http://localhost:8000/api/extract
```

如果返回真实提取的数据而非固定示例值，说明配置成功！
