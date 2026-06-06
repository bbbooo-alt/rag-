@echo off
chcp 65001 >nul
echo ========================================
echo      RAG 项目一键启动
echo ========================================
echo.

REM 检查 PowerShell 是否可用
where powershell >nul 2>nul
if %errorlevel% neq 0 (
    echo 错误: 未找到 PowerShell
    pause
    exit /b 1
)

REM 使用 PowerShell 执行启动脚本
powershell -ExecutionPolicy Bypass -File "%~dp0start-all.ps1"

pause
