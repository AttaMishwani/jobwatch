# PC check: NADRA, NCCIA and Sindh Police block GitHub's servers, so this PC reads them.
# Started every 3 hours by the Windows task "Job Watch PC check".
$git = "C:\Program Files\Git\cmd\git.exe"
$py  = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
$log = "$PSScriptRoot\pc.log"
$env:GIT_TERMINAL_PROMPT = "0"; $env:GCM_INTERACTIVE = "never"; $env:PYTHONIOENCODING = "utf-8"
$env:LOCAL_ONLY = "1"
$env:NTFY_TOPIC = (Get-Content "$PSScriptRoot\topic.txt" -ErrorAction SilentlyContinue | Select-Object -First 1)
Set-Location $PSScriptRoot
"=== $(Get-Date -Format 'yyyy-MM-dd HH:mm')" | Out-File $log -Append -Encoding utf8
cmd /c "`"$git`" pull --rebase --autostash -q 2>&1" | Out-File $log -Append -Encoding utf8
cmd /c "`"$py`" watch.py 2>&1" | Out-File $log -Append -Encoding utf8
cmd /c "`"$git`" add docs/jobs_pc.json 2>&1" | Out-Null
cmd /c "`"$git`" diff --cached --quiet"
if ($LASTEXITCODE -ne 0) {
  cmd /c "`"$git`" commit -q -m `"update PC job list`" 2>&1" | Out-File $log -Append -Encoding utf8
  cmd /c "`"$git`" push -q 2>&1" | Out-File $log -Append -Encoding utf8
  "push exit $LASTEXITCODE" | Out-File $log -Append -Encoding utf8
}
