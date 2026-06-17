<#  TEMPLATE — PowerShell watcher.  Adapt per ../BUILD_GUIDE.md §4d.  Keep this OR pi-watch.sh.
    Opens a window that live-follows a session transcript (the human view of the liveness signal).
#>
[CmdletBinding()]
param([string]$Session = "pi-session")   # accepts -Session <name> or a bare positional <name>; default pi-session
$ErrorActionPreference = "Stop"
$logPath = Join-Path "<<LOG_DIR>>" ("{0}.log" -f $Session)   # TODO: <<LOG_DIR>>
if (-not (Test-Path $logPath)) { New-Item -ItemType File -Path $logPath -Force | Out-Null }
$shell = if (Get-Command pwsh -ErrorAction SilentlyContinue) { "pwsh" } else { "powershell" }
$inner = "Write-Host 'Following $logPath (Ctrl+C to stop)'; Get-Content -LiteralPath '$logPath' -Wait"
Start-Process $shell -ArgumentList @("-NoExit", "-Command", $inner)
