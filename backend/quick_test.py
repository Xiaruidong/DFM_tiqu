"""
快速测试脚本 - 只测试尺寸数据提取
"""
import requests
import json
import time

def test_dimensions_only(file_path: str):
    """只测试尺寸数据提取"""
    print(f"测试文件: {file_path}")
    print("=" * 60)

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (file_path.split('/')[-1], f, 'application/pdf')}
            params = {'strategy': 'llm_only'}  # 使用llm_only策略

            print("发送API请求（只关注尺寸数据）...")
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

                # 重点检查尺寸数据
                dimensions = result.get('dimensions', {})
                rows = dimensions.get('rows', [])

                print(f"\n=== 尺寸数据提取结果 ===")
                print(f"提取到 {len(rows)} 行尺寸数据：")

                for i, row in enumerate(rows):
                    seq_num = row.get('序号', i+1)
                    dimension = row.get('尺寸标准', {})
                    value = dimension.get('value', 'N/A')
                    unit = dimension.get('unit', 'N/A')
                    dim_type = dimension.get('type', 'N/A')
                    upper_tol = row.get('上公差', 'N/A')
                    lower_tol = row.get('下公差', 'N/A')
                    is_critical = row.get('is_critical', False)

                    print(f"{i+1}. 序号{seq_num}: {value}{unit} ({dim_type}) 公差[{upper_tol}, {lower_tol}] {'★关键' if is_critical else ''}")

                print(f"\n其他数据提取情况:")
                print(f"- 材料与镀层: {bool(result.get('material_coating', {}).get('材料') or result.get('material_coating', {}).get('镀层'))}")
                print(f"- 技术要求: {len(result.get('technical_requirements', []))} 条")
                print(f"- 图纸信息: {bool(result.get('drawing_info', {}).get('客户名称') or result.get('drawing_info', {}).get('零件编号'))}")

                # 保存结果到文件
                output_file = "test_results/dimensions_test_result.json"
                import os
                os.makedirs("test_results", exist_ok=True)

                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump({
                        "file": file_path,
                        "test_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "elapsed_time": elapsed_time,
                        "dimensions": {
                            "headers": dimensions.get("table_headers", []),
                            "rows": rows,
                            "count": len(rows)
                        },
                        "other_data": {
                            "material_coating": result.get('material_coating', {}),
                            "technical_requirements_count": len(result.get('technical_requirements', [])),
                            "drawing_info": result.get('drawing_info', {})
                        }
                    }, f, ensure_ascii=False, indent=2)

                print(f"\n结果已保存到: {output_file}")

            except json.JSONDecodeError as e:
                print(f"JSON解析错误: {e}")
                print(f"响应内容: {response.text[:500]}")
        else:
            print(f"API错误响应: {response.text[:500]}")

    except requests.exceptions.Timeout:
        print(f"[ERROR] 请求超时（>180秒）")
    except Exception as e:
        print(f"[ERROR] 测试异常: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python quick_test.py <文件路径>")
        print("示例: python quick_test.py ../../示例2-图纸.pdf")
        sys.exit(1)

    test_dimensions_only(sys.argv[1])