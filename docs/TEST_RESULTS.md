# Test results

## Release candidate

Clean export checks cover 24 Python tests, 11 Windows fixtures and simulated resume failure and recovery. A local HTTP 429 test requires one request, zero automatic retries and no partial file. No public service was load-tested. Live graphical testing remains outstanding.

## Earlier baseline

Run on 29 December 2026 on one PC: Intel Core i7-14650HX, 16 GB memory, Windows 11 build 26300, WSL 3.0.5, Ubuntu 24.04, QEMU 8.2.2. The code was exported from the staged files into a new folder and run as an unprivileged user.

| Test | Result |
|---|---|
| Unit tests, `tests/test_vmdesk.py` | 20 of 20 passed |
| Preflight against made-up PCs, `tests/test_preflight.ps1` | 10 of 10 passed |
| Preflight on the real PC | Compatible, exit code 0 |
| Refuses to run as root | Passed |
| Dry run changes nothing | Passed |
| Alpine 3.25.1 downloaded, checksum matched, VM created | Passed, 21 s |
| Alpine starts to its login screen | Passed |
| QEMU has no root, no privileges, system-call filter on | Passed |
| Windows `C:` drive as QEMU sees it | Empty |
| Pause and resume | Passed |
| Backup refused while the VM runs | Passed |
| Backup and verify | Passed |
| Rollback, including disk deletion | Passed |
| Normal `stop` while the live installer image was running | **No reaction within 20 s**; `stop --force` worked |
| Focus switcher pauses, and ends when the VM stops | Passed with a stand-in VM |

The unit tests cover too little memory or disk, no KVM, Arm, missing packages, a missing file, a damaged file, a cut-off download, a file larger than expected, and an interruption followed by a second run.

## Not tested

- AMD processors, other Windows builds, other WSL or Ubuntu versions
- Installing Alpine to the VM's disk, or any other guest
- A VM window on screen: the Alpine test ran without one
- The focus switcher bringing a real VM back when its window is clicked
- Setup by a coding agent from the one-prompt text, from start to finish
