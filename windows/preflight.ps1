<#
  Read-only check of a Windows PC. Changes nothing, needs no admin rights, sends nothing anywhere,
  and prints no serial numbers, user names or computer names.
  Exit code: 0 = compatible, 2 = not compatible.
  -FactsFile lets the tests feed in a made-up PC.
#>
param([switch]$Json, [string]$FactsFile, [string]$Drive = 'C')
$ErrorActionPreference = 'Stop'

function Get-Facts {
    $os = Get-CimInstance Win32_OperatingSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    $cs = Get-CimInstance Win32_ComputerSystem
    $wsl = $null
    if (Get-Command wsl.exe -ErrorAction SilentlyContinue) {
        $old = $env:WSL_UTF8; $env:WSL_UTF8 = '1'
        try { $line = @(& wsl.exe --version) | Select-Object -First 1; if ("$line" -match '(\d+\.\d+\.\d+)') { $wsl = $matches[1] } } catch { } finally { $env:WSL_UTF8 = $old }
    }
    [pscustomobject]@{
        windows        = $os.Caption
        build          = [int]$os.BuildNumber
        arch           = $env:PROCESSOR_ARCHITECTURE
        cpu            = $cpu.Name.Trim()
        threads        = [int]$cpu.NumberOfLogicalProcessors
        virtualization = [bool]($cpu.VirtualizationFirmwareEnabled -or $cs.HypervisorPresent)
        hypervisor     = [bool]$cs.HypervisorPresent
        ram_gb         = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
        free_ram_gb    = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
        free_disk_gb   = ((Get-PSDrive $Drive).Free / 1GB)
        wsl            = $wsl
        gpus           = @(Get-CimInstance Win32_VideoController | ForEach-Object Name)
    }
}
$f = if ($FactsFile) { Get-Content $FactsFile -Raw | ConvertFrom-Json } else { Get-Facts }

$rows = New-Object System.Collections.ArrayList
function Add-Row($result, $name, $detail) { [void]$rows.Add([pscustomobject]@{ result = $result; name = $name; detail = $detail }) }
function Test-Min($name, $ok, $good, $detail) {
    Add-Row $(if (-not $ok) { 'FAIL' } elseif (-not $good) { 'WARN' } else { 'PASS' }) $name $detail
}
$win11 = $f.build -ge 22000
Test-Min 'Windows' $win11 $true "$($f.windows), build $($f.build) (Windows 11 needed)"
Test-Min 'CPU type' ($f.arch -eq 'AMD64') $true $f.arch
Test-Min 'Virtualization' $f.virtualization $true $(if ($f.virtualization) { 'on' } else { 'off: a human must turn it on in the BIOS' })
Test-Min 'Memory' ($f.ram_gb -ge 7.5) ($f.ram_gb -ge 15) "$($f.ram_gb) GB total, $($f.free_ram_gb) GB free (8 needed, 16 advised)"
Test-Min 'Processor threads' ($f.threads -ge 4) ($f.threads -ge 8) "$($f.threads) (4 needed, 8 advised)"
Test-Min 'Disk space' ($f.free_disk_gb -ge 15) ($f.free_disk_gb -ge 40) "$($f.free_disk_gb) GB free (15 needed, 40 advised)"
$wslOk = $f.wsl -and ([version]$f.wsl -ge [version]'2.0.0')
Test-Min 'WSL' $wslOk $true $(if ($f.wsl) { "$($f.wsl) (2.0.0 needed)" } else { 'not installed; see INSTALL.md' })
Add-Row 'INFO' 'Graphics' "$($f.gpus -join ', '). The VM cannot use these directly; its desktop is drawn by the processor"

$ok = -not ($rows | Where-Object result -eq 'FAIL')
if ($Json) { [pscustomobject]@{ compatible = $ok; facts = $f; results = $rows } | ConvertTo-Json -Depth 5 }
else {
    $rows | ForEach-Object { '[{0}] {1}: {2}' -f $_.result, $_.name, $_.detail }
    if ($ok) { 'COMPATIBLE. Nothing was changed.' } else { 'STOPPED: this PC does not meet the requirements. Nothing was changed.' }
}
exit $(if ($ok) { 0 } else { 2 })
