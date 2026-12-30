# wsl-vm-desktop

Run a desktop virtual machine inside WSL2 on Windows 11, without VirtualBox or VMware. It uses QEMU with KVM, runs as a normal user, and masks standard Windows drive mounts under /mnt from the VM process.

**Experimental headless preview. The graphical desktop and focus switcher are unverified.** It has been tested on one laptop with one guest (Alpine Linux). See [the test results](docs/TEST_RESULTS.md) for what was and wasn't tried.

## ONE-PROMPT SETUP

Open this folder in Claude Code, Codex or another coding agent and paste:

> Read AGENTS.md, README.md and INSTALL.md completely. Inspect my environment and run the read-only preflight. Explain the compatibility and security results and proposed changes. Proceed only with supported, authorized setup steps, obtain approval for privileged or irreversible actions, verify hashes, and test each stage. Stop if the environment is incompatible or a license/security requirement cannot be met. Report exactly what was installed, how to start it, how to roll back, and what still needs attention.

Prefer to do it yourself? Follow [INSTALL.md](INSTALL.md).

## What it does

| Part | Purpose |
|---|---|
| `windows/preflight.ps1` | Read-only check of your PC |
| `src/vmdesk.py` | Set up, start, pause, back up and remove a VM |
| `windows/focus-switch.ps1` | Optional: pauses the VM while you work in Windows |

- **Dry run by default.** `setup` and `rollback` only print what they would do until a human approves.
- **Checked downloads.** An install image is used only if its SHA-256 matches.
- **Safe to repeat.** An interrupted setup continues where it stopped.
- **Isolated.** QEMU runs without root, with its system-call filter on, and can't see `C:` or start Windows programs.

## Limits

- **No graphics acceleration.** This tool doesn't connect the VM to the PC's graphics card, so the processor draws the desktop. Expect office-style use, not games or heavy animation.
- **Nested virtualization.** The VM runs inside WSL2's own VM, which costs some speed.
- **Windows 11, x86-64 only.** It has not been tested on AMD processors, Windows on Arm or plain Linux.

## macOS is not supported

This project contains no Apple software, bootloader or macOS instructions, and `setup` refuses Apple disk images. Apple's [macOS licence](https://www.apple.com/legal/sla/) allows macOS only on Apple-branded computers. Please don't open issues about it.

## Licence

The code here is under the [MIT licence](LICENSE). QEMU, the UEFI firmware, WSL and guest systems are separate products with their own licences, and none of them is included. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
