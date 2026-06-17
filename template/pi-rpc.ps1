<#  TEMPLATE — PowerShell launcher.  Adapt per ../BUILD_GUIDE.md §4d.  Keep this OR pi-rpc.sh, not both.
    Replace <<PLACEHOLDER>>. Thin wrapper over the driver; -Tail just follows the live log.
#>
[CmdletBinding()]
param(
  [string]$Prompt,
  [string]$PromptFile,
  [string]$Model   = "<<DEFAULT_MODEL>>",      # TODO(Phase 2)
  [Parameter(Mandatory=$true)][string]$Cwd,    # required — no personal default (WHY: portability)
  [string]$Session = "pi-session",
  [int]$Timeout    = 300,
  [string]$ToolPolicy = "--no-tools",   # verbatim pi tool flags forwarded to the driver (§4b); "" => pi default
  [switch]$Tail
)
$ErrorActionPreference = "Stop"
$driver  = Join-Path $PSScriptRoot "pi_rpc.py"           # TODO: real driver path/name
$runtime = "<<RUNTIME>>"                                 # TODO(Phase 1): interpreter, or a project venv
$logPath = Join-Path "<<LOG_DIR>>" ("{0}.log" -f $Session)

if ($Tail) {
  if (-not (Test-Path $logPath)) { New-Item -ItemType File -Path $logPath -Force | Out-Null }
  Get-Content $logPath -Wait; return
}
if (-not $Prompt -and -not $PromptFile) { Write-Error "Provide -Prompt or -PromptFile (or -Tail)." }

# WHY: every single-value arg to the (Python) driver uses the `--opt=value` form for uniformity — and
# it's REQUIRED for --tool-policy, whose value starts with `-` (the space form makes argparse error).
# Verified safe on BOTH Windows PowerShell 5.1 (the in-box default) and pwsh 7: a spaced value like
# --cwd=C:\My Repo\proj is splatted to the runtime as one intact argv element on each.
$piArgs = @($driver, "--model=$Model", "--cwd=$Cwd", "--session=$Session", "--timeout=$Timeout")
if ($ToolPolicy) { $piArgs += "--tool-policy=$ToolPolicy" }
if ($PromptFile)   { $piArgs += "--prompt-file=$PromptFile" } else { $piArgs += "--prompt=$Prompt" }
& $runtime @piArgs
