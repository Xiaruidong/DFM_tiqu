"""
直接测试LLM客户端的提取功能
"""
import sys
import os
import json
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from services.llm_client import DeepSeekClient
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

def test_llm_client_direct(file_path: str):
    """直接测试LLM客户端"""
    print(f"直接测试LLM客户端")
    print(f"文件: {file_path}")
    print("=" * 60)

    try:
        # 创建客户端
        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not api_key:
            print("ERROR: 未设置DEEPSEEK_API_KEY")
            return

        client = DeepSeekClient(
            api_key=api_key,
            base_url="https://api.deepseek.com"
        )

        # 加载schema
        schema_path = Path(__file__).parent.parent / "docs" / "image_extraction_schema.json"
        if schema_path.exists():
            with open(schema_path, 'r', encoding='utf-8') as f:
                schema = json.load(f)
        else:
            print("ERROR: Schema文件不存在")
            return

        print("开始调用extract_info...")
        import time
        start_time = time.time()

        # 调用extract_info方法
        result = client.extract_info(
            file_path=file_path,
            schema=schema
        )

        elapsed_time = time.time() - start_time
        print(f"调用完成，耗时: {elapsed_time:.1f}秒")

        # 分析结果
        print(f"\n结果类型: {type(result)}")
        print(f"结果键: {result.keys() if isinstance(result, dict) else 'N/A'}")

        # 检查extracted_data
        if "extracted_data" in result:
            extracted_data = result["extracted_data"]
            print(f"\nExtracted数据键: {extracted_data.keys()}")

            # 检查尺寸数据
            dimensions = extracted_data.get("dimensions", {})
            rows = dimensions.get("rows", [])
            print(f"尺寸数据行数: {len(rows)}")

            if rows:
                print(f"前3行尺寸数据:")
                for i, row in enumerate(rows[:3]):
                    print(f"  {i+1}. {row}")
            else:
                print("没有提取到尺寸数据！")
        else:
            print("结果中没有'extracted_data'键")
            print(f"结果内容: {json.dumps(result, indent=2, ensure_ascii=False)[:500]}")

    except Exception as e:
        print(f"测试异常: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python direct_test.py <文件路径>")
        sys.exit(1)

    test_llm_client_direct(sys.argv[1])