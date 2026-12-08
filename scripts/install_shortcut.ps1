<#
.SYNOPSIS
    Collecting Papers を Windows スタートメニュー（検索一覧）に登録・解除します。

.EXAMPLE
    .\scripts\install_shortcut.ps1
    .\scripts\install_shortcut.ps1 -Desktop
    .\scripts\install_shortcut.ps1 -Uninstall
#>

param(
    [string]$AppName = "Collecting Papers",
    [switch]$Desktop,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$StartMenuLnk = Join-Path $StartMenuDir "$AppName.lnk"
$DesktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "$AppName.lnk"

if ($Uninstall) {
    Remove-Item -Path $StartMenuLnk -Force -ErrorAction SilentlyContinue
    Remove-Item -Path $DesktopLnk -Force -ErrorAction SilentlyContinue
    Write-Host "Removed shortcuts for '$AppName'." -ForegroundColor Yellow
    exit 0
}

$PythonwExe = Join-Path $RepoRoot ".venv\Scripts\pythonw.exe"
$LauncherPy = Join-Path $RepoRoot "launch_desktop.py"
$StartBat = Join-Path $RepoRoot "scripts\start_app.bat"
$IconPath = Join-Path $RepoRoot "assets\app_icon.ico"

$WshShell = New-Object -ComObject WScript.Shell

function New-AppShortcut([string]$ShortcutPath) {
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    if (Test-Path $PythonwExe) {
        $Shortcut.TargetPath = $PythonwExe
        $Shortcut.Arguments = "`"$LauncherPy`""
        $Shortcut.WindowStyle = 1
    } else {
        $Shortcut.TargetPath = $StartBat
        $Shortcut.WindowStyle = 7
    }
    $Shortcut.WorkingDirectory = $RepoRoot
    $Shortcut.Description = "Collecting Papers - New Paper Collector"
    if (Test-Path $IconPath) {
        $Shortcut.IconLocation = "$IconPath,0"
    }
    $Shortcut.Save()
}

New-AppShortcut -ShortcutPath $StartMenuLnk
Write-Host "Start Menu shortcut created: $StartMenuLnk" -ForegroundColor Green

if ($Desktop) {
    New-AppShortcut -ShortcutPath $DesktopLnk
    Write-Host "Desktop shortcut created: $DesktopLnk" -ForegroundColor Green
}
