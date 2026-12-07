"""
快速超时测试 - 测试单个文件的快速模式
"""
import requests
import json
import time
from pathlib import Path

def test_file_comparison(file_path: str):
    """对比标准模式和快速模式"""
    print(f"\n{'='*70}")
    print(f"对比测试: {Path(file_path).name}")
    print(f"{'='*70}")

    base_url = "http://localhost:8000"
    results = {}

    # 测试标准模式（如果时间允许）
    print("\n1. 测试快速模式 (llm_fast)...")
    try:
        start_time = time.time()
        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}
            params = {'strategy': 'llm_fast'}

            response = requests.post(
                f"{base_url}/api/extract",
                files=files,
                params=params,
                timeout=120  # 2分钟超时
            )

        elapsed_time = time.time() - start_time

        if response.status_code == 200:
            result = response.json()
            extracted_data = result.get('extracted_data', result)
            dimensions = extracted_data.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))

            print(f"  [OK] 快速模式成功")
            print(f"  耗时: {elapsed_time:.1f}秒")
            print(f"  尺寸数据: {dimension_count}行")
            print(f"  技术要求: {len(extracted_data.get('technical_requirements', []))}条")

            results['fast_mode'] = {
                'success': True,
                'time': elapsed_time,
                'dimensions': dimension_count,
                'data': extracted_data
            }

            # 显示前2行数据
            if dimension_count > 0:
                rows = dimensions.get('rows', [])
                print(f"  前2行数据:")
                for i, row in enumerate(rows[:2]):
                    dim = row.get('尺寸标准', {})
                    value = dim.get('value', 'N/A')
                    unit = dim.get('unit', 'N/A')
                    upper = row.get('上公差', 'N/A')
                    lower = row.get('下公差', 'N/A')
                    print(f"    {i+1}. {value}{unit} 公差[{upper}, {lower}]")
        else:
            print(f"  [ERROR] 快速模式失败: {response.status_code}")
            results['fast_mode'] = {'success': False, 'error': response.status_code}

    except requests.exceptions.Timeout:
        print(f"  [TIMEOUT] 快速模式超时")
        results['fast_mode'] = {'success': False, 'error': 'timeout'}
    except Exception as e:
        print(f"  [ERROR] 快速模式异常: {str(e)}")
        results['fast_mode'] = {'success': False, 'error': str(e)}

    # 保存结果
    result_file = Path("test_results/quick_test_result.json")
    result_file.parent.mkdir(exist_ok=True)

    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump({
            'file': str(file_path),
            'test_time': time.strftime('%Y-%m-%d %H:%M:%S'),
            'results': results
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存到: {result_file}")

    # 性能分析
    if results.get('fast_mode', {}).get('success'):
        fast_time = results['fast_mode']['time']
        print(f"\n性能分析:")
        print(f"  快速模式: {fast_time:.1f}秒")

        if fast_time < 60:
            print(f"  状态: ✅ 优秀（1分钟内完成）")
        elif fast_time < 120:
            print(f"  状态: ✅ 良好（2分钟内完成）")
        else:
            print(f"  状态: ⚠️ 需要进一步优化")

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        # 默认测试示例4（之前超时的文件）
        file_path = "d:/vue_project/DFM_TiQu/示例4-图纸.pdf"
    else:
        file_path = sys.argv[1]

    test_file_comparison(file_path)