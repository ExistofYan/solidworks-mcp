@echo off
cd /d "%~dp0"
set "RUN=python sw_mcp_server.py"
if exist sw_mcp_server.exe set "RUN=sw_mcp_server.exe"
title SolidWorks MCP 服务（本机）
echo 启动 SolidWorks MCP 服务（只允许本机连接）
echo 连接地址：http://127.0.0.1:8000/mcp
echo 关闭本窗口即停止服务。日志在：文档\SW_MCP_Output\logs
echo.
%RUN% --host 127.0.0.1 --port 8000
echo.
echo 服务已退出。如果不是你手动关的，请把上面的报错发给我。
pause
