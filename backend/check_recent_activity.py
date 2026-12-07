"""
检查最近的后台处理活动
"""
import os
import time
import json
from pathlib import Path

def check_recent_activity():
    """检查最近的处理活动"""
    print("=" * 60)
    print("检查后台处理活动")
    print("=" * 60)

    backend_dir = Path("d:/vue_project/DFM_TiQu/backend")

    # 1. 检查uploads目录
    print("\n1. 最近上传的文件:")
    upload_dir = backend_dir / "uploads"
    if upload_dir.exists():
        files = sorted(upload_dir.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
        for i, file in enumerate(files[:5], 1):
            mtime = time.strftime("%H:%M:%S", time.localtime(file.stat().st_mtime))
            size = file.stat().st_size / 1024
            print(f"   {i}. {file.name} - {mtime} - {size:.1f}KB")

    # 2. 检查临时文件
    print("\n2. 检查临时文件:")
    temp_files = list(Path("/tmp").glob("*upload*")) + list(backend_dir.glob("temp_*"))
    if temp_files:
        for temp_file in temp_files[:3]:
            print(f"   找到临时文件: {temp_file}")
    else:
        print("   没有临时文件")

    # 3. 检查可能的输出位置
    print("\n3. 检查可能的输出位置:")
    output_locations = [
        backend_dir / "test_results",
        backend_dir / "output",
        backend_dir / "results",
        Path("d:/vue_project/DFM_TiQu/test_results")
    ]

    for location in output_locations:
        if location.exists():
            latest_files = sorted(location.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
            if latest_files:
                latest = latest_files[0]
                mtime = time.strftime("%H:%M:%S", time.localtime(latest.stat().st_mtime))
                print(f"   {location.name}: 最新文件 {latest.name} ({mtime})")

    # 4. 检查最新上传的文件内容
    print("\n4. 检查最新上传文件:")
    if upload_dir.exists():
        latest_files = sorted(upload_dir.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
        if latest_files:
            latest_file = latest_files[0]
            print(f"   最新文件: {latest_file.name}")
            print(f"   大小: {latest_file.stat().st_size / 1024:.1f}KB")
            print(f"   类型: {latest_file.suffix}")

            # 如果是图片，说明可能是示例5的转换结果
            if latest_file.suffix.lower() in ['.png', '.jpg', '.jpeg']:
                print("   这是图片文件，可能是从PDF转换而来的")

    # 5. 模拟查看后台输出（检查进程）
    print("\n5. 后台进程状态:")
    import subprocess
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq python.exe"],
            capture_output=True,
            text=True,
            timeout=5
        )
        python_processes = [line for line in result.stdout.split('\n') if 'python.exe' in line.lower()]
        print(f"   找到 {len(python_processes)} 个Python进程")

        if python_processes:
            for proc in python_processes[:3]:
                print(f"   {proc.strip()}")
    except:
        print("   无法查看进程信息")

    print("\n" + "=" * 60)
    print("检查完成")
    print("=" * 60)

    print("\n建议查看大模型响应的方法:")
    print("1. 检查浏览器控制台的前端日志")
    print("2. 查看后台启动终端的输出")
    print("3. 在代码中添加详细的日志输出")
    print("4. 使用抓包工具查看API响应")

if __name__ == "__main__":
    check_recent_activity()
