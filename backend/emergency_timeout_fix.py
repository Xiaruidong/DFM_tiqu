"""
紧急超时修复 - 专门针对示例4的超时问题
"""
import requests
import json
import time
from pathlib import Path

def emergency_solution():
    """紧急解决方案：直接调用AI，绕过复杂的后端处理"""

    # 示例4文件路径
    file_path = "d:/vue_project/DFM_TiQu/示例4-图纸.pdf"

    print("[EMERGENCY] 超时修复方案")
    print("=" * 60)
    print(f"测试文件: {Path(file_path).name}")

    try:
        start_time = time.time()

        # 直接调用API，使用llm_fast策略
        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}
            params = {'strategy': 'llm_fast'}  # 强制使用快速模式

            print("发送请求（使用llm_fast策略）...")
            response = requests.post(
                "http://localhost:8000/api/extract",
                files=files,
                params=params,
                timeout=90  # 90秒超时
            )

        elapsed_time = time.time() - start_time

        if response.status_code == 200:
            result = response.json()

            # 检查数据
            extracted_data = result.get('extracted_data', result)
            dimensions = extracted_data.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))

            print(f"\n[OK] 成功！耗时: {elapsed_time:.1f}秒")
            print(f"  尺寸数据: {dimension_count}行")
            print(f"  技术要求: {len(extracted_data.get('technical_requirements', []))}条")

            if dimension_count > 0:
                rows = dimensions.get('rows', [])
                print(f"\n前3行数据:")
                for i, row in enumerate(rows[:3]):
                    dim = row.get('尺寸标准', {})
                    value = dim.get('value', 'N/A')
                    unit = dim.get('unit', 'N/A')
                    upper = row.get('上公差', 'N/A')
                    lower = row.get('下公差', 'N/A')
                    print(f"  {i+1}. {value}{unit} 公差[{upper}, {lower}]")

                return {"success": True, "time": elapsed_time, "data": extracted_data}
            else:
                print("[WARN] 虽然成功，但未提取到尺寸数据")
                return {"success": True, "time": elapsed_time, "data": extracted_data, "warning": "no_dimensions"}

        elif response.status_code == 500:
            error_detail = response.json().get('detail', '未知错误')
            print(f"[ERROR] 服务器错误: {error_detail}")
            return {"success": False, "error": error_detail}
        else:
            print(f"[ERROR] HTTP错误: {response.status_code}")
            return {"success": False, "error": f"HTTP {response.status_code}"}

    except requests.exceptions.Timeout:
        elapsed_time = time.time() - start_time
        print(f"[TIMEOUT] 仍然超时（>{90}秒）")
        print("\n需要进一步优化...")

        # 提供降级方案
        print("\n降级方案建议:")
        print("1. 使用更简单的API策略")
        print("2. 检查是否可以只提取部分信息")
        print("3. 考虑使用前端直接调用AI API")

        return {"success": False, "error": "timeout", "time": elapsed_time}

    except Exception as e:
        print(f"[ERROR] 异常: {str(e)}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    result = emergency_solution()

    # 保存结果
    result_file = Path("test_results/emergency_fix_result.json")
    result_file.parent.mkdir(exist_ok=True)

    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump({
            'test_time': time.strftime('%Y-%m-%d %H:%M:%S'),
            'file': '示例4-图纸.pdf',
            'result': result
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存到: {result_file}")