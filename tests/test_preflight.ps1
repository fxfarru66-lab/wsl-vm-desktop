# Runs preflight.ps1 against made-up PCs. Exit code 0 means every case behaved as expected.
$script = Join-Path (Split-Path $PSScriptRoot) 'windows\preflight.ps1'
$good = @{ windows = 'Windows 11'; build = 26300; arch = 'AMD64'; cpu = 'x'; threads = 16; virtualization = $true; hypervisor = $true; ram_gb = 32; free_ram_gb = 20; free_disk_gb = 200; wsl = '3.0.5'; gpus = @('x') }
$cases = @(
    @('good PC', @{}, 0), @('Windows 10', @{ build = 19045 }, 2), @('Arm', @{ arch = 'ARM64' }, 2),
    @('virtualization off', @{ virtualization = $false }, 2), @('4 GB memory', @{ ram_gb = 4 }, 2),
    @('8 GB memory warns only', @{ ram_gb = 7.8 }, 0), @('2 threads', @{ threads = 2 }, 2),
    @('below threshold', @{ free_disk_gb = 14.6 }, 2), @('full disk', @{ free_disk_gb = 3 }, 2), @('no WSL', @{ wsl = $null }, 2), @('old WSL', @{ wsl = '1.2.5' }, 2)
)
# Load only the resume check so the test never controls a live VM.
$focus = Join-Path (Split-Path $PSScriptRoot) 'windows\focus-switch.ps1'
$errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($focus, [ref]$null, [ref]$errors)
if ($errors.Count) { throw 'Focus script parse failure' }
$fn = $ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Invoke-ResumeCheck'}, $true)
. ([scriptblock]::Create($fn.Extent.Text))
function Send-Command($command) {
    if ($command -ne 'resume') { throw 'Unexpected VM operation' }
    $script:LASTEXITCODE = $script:mockExit
}
$script:mockExit = 1
if (Invoke-ResumeCheck) { throw 'Failed resume was accepted' }
$script:mockExit = 0
if (-not (Invoke-ResumeCheck)) { throw 'Resume retry failed' }
'Resume failure and recovery passed'
$bad = 0; $file = Join-Path ([IO.Path]::GetTempPath()) "preflight-$PID.json"
try {
    foreach ($c in $cases) {
        $f = $good.Clone(); foreach ($k in $c[1].Keys) { $f[$k] = $c[1][$k] }
        $f | ConvertTo-Json | Set-Content $file -Encoding utf8
        $out = & powershell.exe -NoProfile -File $script -FactsFile $file
        $ok = $LASTEXITCODE -eq $c[2]; if (-not $ok) { $bad++; $out }
        '{0} {1} (exit {2})' -f $(if ($ok) { 'ok  ' } else { 'FAIL' }), $c[0], $LASTEXITCODE
    }
} finally { Remove-Item $file -ErrorAction SilentlyContinue }
"$($cases.Count - $bad) of $($cases.Count) passed"; exit $bad
