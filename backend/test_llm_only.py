"""
使用llm_only策略的批量测试
"""
import requests
import json
import time
from pathlib import Path
from datetime import datetime

# API配置
API_URL = "http://localhost:8000"

# 测试文件列表
test_files = [
    ("示例2-图纸.pdf", "llm_only"),
    ("示例3-图纸.pdf", "llm_only"),
    ("示例4-图纸.pdf", "llm_only"),
    ("示例5-图纸.pdf", "llm_only")
]

# 结果存储
results = {
    "test_time": datetime.now().isoformat(),
    "test_strategy": "llm_only",
    "results": {}
}

def test_single_file(file_path: str, strategy: str = "llm_only"):
    """测试单个文件"""
    print(f"\n{'='*50}")
    print(f"开始测试: {file_path}")
    print(f"提取策略: {strategy}")
    print(f"{'='*50}")

    try:
        # 读取文件
        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}
            params = {'strategy': strategy}

            start_time = time.time()
            # 调用API
            response = requests.post(
                f"{API_URL}/api/extract",
                files=files,
                params=params,
                timeout=180  # 3分钟超时
            )

        elapsed_time = time.time() - start_time

        if response.status_code == 200:
            result = response.json()
            print(f"[OK] 提取成功，耗时: {elapsed_time:.1f}秒")

            # 打印关键结果
            extracted_data = result.get('extracted_data', result)  # 兼容不同的返回格式
            dimensions = extracted_data.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))
            material_count = len(extracted_data.get('material_coating', {}).get('材料', {}))
            coating_count = len(extracted_data.get('material_coating', {}).get('镀层', {}))
            tech_req_count = len(extracted_data.get('technical_requirements', []))

            print(f"  - 尺寸数据: {dimension_count} 行")
            print(f"  - 技术要求: {tech_req_count} 条")
            print(f"  - 材料信息: {material_count} 项")
            print(f"  - 镀层信息: {coating_count} 项")

            # 显示前2行尺寸数据
            if dimension_count > 0:
                rows = dimensions.get('rows', [])
                print(f"  前2行尺寸数据:")
                for i, row in enumerate(rows[:2]):
                    dim_standard = row.get('尺寸标准', {})
                    value = dim_standard.get('value', 'N/A')
                    unit = dim_standard.get('unit', 'N/A')
                    upper_tol = row.get('上公差', 'N/A')
                    lower_tol = row.get('下公差', 'N/A')
                    print(f"    {i+1}. {value}{unit} 公差[{upper_tol}, {lower_tol}]")

            return {
                "success": True,
                "status_code": response.status_code,
                "elapsed_time": elapsed_time,
                "data": extracted_data,
                "summary": {
                    "dimension_count": dimension_count,
                    "tech_req_count": tech_req_count,
                    "material_count": material_count,
                    "coating_count": coating_count
                }
            }
        else:
            error_msg = response.json().get('detail', '未知错误')
            print(f"[ERROR] 提取失败: {error_msg}")
            return {
                "success": False,
                "status_code": response.status_code,
                "error": error_msg
            }

    except Exception as e:
        print(f"[ERROR] 测试异常: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }

def main():
    """主测试函数"""
    print("="*60)
    print("工程图纸信息提取 - LLM Only策略批量测试")
    print("="*60)

    # 查找测试文件
    base_dir = Path(__file__).parent.parent

    for filename, strategy in test_files:
        file_path = base_dir / filename
        if file_path.exists():
            print(f"\n处理文件: {filename}")
            file_result = test_single_file(str(file_path), strategy)
            results["results"][filename] = file_result

            # 等待一下避免API过载
            time.sleep(2)
        else:
            print(f"[WARN] 文件未找到: {filename}")

    # 保存结果
    results_dir = Path(__file__).parent.parent / "test_results"
    results_dir.mkdir(exist_ok=True)

    result_file = results_dir / f"test_results_llm_only_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*60}")
    print(f"测试完成！结果已保存到: {result_file}")
    print(f"{'='*60}")

    # 打印总结
    print("\n测试总结:")
    success_count = sum(1 for r in results["results"].values() if r.get("success", False))
    total_count = len(results["results"])
    print(f"  成功: {success_count}/{total_count}")
    print(f"  失败: {total_count - success_count}/{total_count}")

    total_dimensions = 0
    for filename, result in results["results"].items():
        if result.get("success"):
            summary = result.get("summary", {})
            dim_count = summary.get('dimension_count', 0)
            total_dimensions += dim_count
            elapsed = result.get('elapsed_time', 0)
            print(f"  [OK] {filename}: {dim_count}行尺寸数据, 耗时{elapsed:.1f}秒")
        else:
            print(f"  [ERROR] {filename}: {result.get('error', '未知错误')}")

    print(f"\n  总共提取到 {total_dimensions} 行尺寸数据")

if __name__ == "__main__":
    main()