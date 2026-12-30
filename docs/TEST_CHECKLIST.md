# Test checklist

Use a new clone and a normal Linux user. Write what happened in [TEST_RESULTS.md](TEST_RESULTS.md), including failures.

1. In Windows: `powershell -NoProfile -File tests\test_preflight.ps1`
2. In Windows: `windows\preflight.ps1` on the real PC.
3. In WSL: `python3 -m unittest discover -s tests`
4. `python3 src/vmdesk.py check` as root. It must refuse.
5. `setup` without `--approve`. No folder may appear in `~/.local/share/wsl-vm-desktop`.
6. `setup --approve <ID>`. Run it a second time; every step must say `already done`.
7. `start --installer`. The VM's window must reach the login screen.
8. While it runs, look up QEMU's process ID and check:
   - `grep -E 'CapEff|NoNewPrivs|Seccomp' /proc/<PID>/status` shows zeros, `1` and `2`.
   - `ls /proc/<PID>/root/mnt/c` is empty.
9. `pause`, `status`, `resume`, `status`.
10. `backup` while running. It must refuse.
11. `stop`, then `backup`, `verify-backup`.
12. `rollback`, first without and then with `--confirm`.
13. Before a release: search the files and the git history for names, passwords, keys and large files.
