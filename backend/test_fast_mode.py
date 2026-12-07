"""
快速模式测试脚本 - 测试超时优化方案
"""
import requests
import json
import time
from pathlib import Path
from datetime import datetime

# API配置
API_URL = "http://localhost:8000"

# 测试配置
test_configs = [
    {"file": "示例4-图纸.pdf", "strategy": "llm_fast", "name": "快速LLM模式"},
    {"file": "示例5-图纸.pdf", "strategy": "llm_fast", "name": "快速LLM模式"},
]

# 结果存储
results = {
    "test_time": datetime.now().isoformat(),
    "test_mode": "fast_optimization",
    "results": {}
}

def test_with_timeout(file_path: str, strategy: str, timeout: int = 120):
    """带超时的测试"""
    print(f"\n{'='*60}")
    print(f"测试文件: {file_path}")
    print(f"策略: {strategy}")
    print(f"超时设置: {timeout}秒")
    print(f"{'='*60}")

    try:
        start_time = time.time()

        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}
            params = {'strategy': strategy}

            # 使用较短的超时时间测试
            response = requests.post(
                f"{API_URL}/api/extract",
                files=files,
                params=params,
                timeout=timeout
            )

        elapsed_time = time.time() - start_time

        if response.status_code == 200:
            result = response.json()

            # 提取关键数据
            extracted_data = result.get('extracted_data', result)
            dimensions = extracted_data.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))

            print(f"[OK] 提取成功，耗时: {elapsed_time:.1f}秒")
            print(f"  - 尺寸数据: {dimension_count}行")
            print(f"  - 技术要求: {len(extracted_data.get('technical_requirements', []))}条")
            print(f"  - 材料信息: {len(extracted_data.get('material_coating', {}).get('材料', {}))}项")

            # 显示前2行数据
            if dimension_count > 0:
                rows = dimensions.get('rows', [])
                print(f"  前2行数据:")
                for i, row in enumerate(rows[:2]):
                    dim = row.get('尺寸标准', {})
                    print(f"    {i+1}. {dim.get('value', 'N/A')}{dim.get('unit', 'N/A')}")

            return {
                "success": True,
                "elapsed_time": elapsed_time,
                "dimension_count": dimension_count,
                "data": extracted_data
            }
        else:
            error_msg = response.json().get('detail', '未知错误')
            print(f"[ERROR] 提取失败: {error_msg}")
            return {
                "success": False,
                "error": error_msg,
                "status_code": response.status_code
            }

    except requests.exceptions.Timeout:
        elapsed_time = time.time() - start_time
        print(f"[TIMEOUT] 超时（>{timeout}秒）")
        return {
            "success": False,
            "error": f"超时（>{timeout}秒）",
            "elapsed_time": elapsed_time
        }

    except Exception as e:
        print(f"[ERROR] 测试异常: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }

def main():
    """主测试函数"""
    print("="*70)
    print("超时优化方案测试")
    print("="*70)

    base_dir = Path(__file__).parent.parent

    for config in test_configs:
        file_path = base_dir / config["file"]

        if not file_path.exists():
            print(f"[WARN] 文件不存在: {file_path}")
            continue

        print(f"\n测试配置: {config['name']}")
        result = test_with_timeout(
            str(file_path),
            config["strategy"],
            timeout=120  # 2分钟超时
        )

        results["results"][config["file"]] = {
            "config": config,
            "result": result
        }

        # 等待一下避免API过载
        time.sleep(3)

    # 保存结果
    results_dir = Path(__file__).parent.parent / "test_results"
    results_dir.mkdir(exist_ok=True)

    result_file = results_dir / f"fast_optimization_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*70}")
    print(f"测试完成！结果已保存到: {result_file}")
    print(f"{'='*70}")

    # 性能对比分析
    print("\n性能对比分析:")
    print(f"{'文件':<20} {'状态':<10} {'耗时':<15} {'尺寸数据':<10}")
    print("-" * 60)

    for file_name, data in results["results"].items():
        result = data["result"]
        if result.get("success"):
            elapsed = result.get("elapsed_time", 0)
            dims = result.get("dimension_count", 0)
            print(f"{file_name:<20} {'成功':<10} {elapsed:>6.1f}秒{'':<8} {dims}行")
        else:
            error = result.get("error", "未知错误")
            print(f"{file_name:<20} {'失败':<10} {error:<15} {'N/A':<10}")

if __name__ == "__main__":
    main()