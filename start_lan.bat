@echo off
cd /d "%~dp0"
set "RUN=python sw_mcp_server.py"
if exist sw_mcp_server.exe set "RUN=sw_mcp_server.exe"
title SolidWorks MCP 服务（局域网）
rem 想加访问口令就在等号后面填，例如 set "TOKEN=abc123"；留空表示不需要口令
set "TOKEN="
echo 启动 SolidWorks MCP 服务（局域网内其他电脑可连接）
echo 本机 IP 地址：
ipconfig | findstr /c:"IPv4"
echo 其他电脑的连接地址：http://上面的IP:8000/mcp
echo 如果其他电脑连不上，先右键"以管理员身份运行" open_firewall.bat 放行端口。
echo 关闭本窗口即停止服务。
echo.
if "%TOKEN%"=="" (
  %RUN% --host 0.0.0.0 --port 8000
) else (
  %RUN% --host 0.0.0.0 --port 8000 --token %TOKEN%
)
echo.
echo 服务已退出。如果不是你手动关的，请把上面的报错发给我。
pause
