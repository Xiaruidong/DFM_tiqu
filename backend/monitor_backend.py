"""
实时监控后台日志的工具脚本
"""
import subprocess
import time
import requests
import os

def test_backend_request():
    """发送测试请求并查看后台响应"""
    print("=" * 60)
    print("测试后台服务状态")
    print("=" * 60)

    # 1. 健康检查
    print("\n1. 健康检查:")
    try:
        response = requests.get('http://localhost:8000/api/health', timeout=5)
        print(f"   状态: {response.status_code}")
        print(f"   响应: {response.json()}")
    except Exception as e:
        print(f"   失败: {e}")

    # 2. 检查端点可用性
    print("\n2. 检查主要端点:")
    endpoints = [
        ("/api/extract", "普通提取"),
        ("/api/extract-stream", "流式提取"),
        ("/api/extract-fast", "快速提取"),
    ]

    for endpoint, name in endpoints:
        try:
            # 发送OPTIONS请求检查端点是否存在
            response = requests.options(f'http://localhost:8000{endpoint}', timeout=3)
            print(f"   {name} ({endpoint}): 存在")
        except:
            print(f"   {name} ({endpoint}): 可能不存在或无响应")

    # 3. 检查uploads目录
    print("\n3. 检查上传文件目录:")
    upload_dir = "d:/vue_project/DFM_TiQu/backend/uploads"
    if os.path.exists(upload_dir):
        files = os.listdir(upload_dir)
        print(f"   找到 {len(files)} 个历史文件")
        if files:
            latest_file = max(files, key=lambda f: os.path.getmtime(os.path.join(upload_dir, f)))
            latest_path = os.path.join(upload_dir, latest_file)
            mtime = os.path.getmtime(latest_path)
            print(f"   最新文件: {latest_file} ({time.strftime('%H:%M:%S', time.localtime(mtime))})")
    else:
        print("   uploads目录不存在")

    # 4. 模拟一个小请求测试
    print("\n4. 发送测试请求（使用小图片测试）:")
    test_files = [
        "d:/vue_project/DFM_TiQu/backend/test_ocr_page.png",
        "d:/vue_project/DFM_TiQu/backend/test_page_1.png"
    ]

    for test_file in test_files:
        if os.path.exists(test_file):
            print(f"   找到测试文件: {test_file}")

            # 发送流式提取请求
            print("   发送流式提取请求...")
            try:
                with open(test_file, 'rb') as f:
                    files = {'file': (os.path.basename(test_file), f, 'image/png')}
                    params = {'strategy': 'llm_only'}

                    # 发送请求但不等待完整响应，只测试连接
                    response = requests.post(
                        'http://localhost:8000/api/extract-stream',
                        files=files,
                        params=params,
                        stream=True,
                        timeout=10
                    )

                    print(f"   响应状态: {response.status_code}")
                    print(f"   Content-Type: {response.headers.get('Content-Type')}")

                    # 读取前几个事件看看
                    event_count = 0
                    for line in response.iter_lines():
                        if line:
                            event_count += 1
                            print(f"   收到事件 #{event_count}: {line.decode('utf-8')[:100]}...")
                            if event_count >= 3:  # 只看前3个事件
                                break

                    print(f"   测试完成，收到 {event_count} 个事件")
                    break  # 只测试第一个文件

            except Exception as e:
                print(f"   测试失败: {e}")
            break

    print("\n" + "=" * 60)
    print("监控完成")
    print("=" * 60)

    print("\n建议：")
    print("1. 如果看到SSE事件，说明后台服务正常")
    print("2. 如果没有收到事件，检查后台服务日志")
    print("3. 前端问题可能是SSE连接或事件处理逻辑")

if __name__ == "__main__":
    test_backend_request()
