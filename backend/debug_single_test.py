"""
单个文件测试和调试脚本
"""
import requests
import json
import sys

def test_single_file_debug(file_path: str, strategy: str = "llm_only"):
    """测试单个文件并输出详细响应"""
    print(f"测试文件: {file_path}")
    print(f"提取策略: {strategy}")
    print("=" * 50)

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (file_path.split('/')[-1], f, 'application/pdf')}
            params = {'strategy': strategy}

            print("发送API请求...")
            response = requests.post(
                "http://localhost:8000/api/extract",
                files=files,
                params=params,
                timeout=120
            )

        print(f"HTTP状态码: {response.status_code}")

        if response.status_code == 200:
            result = response.json()

            print("\n完整响应数据:")
            print(json.dumps(result, indent=2, ensure_ascii=False))

            # 重点检查尺寸数据
            dimensions = result.get('dimensions', {})
            rows = dimensions.get('rows', [])

            print(f"\n尺寸数据行数: {len(rows)}")
            if rows:
                print("前3行尺寸数据:")
                for i, row in enumerate(rows[:3]):
                    print(f"  {i+1}. {row}")
            else:
                print("没有提取到尺寸数据！")

            return result
        else:
            print(f"API错误: {response.text}")
            return None

    except Exception as e:
        print(f"测试异常: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python debug_single_test.py <文件路径> [策略]")
        sys.exit(1)

    file_path = sys.argv[1]
    strategy = sys.argv[2] if len(sys.argv) > 2 else "llm_only"

    test_single_file_debug(file_path, strategy)