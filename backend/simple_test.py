"""
简化测试脚本 - 测试单个文件并监控后端日志
"""
import requests
import json
import time
import threading

def monitor_backend_output():
    """监控后端输出的线程"""
    try:
        with open("C:/Users/13223/AppData/Local/Temp/claude/d--vue-project-DFM-TiQu/77eee0a0-e43e-4852-8f87-5481772e4ba3/tasks/bcjyvbkos.output", 'r', encoding='utf-8', errors='replace') as f:
            f.seek(0, 2)  # 移动到文件末尾
            while True:
                line = f.readline()
                if line:
                    print(f"[后端日志] {line.strip()}")
                else:
                    time.sleep(0.1)
    except:
        pass

def test_single_file_simple(file_path: str):
    """简单的单文件测试"""
    print(f"测试文件: {file_path}")
    print("=" * 60)

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (file_path.split('/')[-1], f, 'application/pdf')}
            params = {'strategy': 'llm_only'}

            print("发送API请求到后端...")
            start_time = time.time()

            response = requests.post(
                "http://localhost:8000/api/extract",
                files=files,
                params=params,
                timeout=180  # 3分钟超时
            )

            elapsed_time = time.time() - start_time
            print(f"请求完成，耗时: {elapsed_time:.1f}秒")
            print(f"HTTP状态码: {response.status_code}")

        if response.status_code == 200:
            try:
                result = response.json()

                print("\n响应结构:")
                print(f"- metadata: {bool(result.get('metadata'))}")
                print(f"- dimensions: {bool(result.get('dimensions'))}")
                print(f"- material_coating: {bool(result.get('material_coating'))}")
                print(f"- technical_requirements: {bool(result.get('technical_requirements'))}")
                print(f"- drawing_info: {bool(result.get('drawing_info'))}")

                # 检查尺寸数据
                dimensions = result.get('dimensions', {})
                rows = dimensions.get('rows', [])
                print(f"\n尺寸数据行数: {len(rows)}")

                if rows:
                    print("前2行尺寸数据:")
                    for i, row in enumerate(rows[:2]):
                        print(f"  {i+1}. {json.dumps(row, ensure_ascii=False)}")
                else:
                    print("没有提取到尺寸数据！")
                    # 打印dimensions的完整内容用于调试
                    print(f"完整dimensions数据: {json.dumps(dimensions, indent=2, ensure_ascii=False)}")

            except json.JSONDecodeError as e:
                print(f"JSON解析错误: {e}")
                print(f"响应内容: {response.text[:500]}")
        else:
            print(f"API错误响应: {response.text[:500]}")

    except requests.exceptions.Timeout:
        print(f"请求超时（>180秒）")
    except Exception as e:
        print(f"测试异常: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python simple_test.py <文件路径>")
        print("示例: python simple_test.py ../../示例2-图纸.pdf")
        sys.exit(1)

    file_path = sys.argv[1]
    test_single_file_simple(file_path)