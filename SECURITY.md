# Security

## Reporting a problem

Use GitHub's private reporting option if available. Otherwise request a private channel without posting details. Never upload logs, VM state, credentials or personal paths.

## What protects Windows

- QEMU runs as your normal Linux user. It refuses to start as root.
- Before QEMU starts, `/mnt/c` and other standard single-letter mounts under `/mnt` are covered with empty folders in QEMU's own view, and the socket that starts Windows programs is hidden.
- All Linux privileges are dropped, and QEMU can't regain them or start other programs.
- No ports are forwarded to the VM. There are no shared folders and no shared clipboard.
- The control socket is inside a folder only you can open.

## What it does not protect

- **Custom drive mounts and alternate paths.** These remain accessible. Avoid using this tool if sensitive host files are reachable there.
- **Your network.** The VM can reach the internet, your home network and services on the PC.
- **Your Linux home folder.** A QEMU escape could read files your Linux user can read.
- **Against kernel bugs.** Isolation relies on the WSL kernel, KVM and Hyper-V. Keep Windows, WSL and Ubuntu updated.
- **The VM's disk at rest.** It isn't encrypted. Use BitLocker or device encryption, or encrypt inside the guest.
- **Secure Boot in the guest.** The firmware file used has it turned off.

Don't use this to study malware.
