@echo off
chcp 65001 >nul
setlocal
title DFM_TiQu 镜像构建与导出

REM ======================= 可修改配置 =======================
set "IMAGE_NAME=dfm-tiqu"
set "IMAGE_TAG=latest"
set "EXPORT_FILE=dfm-tiqu_latest.tar"
REM ==========================================================

REM 切换到脚本所在目录（路径含中文、空格均安全）
cd /d "%~dp0"

echo ==========================================
echo  工程图纸信息提取系统 - 构建并导出镜像
echo ==========================================
echo  构建目录 : %CD%
echo  镜像名称 : %IMAGE_NAME%:%IMAGE_TAG%
echo  导出文件 : %CD%\%EXPORT_FILE%
echo ==========================================
echo.

REM ---------- 环境检查 ----------
if not exist "Dockerfile" (
    echo [错误] 当前目录下没有 Dockerfile，请确认脚本放置位置。
    echo.
    pause
    exit /b 1
)
where docker >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 docker 命令，请先安装并启动 Docker Desktop。
    echo.
    pause
    exit /b 1
)

echo [1/2] 正在构建镜像（首次构建较慢，请耐心等待）...
docker build -t "%IMAGE_NAME%:%IMAGE_TAG%" .
if errorlevel 1 (
    echo.
    echo [错误] 镜像构建失败，请查看上方 docker 输出。
    echo.
    pause
    exit /b 1
)
echo [完成] 镜像构建成功：%IMAGE_NAME%:%IMAGE_TAG%
echo.

echo [2/2] 正在导出镜像到当前目录（文件较大，可能需要几分钟）...
if exist "%EXPORT_FILE%" del /f /q "%EXPORT_FILE%"
docker save -o "%EXPORT_FILE%" "%IMAGE_NAME%:%IMAGE_TAG%"
if errorlevel 1 (
    echo.
    echo [错误] 镜像导出失败，请查看上方 docker 输出。
    echo.
    pause
    exit /b 1
)

echo [完成] 镜像已导出：%CD%\%EXPORT_FILE%
echo.
echo ==========================================
echo  全部完成！
echo.
echo  在目标机器上导入镜像：
echo      docker load -i "%EXPORT_FILE%"
echo ==========================================
pause
