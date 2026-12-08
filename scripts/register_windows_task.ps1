<#
.SYNOPSIS
    Collecting Papers の定期自動収集タスクを Windows タスクスケジューラに登録・解除します。

.EXAMPLE
    # 毎日 08:00 に自動収集を実行するよう登録
    .\scripts\register_windows_task.ps1 -Time "08:00"

.EXAMPLE
    # 登録済みタスクを削除
    .\scripts\register_windows_task.ps1 -Unregister
#>

param(
    [string]$TaskName = "CollectingPapers_AutoCollect",
    [string]$Time = "08:00",
    [switch]$Unregister
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonwExe = Join-Path $RepoRoot ".venv\Scripts\pythonw.exe"
$PythonExe = if (Test-Path $PythonwExe) { $PythonwExe } else { Join-Path $RepoRoot ".venv\Scripts\python.exe" }
$ScriptPath = Join-Path $RepoRoot "auto_collect.py"

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "タスク '$TaskName' を解除しました。" -ForegroundColor Yellow
    exit 0
}

if (-not (Test-Path $PythonExe)) {
    Write-Error "仮想環境が見つかりません: $PythonExe`n先に scripts\start_app.bat を実行するか、pip install -r requirements.txt で環境を構築してください。"
    exit 1
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "`"$ScriptPath`"" `
    -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Collecting Papers: OpenAlex から新着論文を自動収集して papers/ に保存します。" `
    -Force | Out-Null

Write-Host "登録完了: 毎日 $Time に自動収集を実行します（タスク名: $TaskName）。" -ForegroundColor Green
Write-Host "手動テスト実行: Start-ScheduledTask -TaskName $TaskName"
