@echo off
cd /d "%~dp0"
set "RUN=python sw_mcp_server.py"
if exist sw_mcp_server.exe set "RUN=sw_mcp_server.exe"
title SolidWorks MCP V3.16 现场验证
echo ============================================================
echo  V3.16 功能现场验证（共 51 项）
echo.
echo  请在装有 SolidWorks 的电脑上运行。运行前请确认：
echo   1. 已经关闭正在运行的 MCP 服务窗口，避免两个程序同时操作 SolidWorks
echo   2. SolidWorks 里自己的文件都已保存
echo   3. 运行期间不要操作 SolidWorks
echo.
echo  程序自己建几个小零件，逐项调用工具，再和事先算好的答案比较。
echo  只写入 文档\SW_MCP_Output\verify，只关闭自己建的文件。
echo ============================================================
pause
%RUN% --verify %*
echo.
echo 把上面写出的 verify_report.json 带回上网机，发到对话里。
echo 只重跑某几项：run_verify.bat --verify-only dimension,assembly
pause
