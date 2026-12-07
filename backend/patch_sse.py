# 修复 /api/extract-stream 的阻塞式SSE生成器（写成文件避免shell转义问题）
NL = chr(10)
lines = open('main.py', encoding='utf-8').readlines()
# 损坏段：从"# 发送开始事件"行 到 "                        continue"（queue.Empty分支）
start = next(i for i, l in enumerate(lines) if '发送开始事件' in l)
end = next(i for i, l in enumerate(lines) if i > start and l.strip() == 'continue' and 'queue.Empty' in lines[i-1])

new_block = [
    '                # 发送开始事件\n',
    '                yield f"event: start' + NL + 'data: {json.dumps({\'filename\': file.filename, \'size\': file_size})}' + NL + NL + '"\n',
    '\n',
    '                # 异步队列桥接：提取线程 -> 事件循环。\n',
    '                # 不能用阻塞queue.get轮询，否则提取期间事件循环被占死，健康检查等请求全部超时。\n',
    '                import asyncio\n',
    '                loop = asyncio.get_event_loop()\n',
    '                aq: asyncio.Queue = asyncio.Queue()\n',
    '\n',
    '                def emit_loop(event_type, event_data):\n',
    '                    loop.call_soon_threadsafe(aq.put_nowait, (event_type, event_data))\n',
    '\n',
    '                def progress_callback(step, status, data):\n',
    '                    emit_loop("progress", {\n',
    "                        'step': step, 'status': status, 'data': data, 'timestamp': time.time()\n",
    '                    })\n',
    '\n',
    '                def run_extraction():\n',
    '                    try:\n',
    '                        result = extraction_service.extract_stream(str(temp_path), progress_callback, strategy)\n',
    '                        emit_loop("complete", result)\n',
    '                    except Exception as e:\n',
    '                        emit_loop("error", str(e))\n',
    '                    finally:\n',
    '                        if temp_path.exists():\n',
    '                            temp_path.unlink()\n',
    '                            print(f"清理临时文件: {temp_path}")\n',
    '                        emit_loop("done", None)\n',
    '\n',
    '                import threading\n',
    '                threading.Thread(target=run_extraction, daemon=True).start()\n',
    '\n',
    '                # 真异步等待，不阻塞事件循环\n',
    '                while True:\n',
    '                    event_type, event_data = await aq.get()\n',
    '                    if event_type == "progress":\n',
    '                        yield f"event: progress' + NL + 'data: {json.dumps(event_data, ensure_ascii=False)}' + NL + NL + '"\n',
    '                    elif event_type == "complete":\n',
    '                        try:\n',
    '                            save_history(file.filename or "未知文件", event_data, strategy)\n',
    '                        except Exception as save_error:\n',
    '                            print(f"保存历史记录失败: {save_error}")\n',
    '                        yield f"event: complete' + NL + 'data: {json.dumps(event_data, ensure_ascii=False)}' + NL + NL + '"\n',
    '                    elif event_type == "error":\n',
    '                        yield f"event: error' + NL + 'data: {json.dumps({\'error\': event_data}, ensure_ascii=False)}' + NL + NL + '"\n',
    '                    elif event_type == "done":\n',
    '                        break\n',
]
lines[start:end+1] = new_block
open('main.py', 'w', encoding='utf-8').write(''.join(lines))
import ast
ast.parse(open('main.py', encoding='utf-8').read())
print('patched & syntax ok')
