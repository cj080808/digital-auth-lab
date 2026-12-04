# Inventory listeners before changing anything. Other applications may use these ports.
function Get-ServiceListeners {
    $vite = [regex]::Escape((Join-Path $uiDir 'node_modules\vite\bin\vite.js'))
    foreach ($line in (netstat.exe -ano -p TCP)) {
        if ($line -notmatch '^\s*TCP\s+(\S+):(8000|8443|8444)\s+\S+:0\s+\S+\s+(\d+)\s*$') { continue }
        $ip, $port, $ownerId = $Matches[1], [int]$Matches[2], [int]$Matches[3]
        $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$ownerId"
        if (!$owner) { continue }
        if ($port -eq 8000) {
            $ours = $owner.CommandLine -match ('^"?' + [regex]::Escape($python) + '"?\s+-m uvicorn app\.main:app\s+--host 127\.0\.0\.1\s+--port 8000(?:\s|$)')
        } else {
            $mode = if ($port -eq 8443) { 'mtls' } else { 'enroll' }
            $ours = $owner.Name -eq 'node.exe' -and $owner.CommandLine -match ($vite + '"?\s+preview\s+--mode\s+' + $mode + '\s+--host\s+')
        }
        [pscustomobject]@{ Port=$port; Address=$ip; ProcessId=$ownerId; Project=$ours; Created=$owner.CreationDate }
    }
}

function Show-Services($listeners) {
    foreach ($port in 8000,8444,8443) {
        $items = @($listeners | Where-Object Port -eq $port)
        if (!$items) { Write-Host "$port stopped"; continue }
        foreach ($item in $items) {
            $state = if ($item.Project) {'running'} else {'occupied by another process'}
            Write-Host "$port $state (PID $($item.ProcessId))"
            if ($item.Project -and $port -ne 8000) {
                $page = if ($port -eq 8443) {'chat'} else {'register'}
                Write-Host "  https://$($item.Address):$port/$page"
            }
        }
    }
}

if ($Action -in 'status','stop','start','restart') {
    $lock = [Threading.Mutex]::new($false, ('Local\SecureChat-'+($root -replace '[^a-zA-Z0-9]','_')))
    try {
        try { $locked = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
        if (!$locked) { throw 'Another service operation is in progress.' }
        $found = @(Get-ServiceListeners)
        if ($Action -eq 'status') { Show-Services $found; exit 0 }
        if ($found | Where-Object { !$_.Project }) { Show-Services $found; throw 'Port conflict; other processes were left running.' }
        if ($Action -in 'stop','restart') {
            foreach ($item in $found) {
                $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($item.ProcessId)"
                if ($proc -and $proc.CreationDate -eq $item.Created) {
                    Stop-Process -Id $item.ProcessId -ErrorAction SilentlyContinue
                }
            }
            $found = @(Get-ServiceListeners)
            if ($found.Count) { throw 'Port still in use; run project.cmd status.' }
        }
        if ($Action -eq 'stop') { Show-Services $found; exit 0 }
        if (!(Test-Path $python)) { throw 'Run project.cmd setup first.' }
        $logDir = Join-Path $toolsDir 'logs'
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
        foreach ($part in 'backend','frontend') {
            $ports = if ($part -eq 'backend') { @(8000) } else { @(8443,8444) }
            $existing = @($found | Where-Object { $_.Port -in $ports })
            if ($existing.Count -eq @($ports).Count) { continue }
            if ($existing.Count) { throw 'Incomplete frontend; run project.cmd restart.' }
            $params = @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + (Join-Path $PSScriptRoot 'project.ps1') + '"'),$part)
            if ($Address -and $part -eq 'frontend') { $params += ([ipaddress]::Parse($Address)).IPAddressToString }
            $errFile = Join-Path $logDir "$part.err.log"
            $child = Start-Process powershell.exe -ArgumentList $params -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir "$part.log") -RedirectStandardError $errFile
            $until = (Get-Date).AddSeconds(60)
            do {
                Start-Sleep -Milliseconds 350
                $found = @(Get-ServiceListeners)
                $ready = @($found | Where-Object { $_.Project -and $_.Port -in $ports }).Count -eq @($ports).Count
                if ($ready) { break }
                if ($child.HasExited) { break }
            } while ((Get-Date) -lt $until)
            if (!$ready) { Get-Content $errFile -Tail 6; throw "$part failed to start. See $logDir" }
        }
        Show-Services $found
    } finally {
        if ($locked) { $lock.ReleaseMutex() }
        $lock.Dispose()
    }
    exit 0
}
