@echo off
title 放行 SolidWorks MCP 端口 8000
net session >nul 2>&1
if errorlevel 1 (
  echo 需要管理员权限：请右键本文件，选择"以管理员身份运行"。
  pause
  exit /b 1
)
netsh advfirewall firewall delete rule name="SolidWorks MCP 8000" >nul 2>&1
netsh advfirewall firewall add rule name="SolidWorks MCP 8000" dir=in action=allow protocol=TCP localport=8000 profile=domain,private
if errorlevel 1 (
  echo 添加防火墙规则失败，可能被公司策略禁止，请联系 IT 放行 TCP 8000 端口。
) else (
  echo 已放行 TCP 8000 端口（域网络和专用网络）。
)
pause
