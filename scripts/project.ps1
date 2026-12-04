param(
    [Parameter(Mandatory=$true)][ValidateSet('setup','backend','frontend','users','start','stop','restart','status')][string]$Action,
    [string]$Address
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path $PSScriptRoot -Parent
$apiDir = Join-Path $root 'backend'
$uiDir = Join-Path $root 'frontend'
$python = Join-Path $apiDir '.venv-run\Scripts\python.exe'
$toolsDir = Join-Path $root '.runtime'
$version = '24.22.3'
$arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
$nodePackage = "node-v$version-win-$arch"
$localNode = Join-Path $toolsDir "$nodePackage\node.exe"

function Run([string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "$exe failed (exit $LASTEXITCODE)" }
}

function Find-Node {
    $installed = Get-Command node.exe -ErrorAction SilentlyContinue
    foreach ($exe in @($localNode, $installed.Source)) {
        if ($exe -and (Test-Path $exe)) {
            $v = [version]((& $exe --version).TrimStart('v'))
            if (($v.Major -eq 22 -and $v.Minor -ge 22) -or $v -ge [version]'24.11.0') {
                return $exe
            }
        }
    }
}

function Install-LocalNode {
    New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
    $archive = "$nodePackage.zip"
    $base = "https://nodejs.org/dist/v$version"
    $zip = Join-Path $toolsDir $archive
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $checksums = (Invoke-WebRequest -UseBasicParsing "$base/SHASUMS256.txt").Content
    if ($checksums -is [byte[]]) { $checksums = [Text.Encoding]::UTF8.GetString($checksums) }
    $match = [regex]::Match($checksums, "(?m)^([a-fA-F0-9]{64})\s+$([regex]::Escape($archive))\s*$")
    if (!$match.Success) { throw "Missing checksum for $archive" }
    if (!(Test-Path $zip)) { Invoke-WebRequest -UseBasicParsing "$base/$archive" -OutFile $zip }
    $actualHash = & $python -c "import hashlib, sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" $zip
    if ($actualHash -ne $match.Groups[1].Value) {
        Remove-Item -LiteralPath $zip
        throw 'Node download checksum mismatch; run setup again.'
    }
    Run $python @('-m','zipfile','-e',$zip,$toolsDir)
    Remove-Item -LiteralPath $zip
    return $localNode
}

if ($Action -in 'start','stop','restart','status') {
    . (Join-Path $PSScriptRoot 'services.ps1')
    exit 0
}

if ($Action -eq 'setup') {
    if (!(Test-Path $python)) {
        $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
        $systemPython = Get-Command python.exe -ErrorAction SilentlyContinue
        $argsPython = @()
        if ($launcher) { $basePython = $launcher.Source; $argsPython = @('-3') }
        elseif ($systemPython -and $systemPython.Source -notlike '*\Microsoft\WindowsApps\*') { $basePython = $systemPython.Source }
        else {
            Run 'winget.exe' @('install','--id','Python.Python.3.12','--exact','--scope','user','--accept-package-agreements','--accept-source-agreements')
            $basePython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
        }
        Run $basePython ($argsPython + @('-m','venv',(Join-Path $apiDir '.venv-run')))
    }
    Run $python @('-m','pip','--disable-pip-version-check','install','-r',(Join-Path $apiDir 'requirements.txt'))
    Set-Location -LiteralPath $uiDir
    $node = Find-Node
    $npm = if ($node) { Join-Path (Split-Path $node) 'npm.cmd' }
    if (!$npm -or !(Test-Path $npm)) {
        $node = Install-LocalNode
        $npm = Join-Path (Split-Path $node) 'npm.cmd'
    }
    $env:Path = "$(Split-Path $node);$env:Path"
    Run $npm @('ci','--no-audit','--no-fund')
    Write-Host 'Ready. Run project.cmd backend and project.cmd frontend in separate terminals.'
    exit 0
}

if (!(Test-Path $python)) { throw 'Run project.cmd setup first.' }
Set-Location -LiteralPath $apiDir
if ($Action -eq 'users') {
    Run $python @('-m','app.list_users')
    exit 0
}
if ($Action -eq 'backend') {
    $listener = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
        Where-Object { $_.Port -eq 8000 -and $_.Address.IPAddressToString -in @('127.0.0.1','0.0.0.0') }
    if ($listener) {
        $schema = Invoke-RestMethod 'http://127.0.0.1:8000/openapi.json' -TimeoutSec 3
        if ($schema.info.title -eq 'Secure Chat API') {
            Write-Host 'Backend already running: http://127.0.0.1:8000'
            exit 0
        }
        throw 'Port 8000 is being used by another service.'
    }
    $env:COOKIE_SECURE = 'false'
    Run $python @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000')
} else {
    $node = Find-Node
    if (!$node -or !(Test-Path (Join-Path $uiDir 'node_modules\vite\bin\vite.js'))) { throw 'Run project.cmd setup first.' }
    $env:Path = "$(Split-Path $node);$env:Path"
    if (!$Address) {
        $interfaces = [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
            $_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -eq 'Wireless80211'
        }
        $Address = $interfaces | ForEach-Object { $_.GetIPProperties().UnicastAddresses } |
            Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } |
            ForEach-Object { $_.Address.IPAddressToString } | Select-Object -First 1
        if (!$Address) { $Address = '127.0.0.1'; Write-Host 'No Wi-Fi detected. Local mode; optionally pass a LAN IPv4 address.' }
    }
    $listeners = @(netstat.exe -ano -p TCP)
    $running = @()
    foreach ($service in @(@{port=8443; mode='mtls'}, @{port=8444; mode='enroll'})) {
        $port = $service.port
        $pattern = '^\s*TCP\s+(?:' + [regex]::Escape($Address) + '|0\.0\.0\.0):' + $port + '\s+\S+:0\s+\S+\s+(\d+)\s*$'
        foreach ($line in $listeners) {
            if ($line -notmatch $pattern) { continue }
            $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($Matches[1])"
            $viteFile = Join-Path $uiDir 'node_modules\vite\bin\vite.js'
            $expected = [regex]::Escape($viteFile) + '"?\s+preview\s+--mode\s+' + $service.mode + '\s+--host\s+' + [regex]::Escape($Address) + '(?:\s|$)'
            if ($owner.Name -ne 'node.exe' -or $owner.CommandLine -notmatch $expected) {
                throw "Port $port is occupied. Check process $($owner.ProcessId) before starting the frontend."
            }
            $running += $port
            break
        }
    }
    if ($running.Count -eq 1) { throw "Only port $running is running. Stop the incomplete frontend in its original terminal, then retry." }
    if ($running.Count -eq 2) { Write-Host 'Frontend already running.' }
    Write-Host "Enrollment: https://${Address}:8444/register"
    Write-Host "Chat:       https://${Address}:8443/chat"
    if ($running.Count -eq 2) { exit 0 }
    Run $python @('-m','app.start_chat',$Address)
}
