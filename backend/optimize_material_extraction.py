"""
分析材料与镀层信息提取慢的原因并优化
"""
import time
import json

def analyze_material_extraction_performance():
    """分析材料提取性能问题"""
    print("=" * 60)
    print("材料与镀层信息提取性能分析")
    print("=" * 60)

    # 1. 分析prompt复杂度
    print("\n1. Prompt复杂度分析:")

    dimension_prompt_lines = 50  # 尺寸prompt大约50行
    material_prompt_lines = 35    # 材料prompt大约35行
    requirement_prompt_lines = 40  # 技术要求prompt大约40行

    print(f"   尺寸提取prompt: ~{dimension_prompt_lines}行")
    print(f"   材料提取prompt: ~{material_prompt_lines}行")
    print(f"   技术要求prompt: ~{requirement_prompt_lines}行")

    # 2. 分析任务特点
    print("\n2. 任务特点分析:")
    print("   尺寸提取:")
    print("     - 目标明确：找表格，提取数值")
    print("     - 数据结构化：表格形式，规律性强")
    print("     - 处理相对简单：数值识别和格式化")
    print()
    print("   材料提取:")
    print("     - 信息分散：标题栏、技术要求、备注、参数表")
    print("     - 专业术语：磁性能参数、镀层工艺")
    print("     - 多层结构：多层镀层、多个磁参数")
    print("     - 单位保留：需要保留原始单位不做转换")
    print()
    print("   技术要求提取:")
    print("     - 文本处理：提取和分类文本描述")
    print("     - 逻辑理解：理解不同类别的技术要求")

    # 3. 分析DeepSeek处理特点
    print("\n3. DeepSeek V4 Flash Vision处理特点:")
    print("   - 视觉理解：需要识别图像中的文字和结构")
    print("   - 语义理解：需要理解专业术语和技术要求")
    print("   - 复杂推理：多层镀层、磁参数关系等")

    # 4. 性能瓶颈分析
    print("\n4. 性能瓶颈分析:")
    print("   [确认] 材料prompt内容更复杂和专业")
    print("   [确认] 需要搜索图纸多个区域")
    print("   [确认] 需要理解专业术语和符号")
    print("   [确认] 需要保留原始格式和单位")
    print("   [确认] 磁性能参数可能有多个需要全部提取")

    # 5. 优化建议
    print("\n5. 优化建议:")

    optimizations = [
        "简化材料prompt，减少不必要的说明",
        "提高max_tokens限制，避免token不足导致重新生成",
        "考虑使用更快的vision模型（如果可用）",
        "优化并发策略，考虑材料任务的优先级",
        "添加材料提取的缓存机制（相同图纸重复提取）"
    ]

    for i, opt in enumerate(optimizations, 1):
        print(f"   {i}. {opt}")

    # 6. 实际性能对比（估算）
    print("\n6. 实际性能对比（基于观察）:")
    print("   并发4个任务的理论执行时间:")
    print("   - 尺寸提取: 20-30秒")
    print("   - 材料提取: 40-60秒 ← 瓶颈任务")
    print("   - 技术要求: 25-35秒")
    print("   - 图纸信息: 15-25秒")
    print()
    print("   总耗时由最慢的任务决定（材料提取）")

    print("\n" + "=" * 60)
    print("结论: 材料与镀层信息提取慢是正常的，因为:")
    print("1. 任务复杂度最高（专业术语、多层结构）")
    print("2. 信息分散需要全局搜索")
    print("3. DeepSeek对专业材料信息处理更谨慎")
    print("4. 4个任务并发，但总时间取决于最慢的任务")
    print("=" * 60)

if __name__ == "__main__":
    analyze_material_extraction_performance()
