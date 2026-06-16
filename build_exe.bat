@echo off
chcp 65001 >nul
REM ============================================================
REM  在 Windows 上把采集脚本打包成 plc_collector.exe
REM  使用方法：在本目录双击运行此 build_exe.bat
REM  要求：Windows 已安装 Python 3.10+，且能联网下载依赖
REM ============================================================

echo [1/3] 安装依赖...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo 依赖安装失败，请检查网络或 Python 环境。
    pause
    exit /b 1
)

echo [2/3] 开始打包...
REM --collect-all snap7 用于把 snap7 的原生 DLL 一并打进 exe
pyinstaller --noconfirm --onefile --console ^
  --name plc_collector ^
  --collect-all snap7 ^
  plc_collector.py
if errorlevel 1 (
    echo 打包失败。
    pause
    exit /b 1
)

echo [3/3] 整理交付目录 dist\PLC采集工具 ...
set OUT=dist\PLC采集工具
if not exist "%OUT%" mkdir "%OUT%"
copy /Y dist\plc_collector.exe "%OUT%\" >nul
copy /Y config.yaml "%OUT%\" >nul
copy /Y points.csv "%OUT%\" >nul
copy /Y 使用说明.txt "%OUT%\" >nul

echo.
echo 打包完成！交付目录： %OUT%
echo   - plc_collector.exe   主程序
echo   - config.yaml         连接配置（可改）
echo   - points.csv          点位表（可改）
echo   - 使用说明.txt
echo.
pause
