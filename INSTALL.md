# Install

Steps marked **[you]** need a person, because they need administrator rights or a decision.

## 1. Check Windows

In PowerShell, from this folder:

```powershell
powershell -NoProfile -File windows\preflight.ps1
```

This changes nothing. `Get-ExecutionPolicy` shows the current policy. Stop if it blocks the script. If the check says `STOPPED`, fix what it names first.

## 2. Install WSL and Ubuntu [you]

Skip this if `wsl -l -v` already lists Ubuntu-24.04. Otherwise, in PowerShell as administrator:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart if Windows asks, then create your Linux user account when Ubuntu opens.

## 3. Install the packages [you]

In Ubuntu:

```bash
sudo apt-get update
sudo apt-get install qemu-system-x86 qemu-system-gui qemu-utils ovmf
sudo usermod -aG kvm "$USER"
```

Close Ubuntu, run `wsl --shutdown` in PowerShell, and open Ubuntu again so the group change takes effect. `wsl --shutdown` closes every running WSL program.

The exact versions tested are in [dependencies.json](dependencies.json). Other versions give a warning, not an error.

## 4. Check Linux

```bash
python3 src/vmdesk.py check
```

## 5. Create the VM

```bash
python3 src/vmdesk.py setup
```

This is a dry run. Read the plan, then run the same command with the `--approve` code it prints.

To use another system, give your own image and the checksum from its publisher:

```bash
python3 src/vmdesk.py setup --name mylinux --image ~/image.iso --sha256 <checksum> --licensed
```

## 6. Start it

```bash
python3 src/vmdesk.py start --installer
```

After installing the system inside the VM, start it without `--installer`. Alpine logs in as `root` with no initial password. Set one immediately.

| Command | Result |
|---|---|
| `status` | running, paused or stopped |
| `pause` / `resume` | freeze and continue |
| `stop` | normal shutdown |
| `stop --force` | cuts the power; unsaved work is lost |

## 7. Optional: pause it while you use Windows

```powershell
powershell -NoProfile -File windows\focus-switch.ps1 -Name demo -Tool /path/to/src/vmdesk.py
```

## Back up

Shut the VM down first.

```bash
python3 src/vmdesk.py backup --to ~/vm-backup
python3 src/vmdesk.py verify-backup ~/vm-backup
```

To restore, copy `disk.qcow2` and `firmware-vars.fd` back into `~/.local/share/wsl-vm-desktop/<name>/`.

The default virtual disk is 20 GiB and grows with use. Plan for its full size plus installation media and backups.

## Roll back

```bash
python3 src/vmdesk.py rollback
```

Review the dry run and use the printed `--confirm PLAN_ID` only with the same options. Changing disk deletion requires a fresh review. By default the VM's disk is kept; `--delete-disk` removes it for good. Packages, WSL and Ubuntu stay installed.
