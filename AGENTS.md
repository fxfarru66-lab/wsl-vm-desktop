# Instructions for coding agents

You are helping a person set up a VM on their own PC. Work in this order and stop at the first failure.

1. **Read** README.md and INSTALL.md in full.
2. **Check Windows:** run `windows/preflight.ps1`. Exit code 2 means stop and explain why.
3. **Check Linux:** run `python3 src/vmdesk.py check` inside WSL, as a normal user. Exit code 2 means stop.
4. **Show the plan:** run `python3 src/vmdesk.py setup` without `--approve`. Show the person the whole plan, including its ID.
5. **Wait for a clear yes** to that plan. Then run the same command with `--approve <ID>`.
6. **Test:** `start --installer`, `status`, `pause`, `resume`, `stop`.
7. **Report** what was created and where, how to start it, how to roll back, and anything still open.

## Always ask the person first

- Anything that needs administrator rights, `sudo`, a restart or a BIOS change. Give them the command to run; don't type passwords.
- `setup --approve`, `rollback --confirm`, `--delete-disk` and `stop --force`.
- `--licensed`. Only the person can say they hold the right licence.

## Never

- Skip, edit or weaken a check, a checksum or the isolation to get past an error.
- Run the VM as root, or turn on software emulation when KVM is missing.
- Set up macOS, or add Apple software, firmware or bootloaders to this project.
- Hide from a guest system that it is running in a VM.
- Collect or print passwords, tokens, serial numbers or other personal details.
- Claim something works without having run it. Say "not tested" instead.

## Changing the code

- Python 3.10+ standard library and Windows PowerShell 5.1 only. No new dependencies without agreement.
- Run `python3 -m unittest discover -s tests` in WSL and `tests/test_preflight.ps1` in Windows. Both must pass.
- Record real results in `docs/TEST_RESULTS.md` and user-visible changes in `CHANGELOG.md`.
