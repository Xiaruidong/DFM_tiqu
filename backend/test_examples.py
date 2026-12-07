"""
批量测试示例图纸文件并保存结果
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
    "示例2-图纸.pdf",
    "示例3-图纸.pdf",
    "示例4-图纸.pdf",
    "示例5-图纸.pdf"
]

# 结果存储
results = {
    "test_time": datetime.now().isoformat(),
    "test_strategy": "llm_priority",
    "results": {}
}

def test_single_file(file_path: str, strategy: str = "llm_priority"):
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

            # 调用API
            response = requests.post(
                f"{API_URL}/api/extract",
                files=files,
                params=params,
                timeout=120  # 2分钟超时
            )

        if response.status_code == 200:
            result = response.json()
            print(f"[OK] 提取成功")

            # 打印关键结果
            dimensions = result.get('dimensions', {})
            dimension_count = len(dimensions.get('rows', []))
            material_count = len(result.get('material_coating', {}).get('材料', {}))
            coating_count = len(result.get('material_coating', {}).get('镀层', {}))
            tech_req_count = len(result.get('technical_requirements', []))

            print(f"  - 尺寸数据: {dimension_count} 行")
            print(f"  - 技术要求: {tech_req_count} 条")
            print(f"  - 材料信息: {material_count} 项")
            print(f"  - 镀层信息: {coating_count} 项")

            return {
                "success": True,
                "status_code": response.status_code,
                "data": result,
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
    print("工程图纸信息提取 - 批量测试")
    print("="*60)

    # 查找测试文件
    base_dir = Path(__file__).parent.parent  # 项目根目录
    found_files = []

    for filename in test_files:
        file_path = base_dir / filename
        print(f"检查文件: {file_path}")  # 调试信息
        if file_path.exists():
            found_files.append(file_path)
            print(f"  [OK] 找到文件")
        else:
            print(f"  [WARN] 文件未找到: {filename}")

    print(f"\n找到 {len(found_files)} 个测试文件")

    # 依次测试每个文件
    for file_path in found_files:
        filename = file_path.name
        print(f"\n处理文件: {filename}")

        # 使用LLM优先策略测试
        file_result = test_single_file(str(file_path), "llm_priority")
        results["results"][filename] = file_result

        # 等待一下避免API过载
        time.sleep(2)

    # 保存结果
    results_dir = Path(__file__).parent.parent / "test_results"
    results_dir.mkdir(exist_ok=True)

    result_file = results_dir / f"test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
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

    for filename, result in results["results"].items():
        if result.get("success"):
            summary = result.get("summary", {})
            print(f"  [OK] {filename}: {summary.get('dimension_count', 0)}行尺寸数据")
        else:
            print(f"  [ERROR] {filename}: {result.get('error', '未知错误')}")

if __name__ == "__main__":
    main()