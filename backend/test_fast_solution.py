"""
测试快速尺寸提取API - 验证超时解决方案
"""
import requests
import json
import time
from pathlib import Path

def test_fast_dimensions_api(file_path: str):
    """测试快速尺寸提取API"""
    print(f"测试快速API: {Path(file_path).name}")
    print("=" * 60)

    try:
        start_time = time.time()

        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}

            print("发送请求到快速API (端口8001)...")
            response = requests.post(
                "http://localhost:8001/api/extract-dimensions-fast",
                files=files,
                timeout=70  # 70秒超时
            )

        elapsed_time = time.time() - start_time

        if response.status_code == 200:
            result = response.json()

            dimensions = result.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))

            print(f"\n[SUCCESS] 快速提取成功！")
            print(f"  处理时间: {elapsed_time:.1f}秒")
            print(f"  尺寸数据: {dimension_count}行")

            if dimension_count > 0:
                rows = dimensions.get('rows', [])
                print(f"\n前5行尺寸数据:")
                for i, row in enumerate(rows[:5]):
                    dim = row.get('尺寸标准', {})
                    value = dim.get('value', 'N/A')
                    unit = dim.get('unit', 'N/A')
                    upper = row.get('上公差', 'N/A')
                    lower = row.get('下公差', 'N/A')
                    print(f"  {i+1}. 序号{row.get('序号', i+1)}: {value}{unit} 公差[{upper}, {lower}]")

            # 保存结果
            result_file = Path("test_results/fast_api_result.json")
            result_file.parent.mkdir(exist_ok=True)

            with open(result_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'file': str(file_path),
                    'test_time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'elapsed_time': elapsed_time,
                    'dimension_count': dimension_count,
                    'result': result
                }, f, ensure_ascii=False, indent=2)

            print(f"\n结果已保存到: {result_file}")

            # 性能评估
            if elapsed_time < 60:
                print(f"[EXCELLENT] 性能优秀！{elapsed_time:.1f}秒完成")
            elif elapsed_time < 90:
                print(f"[GOOD] 性能良好，{elapsed_time:.1f}秒完成")
            else:
                print(f"[ACCEPTABLE] 可接受，{elapsed_time:.1f}秒完成")

            return {"success": True, "time": elapsed_time, "count": dimension_count}

        else:
            error_detail = response.json().get('detail', '未知错误')
            print(f"[ERROR] API错误: {error_detail}")
            return {"success": False, "error": error_detail}

    except requests.exceptions.Timeout:
        elapsed_time = time.time() - start_time
        print(f"[TIMEOUT] 仍然超时（>{70}秒）")
        return {"success": False, "error": "timeout", "time": elapsed_time}

    except Exception as e:
        print(f"[ERROR] 测试异常: {str(e)}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    # 测试示例4（之前超时的文件）
    file_path = "d:/vue_project/DFM_TiQu/示例4-图纸.pdf"

    result = test_fast_dimensions_api(file_path)

    print(f"\n最终结果: {'成功' if result['success'] else '失败'}")
    if result['success']:
        print(f"处理时间: {result['time']:.1f}秒")
        print(f"提取数据: {result['count']}行尺寸数据")
        print(f"\n结论: 快速API{'能解决超时问题！' if result['time'] < 90 else '仍需优化'}")
    else:
        print(f"错误: {result['error']}")