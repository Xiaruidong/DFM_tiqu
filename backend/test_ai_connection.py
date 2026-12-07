"""
测试AI服务连接
"""
import os
from dotenv import load_dotenv
import requests

# 加载环境变量
load_dotenv()

def test_ai_connection():
    """测试AI服务连接"""
    print("=" * 60)
    print("测试AI服务连接")
    print("=" * 60)

    api_key = os.getenv("DEEPSEEK_API_KEY")
    vision_model = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")

    print(f"\n1. API密钥: {'已配置' if api_key else '未配置'}")
    print(f"2. 模型: {vision_model}")

    if not api_key:
        print("[错误] 未找到API密钥，无法测试")
        return

    print("\n3. 测试AI连接...")

    # 构建简单的测试请求
    api_url = "https://api.deepseek.com/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    # 简单的文本测试
    test_payload = {
        "model": vision_model,
        "messages": [
            {
                "role": "user",
                "content": "你好，请回复'连接成功'"
            }
        ],
        "max_tokens": 50
    }

    try:
        print("   发送测试请求到AI服务...")
        response = requests.post(api_url, json=test_payload, headers=headers, timeout=30)

        print(f"   响应状态: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            print(f"   [成功] AI连接成功!")
            print(f"   响应: {result.get('choices', [{}])[0].get('message', {}).get('content', '无响应内容')}")
        else:
            print(f"   [失败] AI连接失败")
            print(f"   错误: {response.text[:200]}")

    except requests.exceptions.Timeout:
        print("   [超时] AI请求超时")
    except Exception as e:
        print(f"   [异常] AI连接异常: {str(e)}")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    test_ai_connection()
