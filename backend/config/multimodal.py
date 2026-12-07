# 多模态AI客户端配置
MULTIMODAL_CONFIG = {
    # 主模型
    "primary": {
        "provider": "openai",
        "model": "gpt-4-vision-preview",
        "api_key": "your-openai-api-key"
    },
    # 备用方案
    "fallback": {
        "provider": "anthropic",
        "model": "claude-3-opus-20240229",
        "api_key": "your-anthropic-api-key"
    }
}

# 支持的视觉模型
SUPPORTED_VISION_MODELS = [
    "gpt-4-vision-preview",
    "gpt-4o",
    "claude-3-opus-20240229",
    "claude-3-sonnet-20240229"
]