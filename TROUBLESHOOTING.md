# Troubleshooting

| Message | What to do |
|---|---|
| Virtualization: off | Turn on Intel VT-x or AMD-V in the BIOS. The PC maker's site explains how |
| KVM: missing | Run `wsl --update`. Check that `.wslconfig` doesn't contain `nestedVirtualization=false` |
| KVM: exists but no access | Run `sudo usermod -aG kvm "$USER"`, then `wsl --shutdown` in PowerShell |
| Not root: FAIL | Your Ubuntu has no normal user. Create one with `adduser`, then use `wsl -u <name>` |
| Memory: FAIL | WSL gets half of the PC's memory by default. Raise `memory=` in `.wslconfig`, or lower `--ram-mb` |
| download failed | Check the connection and run the same command again |
| checksum mismatch | The file was damaged or changed, and was deleted. Try again. If it repeats, don't use the file |
| approval is for a different plan | A setting changed. Review the new plan and use its ID |
| the VM disk is missing | Restore a backup. Setup won't silently make an empty disk |
| QEMU did not start | Review the private diagnostic file `qemu.log` in the VM's folder |

## It feels slow

- The processor draws everything, so fewer pixels help most. Lower the resolution inside the VM first.
- Turn off transparency and animations in the guest's desktop.
- Leave memory for Windows. If Windows starts swapping, both systems slow down.
- On a laptop, use the charger and a high-performance power mode.
