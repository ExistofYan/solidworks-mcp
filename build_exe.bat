@echo off
setlocal
cd /d "%~dp0"
title 打包 SolidWorks MCP 服务为 exe
echo ============================================================
echo  SolidWorks MCP 服务 一键打包
echo  需要：Windows + Python 3.10 以上 + 能上网（下载依赖）
echo  只需在一台电脑上运行一次，生成的 release 文件夹可拷到任何电脑
echo ============================================================
echo.

echo [1/6] 检查 Python ...
set "PY="
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo 没有找到 Python 3.10 以上版本。
  echo 请到 https://www.python.org/downloads/ 安装，安装时勾选 "Add python.exe to PATH"，然后重新运行本脚本。
  pause
  exit /b 1
)
%PY% --version

echo.
echo [2/6] 创建独立的打包环境 .build_venv（不影响电脑上原有的 Python） ...
if not exist ".build_venv\Scripts\python.exe" (
  %PY% -m venv .build_venv
  if errorlevel 1 (echo 创建虚拟环境失败 & pause & exit /b 1)
)
set "VPY=%~dp0.build_venv\Scripts\python.exe"

echo.
echo [3/6] 安装依赖（先用官方源，失败自动换清华镜像） ...
"%VPY%" -m pip install --upgrade pip >nul 2>nul
"%VPY%" -m pip install "mcp[cli]" uvicorn pywin32 pyinstaller
if errorlevel 1 (
  echo 官方源失败，改用清华镜像重试 ...
  "%VPY%" -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple "mcp[cli]" uvicorn pywin32 pyinstaller
  if errorlevel 1 (echo 依赖安装失败，请检查网络或代理 & pause & exit /b 1)
)

echo.
echo [4/6] 运行源码自测 ...
"%VPY%" sw_mcp_server.py --selftest
if errorlevel 1 (echo 源码自测未通过，请把上面的输出发给我 & pause & exit /b 1)

echo.
echo [5/6] 打包 exe（大约 1~3 分钟） ...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --name sw_mcp_server ^
  --collect-all mcp ^
  --collect-submodules uvicorn --collect-submodules starlette --collect-submodules anyio ^
  --collect-submodules sse_starlette --collect-submodules pydantic --collect-submodules pydantic_settings ^
  --hidden-import win32timezone --hidden-import pythoncom --hidden-import pywintypes ^
  --hidden-import win32gui --hidden-import win32con --hidden-import win32api --hidden-import win32com.client ^
  --hidden-import winreg --hidden-import sqlite3 --add-data "swmcp;swmcp" ^
  sw_mcp_server.py
if errorlevel 1 (echo 打包失败，请把上面的输出发给我 & pause & exit /b 1)

echo.
echo [6/6] 检查 exe 并整理发布文件夹 ...
"dist\sw_mcp_server.exe" --selftest
if errorlevel 1 (echo exe 自测未通过，请把上面的输出发给我 & pause & exit /b 1)
set "OUT=%~dp0release"
set "PREV=%~dp0release_old"
if exist "%OUT%" (
  if exist "%PREV%" rmdir /s /q "%PREV%"
  move "%OUT%" "%PREV%" >nul
)
if exist "%OUT%" (echo release 文件夹正在使用，请先关掉 MCP 服务窗口再重新运行 & pause & exit /b 1)
mkdir "%OUT%"
copy /y "dist\sw_mcp_server.exe" "%OUT%\" >nul
rem 模块文件夹也放到 exe 旁边：以后加插件直接放进 release\swmcp\90_plugins，不用重新打包
xcopy /e /i /y /q swmcp "%OUT%\swmcp" >nul
rem 启动脚本、样机参数和说明
for %%F in (start_local.bat start_lan.bat open_firewall.bat selftest.bat run_verify.bat run_acceptance.bat LICENSE THIRD_PARTY_NOTICES.txt README.md) do copy /y "%%F" "%OUT%\" >nul
xcopy /e /i /y /q config "%OUT%\config" >nul
xcopy /e /i /y /q docs "%OUT%\docs" >nul
rem 新的 release 已经放好，删掉打包前的那一份
if exist "%OUT%\sw_mcp_server.exe" if exist "%OUT%\swmcp" if exist "%PREV%" rmdir /s /q "%PREV%"
powershell -NoProfile -Command "Compress-Archive -Path 'release\*' -DestinationPath 'SW_MCP_release.zip' -Force" >nul 2>nul

echo.
echo ============================================================
echo  完成！
echo  release 文件夹（以及压缩包 SW_MCP_release.zip）就是要拷到其他电脑的全部文件。
echo  目标电脑不需要安装 Python，只需要装有 SolidWorks。
echo ============================================================
explorer "%OUT%"
pause
