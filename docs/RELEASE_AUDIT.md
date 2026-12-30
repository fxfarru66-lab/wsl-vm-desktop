# Release audit

Checked on 29 December 2026, before any commit or publication.

| Check | Result |
|---|---|
| Names, email addresses, user folders, passwords, keys, tokens or serial numbers in the files | None found |
| Binaries, disk images, firmware, logs, screenshots | None; `.gitignore` is an allow-list |
| Apple software, bootloaders, keys or macOS instructions | None |
| Code copied from other projects | None known; all files were written for this project |
| Git history | Empty; nothing old can leak |
| Third-party licences | Listed in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md); nothing is redistributed |
| Download integrity | SHA-256 pinned for the one guest image; packages come from Ubuntu's signed archive |
| Tests | See [TEST_RESULTS.md](TEST_RESULTS.md), including the untested list |

## Release scope

Experimental Linux VM tooling only. The review covered the Git index, exact file allowlist, metadata, credential patterns, test fixtures and third-party notices. Pattern checks cannot rule out every secret. Do not publish local state or diagnostic logs.

The CLI exposes no web API. Its VM control channel is a local Unix socket. Download failures require a new user action. No remote penetration testing took place.

Graphical interaction and focus switching on a real guest remain unverified. Custom Windows mounts are outside the masking guarantee. Do not use for untrusted guests.
