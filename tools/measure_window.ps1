# The measurement window. Open it once and leave it open:
#
#     tools\measure_window.bat
#
# It waits for .aurora\measure\request.txt. Each line of that file is the arguments of one
# aurora command, for example:
#
#     docs-eval --top 1 --out .aurora\olcum\docs-top1.md
#
# Only ask-eval, docs-eval, route-eval and brief are run, and only with plain arguments. Before a request it
# pulls main, so what runs is whatever is on main at that moment. Reports go where --out says,
# everything printed goes to .aurora\measure\measure.log, and result.txt says how it ended.
#
# Ctrl+C closes it.

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$box = Join-Path $root ".aurora\measure"
New-Item -ItemType Directory -Force -Path $box | Out-Null
$request = Join-Path $box "request.txt"
$result = Join-Path $box "result.txt"
$log = Join-Path $box "measure.log"
$alive = Join-Path $box "alive.txt"
$allowed = '^(ask-eval|docs-eval|route-eval|brief)( [A-Za-z0-9_.:\\/=-]+)*$'

& (Join-Path $root ".venv\Scripts\Activate.ps1")
# aurora prints UTF-8. Without this PowerShell reads it as the console's code page and the log
# turns "Toptancı" into "Toptanc-�".
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
Write-Host "Olcum penceresi acik. Istek bekliyor. Kapatmak icin Ctrl+C."

while ($true) {
    Set-Content -Path $alive -Value (Get-Date -Format o) -Encoding ascii
    if (Test-Path $request) {
        $lines = @(Get-Content $request | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" })
        Remove-Item $request
        Set-Content -Path $result -Value "RUNNING" -Encoding ascii

        $bad = @($lines | Where-Object { $_ -notmatch $allowed })
        if ($bad.Count -gt 0) {
            Set-Content -Path $result -Value ("STOP not allowed: " + $bad[0]) -Encoding ascii
            Write-Host ("Reddedildi: " + $bad[0])
            continue
        }

        Add-Content -Path $log -Value ("=== " + (Get-Date -Format o))
        git pull --ff-only 2>&1 | Out-String | Add-Content -Path $log -Encoding utf8
        if ($LASTEXITCODE -ne 0) {
            Set-Content -Path $result -Value "STOP git pull failed" -Encoding ascii
            Write-Host "git pull olmadi, ayrinti measure.log icinde."
            continue
        }
        python -m pip install -q --disable-pip-version-check -e ".[dev]" 2>&1 | Out-String | Add-Content -Path $log -Encoding utf8

        $failed = $null
        $done = 0
        foreach ($line in $lines) {
            $now = $done + 1
            Set-Content -Path $result -Value ("RUNNING " + $now + "/" + $lines.Count + ": " + $line) -Encoding ascii
            Write-Host ("[" + $now + "/" + $lines.Count + "] aurora " + $line)
            $parts = $line.Split(" ")
            & aurora @parts 2>&1 | Out-String | Add-Content -Path $log -Encoding utf8
            if ($LASTEXITCODE -ne 0) { $failed = $line; break }
            $done = $now
        }
        if ($failed) {
            Set-Content -Path $result -Value ("STOP failed: " + $failed) -Encoding ascii
            Write-Host ("Hata verdi: " + $failed)
        } else {
            Set-Content -Path $result -Value ("OK " + $done) -Encoding ascii
            Write-Host "Bitti. Yeni istek bekliyor."
        }
    }
    Start-Sleep -Seconds 5
}
