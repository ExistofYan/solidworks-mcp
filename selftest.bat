@echo off
cd /d "%~dp0"
set "RUN=python sw_mcp_server.py"
if exist sw_mcp_server.exe set "RUN=sw_mcp_server.exe"
title SolidWorks MCP 自检
%RUN% --selftest
echo.
echo 显示"自测结束：全部通过"说明 exe 能在这台电脑上正常运行。
echo 若被杀毒软件拦截或报错，请截图发给我。
pause
