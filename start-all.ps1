# RAG 项目一键启动脚本
# 启动所有依赖服务和应用

param(
    [switch]$SkipDocker,
    [switch]$SkipBackend,
    [switch]$SkipFrontend,
    [switch]$SkipWorkers
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "     RAG 项目一键启动脚本" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 检查 Docker 状态
function Test-DockerRunning {
    try {
        $null = docker ps 2>&1
        return $true
    } catch {
        return $false
    }
}

# 启动 Docker 容器
function Start-DockerContainers {
    Write-Host "[1/4] 检查 Docker 容器..." -ForegroundColor Yellow
    
    if (-not (Test-DockerRunning)) {
        Write-Host "❌ Docker Desktop 未启动，请先启动 Docker Desktop" -ForegroundColor Red
        exit 1
    }
    
    Write-Host "✅ Docker 运行正常" -ForegroundColor Green
    
    # 定义需要启动的容器
    $containers = @(
        @{ Name = "file-manager-mysql"; Port = 3308 },
        @{ Name = "rag-redis"; Port = 6379 },
        @{ Name = "rag-elasticsearch"; Port = 9200 },
        @{ Name = "rag-milvus-standalone"; Port = 19530 },
        @{ Name = "rag-ollama"; Port = 11434 }
    )
    
    foreach ($container in $containers) {
        $name = $container.Name
        $port = $container.Port
        
        # 检查容器是否存在
        $exists = docker ps -a --format "{{.Names}}" | Select-String -Pattern "^$name$"
        
        if ($exists) {
            # 检查容器是否已运行
            $running = docker ps --format "{{.Names}}" | Select-String -Pattern "^$name$"
            
            if ($running) {
                Write-Host "  ✅ $name 已在运行" -ForegroundColor Green
            } else {
                Write-Host "  🚀 启动 $name..." -ForegroundColor Yellow -NoNewline
                docker start $name | Out-Null
                Write-Host " 完成" -ForegroundColor Green
            }
        } else {
            Write-Host "  ⚠️  $name 容器不存在，需要创建" -ForegroundColor Yellow
        }
    }
    
    # 等待服务就绪
    Write-Host "  ⏳ 等待服务就绪..." -ForegroundColor Yellow
    Start-Sleep -Seconds 3
    Write-Host ""
}

# 启动后端服务
function Start-Backend {
    Write-Host "[2/4] 启动后端服务..." -ForegroundColor Yellow
    
    $backendPath = Join-Path $PSScriptRoot "backend"
    
    if (-not (Test-Path $backendPath)) {
        Write-Host "❌ 后端目录不存在: $backendPath" -ForegroundColor Red
        return
    }
    
    # 检查虚拟环境
    $venvPath = Join-Path $backendPath "venv\Scripts\python.exe"
    if (-not (Test-Path $venvPath)) {
        Write-Host "❌ 虚拟环境不存在，请先创建: $venvPath" -ForegroundColor Red
        return
    }
    
    # 启动后端（后台运行）
    Write-Host "  🚀 启动 FastAPI 服务..." -ForegroundColor Yellow
    
    $backendJob = Start-Job -ScriptBlock {
        param($path, $venv)
        Set-Location $path
        & $venv main.py
    } -ArgumentList $backendPath, $venvPath
    
    # 等待后端启动
    Start-Sleep -Seconds 3
    
    # 检查后端是否启动成功
    try {
        $response = Invoke-RestMethod -Uri "http://localhost:8080/api/health" -Method GET -TimeoutSec 5 -ErrorAction SilentlyContinue
        Write-Host "  ✅ 后端服务已启动 (http://localhost:8080)" -ForegroundColor Green
    } catch {
        Write-Host "  ⚠️  后端服务可能正在启动中..." -ForegroundColor Yellow
    }
    
    Write-Host ""
    return $backendJob
}

# 启动 Worker
function Start-Workers {
    Write-Host "[3/4] 启动 Celery Workers..." -ForegroundColor Yellow
    
    $backendPath = Join-Path $PSScriptRoot "backend"
    $venvPath = Join-Path $backendPath "venv\Scripts\celery.exe"
    
    if (-not (Test-Path $venvPath)) {
        Write-Host "❌ Celery 不存在: $venvPath" -ForegroundColor Red
        return
    }
    
    # 启动 Embedding Worker (6个并发)
    Write-Host "  🚀 启动 Embedding Worker (6并发)..." -ForegroundColor Yellow
    $embeddingJob = Start-Job -ScriptBlock {
        param($path, $venv)
        Set-Location $path
        & $venv -A app.core.celery_config worker -Q embedding -n embedding_worker@%h -c 6 --loglevel=warning
    } -ArgumentList $backendPath, $venvPath
    
    Start-Sleep -Seconds 1
    
    # 启动 ES Index Worker (3个并发)
    Write-Host "  🚀 启动 ES Index Worker (3并发)..." -ForegroundColor Yellow
    $indexingJob = Start-Job -ScriptBlock {
        param($path, $venv)
        Set-Location $path
        & $venv -A app.core.celery_config worker -Q indexing -n indexing_worker@%h -c 3 --loglevel=warning
    } -ArgumentList $backendPath, $venvPath
    
    Start-Sleep -Seconds 2
    Write-Host "  ✅ Workers 已启动" -ForegroundColor Green
    Write-Host ""
    
    return @($embeddingJob, $indexingJob)
}

# 启动前端服务
function Start-Frontend {
    Write-Host "[4/4] 启动前端服务..." -ForegroundColor Yellow
    
    $frontendPath = Join-Path $PSScriptRoot "frontend"
    
    if (-not (Test-Path $frontendPath)) {
        Write-Host "❌ 前端目录不存在: $frontendPath" -ForegroundColor Red
        return
    }
    
    # 检查 node_modules
    $nodeModules = Join-Path $frontendPath "node_modules"
    if (-not (Test-Path $nodeModules)) {
        Write-Host "  📦 安装前端依赖..." -ForegroundColor Yellow
        Set-Location $frontendPath
        npm install
    }
    
    # 启动前端（后台运行）
    Write-Host "  🚀 启动 Vite 开发服务器..." -ForegroundColor Yellow
    
    $frontendJob = Start-Job -ScriptBlock {
        param($path)
        Set-Location $path
        npm run dev
    } -ArgumentList $frontendPath
    
    # 等待前端启动
    Start-Sleep -Seconds 5
    
    Write-Host "  ✅ 前端服务已启动 (http://localhost:5173)" -ForegroundColor Green
    Write-Host ""
    
    return $frontendJob
}

# 显示服务状态
function Show-ServiceStatus {
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "         服务状态概览" -ForegroundColor Cyan
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ""
    
    # Docker 容器状态
    Write-Host "Docker 容器:" -ForegroundColor Yellow
    $containers = @("file-manager-mysql", "rag-redis", "rag-elasticsearch", "rag-milvus-standalone", "rag-ollama")
    foreach ($name in $containers) {
        $status = docker ps --format "{{.Status}}" --filter "name=$name" 2>$null
        if ($status) {
            Write-Host "  ✅ $name`: $status" -ForegroundColor Green
        } else {
            Write-Host "  ❌ $name`: 未运行" -ForegroundColor Red
        }
    }
    Write-Host ""
    
    # 应用服务
    Write-Host "应用服务:" -ForegroundColor Yellow
    Write-Host "  🌐 前端: http://localhost:5173" -ForegroundColor Cyan
    Write-Host "  🔧 后端: http://localhost:8080" -ForegroundColor Cyan
    Write-Host "  📚 API文档: http://localhost:8080/docs" -ForegroundColor Cyan
    Write-Host ""
    
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "  所有服务已启动！按 Ctrl+C 停止" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Cyan
}

# 主函数
function Main {
    $jobs = @()
    
    try {
        # 启动 Docker 容器
        if (-not $SkipDocker) {
            Start-DockerContainers
        }
        
        # 启动后端
        if (-not $SkipBackend) {
            $backendJob = Start-Backend
            if ($backendJob) { $jobs += $backendJob }
        }
        
        # 启动 Workers
        if (-not $SkipWorkers) {
            $workerJobs = Start-Workers
            if ($workerJobs) { $jobs += $workerJobs }
        }
        
        # 启动前端
        if (-not $SkipFrontend) {
            $frontendJob = Start-Frontend
            if ($frontendJob) { $jobs += $frontendJob }
        }
        
        # 显示状态
        Show-ServiceStatus
        
        # 保持运行
        Write-Host ""
        Write-Host "按任意键停止所有服务..." -ForegroundColor Yellow
        $null = [Console]::ReadKey($true)
        
    } finally {
        # 清理
        Write-Host ""
        Write-Host "🛑 停止所有服务..." -ForegroundColor Yellow
        
        foreach ($job in $jobs) {
            Stop-Job -Job $job -ErrorAction SilentlyContinue
            Remove-Job -Job $job -ErrorAction SilentlyContinue
        }
        
        Write-Host "✅ 所有服务已停止" -ForegroundColor Green
    }
}

# 执行主函数
Main
