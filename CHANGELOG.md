# Changelog

## 0.1.0 (unreleased)

- Rename the project to Authy-iOS-Export.
- Add the `authy-export` command, which decrypts a capture in memory.
- Add encrypted backups for 2FAS Auth and Aegis, and an encrypted import file for KeePassXC.
- Add `check` to test a backup password, `codes` to compare codes, and `sample` to try an import with invented accounts.
- Add a step-by-step menu, which opens when no command is given, and a window (`authy-export gui`).
- Warn about files in OneDrive and in the cloud folders of macOS.
- Remove `decrypt.py`, which saved seeds in plain text and reported success after a wrong password.
- List accounts that cannot be decrypted, with a likely cause for each.
- Read long seeds, which Authy sends as Base64 text with line breaks.
- Rewrite the guide, with cleanup steps and a Turkish version.
- Run tests, type checks and a vulnerability scan on GitHub Actions.
