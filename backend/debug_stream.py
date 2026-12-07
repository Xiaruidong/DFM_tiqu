"""
调试SSE流式端点
"""
import requests
import time
import sys

def test_stream_endpoint():
    """测试流式端点"""
    print("=" * 60)
    print("调试SSE流式端点")
    print("=" * 60)

    # 准备测试文件
    test_file = r"d:\vue_project\DFM_TiQu\backend\test_ocr_page.png"

    print(f"\n1. 使用测试文件: {test_file}")

    try:
        with open(test_file, 'rb') as f:
            files = {'file': ('test.png', f, 'image/png')}
            params = {'strategy': 'llm_only'}

            print("2. 发送流式请求...")
            response = requests.post(
                'http://localhost:8000/api/extract-stream',
                files=files,
                params=params,
                stream=True,
                timeout=30
            )

            print(f"3. 响应状态: {response.status_code}")
            print(f"4. Content-Type: {response.headers.get('Content-Type')}")

            if response.status_code == 200:
                print("5. 开始接收SSE事件...")

                event_count = 0
                start_time = time.time()

                for line in response.iter_lines(decode_unicode=True):
                    if line:
                        event_count += 1
                        elapsed = time.time() - start_time
                        print(f"   事件#{event_count} ({elapsed:.1f}s): {line[:100]}")

                        # 只显示前5个事件，避免太多输出
                        if event_count >= 5:
                            print("   ... (后续事件省略)")
                            break

                print(f"\n6. 总共收到 {event_count} 个事件")

            else:
                print(f"错误响应: {response.text[:200]}")

    except requests.exceptions.Timeout:
        print("请求超时 - 这表明后端可能在处理请求但没有发送事件")
    except Exception as e:
        print(f"请求异常: {str(e)}")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    test_stream_endpoint()
