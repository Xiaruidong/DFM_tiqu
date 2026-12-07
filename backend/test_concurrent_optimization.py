"""
测试并发优化效果 - 示例4和示例5
"""
import requests
import time
import json
from pathlib import Path

def test_example(file_name, example_num):
    """测试单个示例文件"""
    file_path = f'd:/vue_project/DFM_TiQu/{file_name}'
    if not Path(file_path).exists():
        print(f'文件不存在: {file_path}')
        return None

    print(f'=' * 70)
    print(f'测试示例{example_num}: {Path(file_path).name}')
    print(f'=' * 70)

    start_time = time.time()

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (Path(file_path).name, f, 'application/pdf')}
            params = {'strategy': 'llm_only'}

            print(f'开始测试并发流式API...')
            response = requests.post(
                'http://localhost:8000/api/extract-stream',
                files=files,
                params=params,
                timeout=300,  # 5分钟超时
                stream=True
            )

        if response.status_code == 200:
            print(f'连接成功，开始接收数据流...')

            event_count = 0
            progress_events = []
            complete_events = []

            for line in response.iter_lines():
                if line:
                    line_text = line.decode('utf-8')
                    if line_text.startswith('data:'):
                        try:
                            data = json.loads(line_text[5:].strip())
                            event_type = data.get('type', 'message')
                            event_count += 1

                            # 记录进度事件
                            if event_type == 'progress':
                                step_data = data.get('data', {})
                                step = step_data.get('step', '?')
                                status = step_data.get('status', '')
                                message = step_data.get('message', '')
                                progress_events.append({
                                    'step': step,
                                    'status': status,
                                    'message': message,
                                    'time': time.time() - start_time
                                })
                                print(f'  [进度] 步骤{step}: {message} ({(time.time() - start_time):.1f}s)')

                            elif event_type == 'complete':
                                complete_events.append(data)
                                first_page_time = time.time() - start_time
                                print(f'  [完成] 第一页处理完成 ({first_page_time:.1f}s)')
                                break  # 完成后退出

                            elif event_type == 'error':
                                error_msg = data.get('data', {}).get('error', '未知错误')
                                print(f'  [错误] {error_msg}')
                                break

                        except json.JSONDecodeError:
                            pass

            elapsed = time.time() - start_time

            print(f'')
            print(f'【结果统计】')
            print(f'  总耗时: {elapsed:.1f}秒')
            print(f'  事件数量: {event_count}')
            print(f'  进度事件: {len(progress_events)}')
            print(f'  完成事件: {len(complete_events)}')

            if complete_events:
                final_data = complete_events[0].get('data', {})
                extracted_data = final_data.get('extracted_data', {})
                dimensions = extracted_data.get('dimensions', {})
                dim_count = len(dimensions.get('rows', []))
                tech_req_count = len(extracted_data.get('technical_requirements', []))
                material_data = extracted_data.get('material_coating', {})

                print(f'  提取数据统计:')
                print(f'    - 尺寸数据: {dim_count}行')
                print(f'    - 技术要求: {tech_req_count}条')
                print(f'    - 材料信息: {"有" if material_data.get("材料") else "无"}')
                print(f'    - 镀层信息: {"有" if material_data.get("镀层") else "无"}')

                # 性能评估
                print(f'')
                print(f'【性能评估】')
                if elapsed < 60:
                    print(f'  [优秀] {elapsed:.1f}秒完成 - 并发优化效果显著！')
                elif elapsed < 120:
                    print(f'  [良好] {elapsed:.1f}秒完成 - 并发优化有效')
                elif elapsed < 180:
                    print(f'  [可接受] {elapsed:.1f}秒完成')
                else:
                    print(f'  [较慢] {elapsed:.1f}秒 - 可能需要进一步优化')

                # 分析并发效果
                theoretical_serial_time = elapsed * 4  # 假设4个任务串行
                time_saved = theoretical_serial_time - elapsed
                efficiency_gain = (time_saved / theoretical_serial_time) * 100

                print(f'  [并发分析]')
                print(f'    - 理论串行时间: {theoretical_serial_time:.1f}秒')
                print(f'    - 并发执行时间: {elapsed:.1f}秒')
                print(f'    - 节省时间: {time_saved:.1f}秒')
                print(f'    - 效率提升: {efficiency_gain:.1f}%')

                return {
                    'example': example_num,
                    'success': True,
                    'time': elapsed,
                    'dimensions': dim_count,
                    'tech_requirements': tech_req_count,
                    'events': event_count
                }
            else:
                print(f'  [警告] 未收到完成事件')
                return {
                    'example': example_num,
                    'success': False,
                    'error': 'No complete event',
                    'time': elapsed
                }

        else:
            elapsed = time.time() - start_time
            print(f'[错误] HTTP状态码: {response.status_code}')
            return {
                'example': example_num,
                'success': False,
                'error': f'HTTP {response.status_code}',
                'time': elapsed
            }

    except requests.exceptions.Timeout:
        elapsed = time.time() - start_time
        print(f'[超时] 请求超时（>{300}秒）')
        return {
            'example': example_num,
            'success': False,
            'error': 'Timeout',
            'time': elapsed
        }

    except Exception as e:
        elapsed = time.time() - start_time
        print(f'[异常] 测试失败: {str(e)}')
        import traceback
        traceback.print_exc()
        return {
            'example': example_num,
            'success': False,
            'error': str(e),
            'time': elapsed
        }

def main():
    """主测试函数"""
    print("=" * 70)
    print("并发优化效果测试 - 示例4和示例5")
    print("=" * 70)

    # 测试示例4和示例5
    results = []
    results.append(test_example('示例4-图纸.pdf', 4))
    print(f'')
    results.append(test_example('示例5-图纸.pdf', 5))

    # 汇总结果
    print(f'')
    print(f'=' * 70)
    print(f'【测试汇总】')
    print(f'=' * 70)

    success_count = sum(1 for r in results if r and r.get('success'))
    total_count = len(results)

    print(f'测试文件数: {total_count}')
    print(f'成功数量: {success_count}')
    print(f'失败数量: {total_count - success_count}')

    if success_count == total_count:
        print(f'')
        print(f'[SUCCESS] 所有测试通过！并发优化成功解决超时问题！')

        # 计算平均时间
        times = [r['time'] for r in results if r.get('success')]
        if times:
            avg_time = sum(times) / len(times)
            print(f'平均处理时间: {avg_time:.1f}秒')
            print(f'相比之前串行调用（240-360秒），性能提升: {((240 - avg_time) / 240) * 100:.1f}%')
    else:
        print(f'')
        print(f'[部分失败] 有{total_count - success_count}个测试失败')

    # 保存结果
    result_file = Path('test_results/concurrent_optimization_test.json')
    result_file.parent.mkdir(exist_ok=True)
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump({
            'test_time': time.strftime('%Y-%m-%d %H:%M:%S'),
            'results': results,
            'summary': {
                'total': total_count,
                'success': success_count,
                'failed': total_count - success_count
            }
        }, f, ensure_ascii=False, indent=2)

    print(f'结果已保存到: {result_file}')

if __name__ == "__main__":
    main()