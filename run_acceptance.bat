@echo off
cd /d "%~dp0"
set "RUN=python sw_mcp_server.py"
if exist sw_mcp_server.exe set "RUN=sw_mcp_server.exe"
title SolidWorks MCP 现场一键验收
echo ============================================================
echo  基准样机现场验收（CSF-20-100-2UH 公开样本外形）
echo.
echo  请在装有 SolidWorks 的电脑上运行。运行前请确认：
echo   1. 已经关闭正在运行的 MCP 服务窗口，避免两个程序同时操作 SolidWorks
echo   2. SolidWorks 里自己的文件都已保存
echo   3. 运行期间不要操作 SolidWorks
echo.
echo  程序依次做：自检、两个短夹具、整机、重复生成、局部修改、
echo  中断恢复、DETAIL、反例。前面的步骤没过，后面的会跳过并写明原因。
echo  只写入 文档\SW_MCP_Output，不改你的其他文件。
echo ============================================================
pause
set "PARAMS="
if exist "%~dp0config\baseline_CSF-20-100-2UH.json" set PARAMS=--acceptance-params "%~dp0config\baseline_CSF-20-100-2UH.json"
%RUN% --acceptance %PARAMS% %*
echo.
echo 上面“打包”那一行就是结果压缩包，只含报告、日志和截图，不含模型文件。
echo 把它带回上网机，发到对话里就可以继续修正。
echo 想取三次中位数：run_acceptance.bat --acceptance-repeat 3
pause
