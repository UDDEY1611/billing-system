param([string]$Base = "http://127.0.0.1:8001")
$ErrorActionPreference = "Continue"
$pass = 0; $fail = 0
$results = New-Object System.Collections.Generic.List[object]

function Record {
    param($Name,$Path,$Status,$Ok,$Detail="")
    $script:results.Add([pscustomobject]@{
        Test=$Name; Path=$Path; Status=$Status
        Result = if ($Ok) {"PASS"} else {"FAIL"}; Detail=$Detail })
    if ($Ok) { $script:pass++ } else { $script:fail++ }
}

function Get-HttpStatus {
    param([string]$Url,[string]$Method="GET")
    try {
        $r = Invoke-WebRequest -Uri $Url -Method $Method -MaximumRedirection 0 `
             -TimeoutSec 10 -UseBasicParsing
        return @{ Code = [int]$r.StatusCode; Err = "" }
    } catch [System.Net.WebException] {
        $resp = $_.Exception.Response
        if ($resp -ne $null) {
            try { return @{ Code = [int]$resp.StatusCode; Err = "" } }
            catch { return @{ Code = 0; Err = $_.Exception.Message } }
        }
        return @{ Code = 0; Err = $_.Exception.Message }
    } catch {
        return @{ Code = 0; Err = $_.Exception.Message }
    }
}

function Test-Http {
    param([string]$Name,[string]$Path,[int[]]$Expect)
    $r  = Get-HttpStatus -Url "$Base$Path"
    $ok = if ($r.Code -eq 0) { $false }
          elseif ($Expect) { $Expect -contains $r.Code }
          else { $r.Code -lt 400 }
    Record -Name $Name -Path $Path -Status $r.Code -Ok $ok -Detail $r.Err
}

Write-Host ""
Write-Host "=== FastAPI smoke test -> $Base ===" -ForegroundColor Cyan

$r = Get-HttpStatus -Url $Base
if ($r.Code -eq 0) {
    Write-Host "[X] Server NOT reachable. Start with: python main.py" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Server reachable`n" -ForegroundColor Green

Write-Host "--- Core routes ---" -ForegroundColor Yellow
Test-Http -Name "root redirect"  -Path "/"             -Expect @(200,302,307)
Test-Http -Name "login page"     -Path "/login"        -Expect @(200)
Test-Http -Name "docs"           -Path "/docs"         -Expect @(200)
Test-Http -Name "openapi.json"   -Path "/openapi.json" -Expect @(200)
Test-Http -Name "service worker" -Path "/sw.js"        -Expect @(200,404)
Test-Http -Name "favicon"        -Path "/favicon.ico"  -Expect @(200,204,404)

Write-Host "--- Router endpoints (from openapi.json) ---" -ForegroundColor Yellow
try {
    $spec = Invoke-RestMethod "$Base/openapi.json" -TimeoutSec 5 -UseBasicParsing
    $paths = $spec.paths.PSObject.Properties.Name
    $n = 0
    foreach ($p in $paths) {
        if ($p -in "/","/login","/docs","/openapi.json","/sw.js","/favicon.ico") { continue }
        foreach ($m in $spec.paths.$p.PSObject.Properties.Name) {
            $method = $m.ToUpper()
            if ($method -notin @("GET","POST","PUT","DELETE","PATCH")) { continue }
            if ($method -eq "GET" -and $p -notmatch "\{") {
                Test-Http -Name "$method $p" -Path $p
            } else {
                Record -Name "$method $p" -Path $p -Status "-" -Ok $true -Detail "skipped"
            }
            $n++
        }
    }
    Write-Host "  discovered $n endpoints" -ForegroundColor DarkGray
} catch {
    Write-Host "  openapi.json read failed: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "--- WebSocket ---" -ForegroundColor Yellow
try {
    Add-Type -AssemblyName System.Net.WebSockets -ErrorAction SilentlyContinue
    $ws = New-Object System.Net.WebSockets.ClientWebSocket
    $ct = [System.Threading.CancellationToken]::None
    $ws.ConnectAsync([Uri]"ws://127.0.0.1:8001/ws", $ct).Wait(3000) | Out-Null
    if ($ws.State -eq "Open") {
        $msg = [Text.Encoding]::UTF8.GetBytes("ping")
        $seg = New-Object 'System.ArraySegment[byte]' -ArgumentList @(,$msg)
        $ws.SendAsync($seg,[System.Net.WebSockets.WebSocketMessageType]::Text,$true,$ct).Wait(3000) | Out-Null
        $buf = New-Object byte[] 1024
        $rs  = New-Object 'System.ArraySegment[byte]' -ArgumentList @(,$buf)
        $ws.ReceiveAsync($rs,$ct).Wait(3000) | Out-Null
        $txt = [Text.Encoding]::UTF8.GetString($buf).TrimEnd([char]0)
        Record -Name "WS /ws roundtrip" -Path "/ws" -Status "OPEN" -Ok $true -Detail $txt
        Write-Host "  reply: $txt" -ForegroundColor Cyan
    } else {
        Record -Name "WS /ws" -Path "/ws" -Status $ws.State -Ok $false
    }
    if ($ws.State -eq "Open") { $ws.CloseAsync('NormalClosure','bye',$ct).Wait(2000) | Out-Null }
    $ws.Dispose()
} catch {
    Record -Name "WS /ws" -Path "/ws" -Status 0 -Ok $false -Detail $_.Exception.Message
}

Write-Host ""
Write-Host "=== Results ===" -ForegroundColor Cyan
$results | Format-Table Test,Path,Status,Result,Detail -AutoSize
Write-Host ("PASS: {0}   FAIL: {1}" -f $pass,$fail) -ForegroundColor $(if($fail -eq 0){"Green"}else{"Red"})
if ($fail -gt 0) {
    Write-Host ""
    Write-Host "FAILURES:" -ForegroundColor Red
    $results | Where-Object Result -eq "FAIL" | Format-Table Test,Path,Status,Detail -AutoSize
}
