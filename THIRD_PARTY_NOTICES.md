# Third-party notices

**This repository contains no third-party code, binaries, firmware or images.** Everything below is a separate product that you install or download from its own publisher.

| Product | Used for | Licence | Source |
|---|---|---|---|
| QEMU | Runs the VM | GPL-2.0, with parts under compatible licences | https://www.qemu.org |
| EDK II / OVMF | UEFI firmware, from Ubuntu's `ovmf` package | BSD-2-Clause-Patent, with parts under other licences | https://github.com/tianocore/edk2 |
| Python | Runs `vmdesk.py` | PSF License | https://www.python.org |
| util-linux | `unshare` and `setpriv` | GPL-2.0-or-later and others | https://github.com/util-linux/util-linux |
| WSL | Linux on Windows | MIT; Windows itself is proprietary | https://github.com/microsoft/WSL |
| Ubuntu | Linux host | Various | https://ubuntu.com |
| Alpine Linux | Test guest, downloaded on request | Various | https://alpinelinux.org |

The exact licence texts for installed Ubuntu packages are in `/usr/share/doc/<package>/copyright`.

Product names belong to their owners. This project isn't affiliated with or endorsed by any of them.
