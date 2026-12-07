"""
超时问题应急解决方案 - 直接在当前后端实现
"""
import requests
import json
import time
from pathlib import Path

def solve_timeout_problem():
    """应急解决方案"""
    print("=== 超时问题应急解决方案 ===")

    # 方案1: 使用更短的超时时间和流式API
    print("\n方案1: 使用流式API + 60秒超时")
    print("URL: http://localhost:8000/api/extract-stream")
    print("策略: 可以实时看到进度，发现错误立即中断")

    # 方案2: 只测试示例2和3（简单图纸）
    print("\n方案2: 先处理简单图纸（示例2-3）")
    print("示例2-3已经验证可以在180秒内完成")

    # 方案3: 前端手动中断
    print("\n方案3: 前端实现智能中断")
    print("```typescript")
    print("// 设置60秒超时")
    print("const controller = new AbortController();")
    print("setTimeout(() => controller.abort(), 60000);")
    print("")
    print("fetch(url, { signal: controller.signal })")
    print("  .then(response => response.json())")
    print("  .catch(error => {")
    print("    if (error.name === 'AbortError') {")
    print("      alert('处理时间过长，已自动中断');")
    print("    }")
    print("  });")
    print("```")

    # 方案4: 检查文件大小限制
    print("\n方案4: 前端添加文件大小检查")
    print("```typescript")
    print("function checkFileForTimeout(file) {")
    print("  const sizeMB = file.size / (1024 * 1024);")
    print("  if (sizeMB > 0.8) {")
    print("    alert(`文件 ${sizeMB.toFixed(2)}MB 较大，` +")
    print("           '可能需要120-180秒处理时间。' +")
    print("           '建议使用更小的PDF文件。');")
    print("    return false;")
    print("  }")
    print("  return true;")
    print("}")
    print("```")

    # 实际演示：测试流式API（如果时间允许）
    file_path = "d:/vue_project/DFM_TiQu/示例4-图纸.pdf"
    if Path(file_path).exists():
        print(f"\n=== 实际测试示例4（流式API）===")
        print("正在测试流式API，60秒超时...")

        try:
            with open(file_path, 'rb') as f:
                files = {'file': (Path(file_path).name, f, 'application/pdf')}
                params = {'strategy': 'llm_fast'}

                response = requests.post(
                    "http://localhost:8000/api/extract-stream",
                    files=files,
                    params=params,
                    timeout=60,  # 60秒超时
                    stream=True  # 流式响应
                )

            print("连接成功，开始接收数据流...")

            # 读取前几个事件看看进度
            event_count = 0
            start_time = time.time()

            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    if line.startswith('data:'):
                        try:
                            data = json.loads(line[5:].strip())
                            event_count += 1
                            print(f"事件 {event_count}: {data.get('type', 'message')}")

                            # 如果前3个事件没有进度数据，可能有问题
                            if event_count >= 3 and 'step' not in str(data):
                                print("⚠️ 前3个事件没有进度数据，可能API有问题")
                                break

                            # 限制测试时间
                            if time.time() - start_time > 30:
                                print("30秒内没有收到有效数据，停止测试")
                                break

                        except json.JSONDecodeError:
                            pass

            elapsed_time = time.time() - start_time
            print(f"\n流式API测试完成，耗时: {elapsed_time:.1f}秒")
            print(f"收到 {event_count} 个事件")

        except requests.exceptions.Timeout:
            print("❌ 60秒超时")
        except Exception as e:
            print(f"❌ 测试失败: {str(e)}")

    print("\n=== 最终建议 ===")
    print("1. 短期：使用流式API + 60秒超时 + 中断功能")
    print("2. 中期：优化AI提示词，只提取关键数据")
    print("3. 长期：升级到更快的AI模型或增加超时时间")

if __name__ == "__main__":
    solve_timeout_problem()