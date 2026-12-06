$ErrorActionPreference = "Stop"

$LogDir = "S:\Video_Studio\state\daily_logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$WrapperLog = Join-Path $LogDir "win_task_$Stamp.log"

$PreviousErrorPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$Output = & wsl.exe -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_daily_all.sh 2>&1
$ExitCode = $LASTEXITCODE
$ErrorActionPreference = $PreviousErrorPreference

$Output | Out-File -FilePath $WrapperLog -Encoding utf8

# Keep only the 14 newest Windows wrapper logs
Get-ChildItem -Path $LogDir -Filter "win_task_*.log" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 14 |
    Remove-Item -Force -ErrorAction SilentlyContinue

if ($ExitCode -ne 0) {
    throw "Universal Video Studio daily run failed (exit $ExitCode). See $WrapperLog"
}

exit 0
