<#
  Pauses the VM when its window is not in front, and resumes it when you click back on it.
  A paused VM uses no processor time. Stop with Ctrl+C; the VM is resumed on the way out.
  The clock and network connections inside the VM can jump after a long pause.
#>
param([string]$Distro = 'Ubuntu-24.04', [string]$Name = 'demo', [Parameter(Mandatory)][string]$Tool, [int]$AwaySeconds = 5)
$ErrorActionPreference = 'Stop'
if ($Name -notmatch '^[a-z0-9][a-z0-9-]{0,30}$') { throw 'Bad VM name' }
Add-Type -Namespace Desk -Name Native -MemberDefinition @'
[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(System.IntPtr h, System.Text.StringBuilder s, int n);
'@
function Send-Command($command) { & wsl.exe -d $Distro -- python3 $Tool $command --name $Name }
function Invoke-ResumeCheck {
    Send-Command resume | Out-Null
    return ($LASTEXITCODE -eq 0)
}
function Test-Front {
    $s = New-Object System.Text.StringBuilder 256
    [void][Desk.Native]::GetWindowText([Desk.Native]::GetForegroundWindow(), $s, 256)
    $s.ToString() -like "QEMU ($Name*"
}
$paused = $false; $away = $null; $ticks = 0
try {
    while ($true) {
        Start-Sleep -Milliseconds 400
        if (Test-Front) {
            $away = $null
            if ($paused) { if (Invoke-ResumeCheck) { $paused = $false } else { Start-Sleep -Seconds 2 } }
        } else {
            if (-not $away) { $away = Get-Date }
            if (-not $paused -and ((Get-Date) - $away).TotalSeconds -ge $AwaySeconds) { Send-Command pause; if ($LASTEXITCODE) { break }; $paused = $true }
        }
        if ((++$ticks % 25) -eq 0 -and "$(Send-Command status)" -eq 'stopped') { $paused = $false; break }
    }
} finally { if ($paused) { if (-not (Invoke-ResumeCheck)) { Write-Warning "Resume failed. Check VM status and resume manually." } } }
