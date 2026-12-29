# Security

## Report a vulnerability

Use "Report a vulnerability" in the Security tab of this repository. Never include a real capture, backup, password or seed. The tests show how to build a synthetic capture.

## What the tool protects

An authenticator seed is as good as a permanent copy of your second factor, so the tool is built to leave none behind:

- Seeds are decrypted in memory. No temporary file is written, and the finished backup is encrypted before it reaches the disk.
- Seeds and the Authy backup password are never printed. Messages can contain account names, so check them before you share them.
- The generated export password is shown once, in the terminal or in the window. It has about 123 bits of entropy.
- A backup is decrypted and compared in memory before it is saved. Existing files are never replaced.
- The tool opens no network connection. A test records file and socket activity during an export and fails if anything other than the backup is written.

## What it cannot prevent

- Python cannot reliably erase memory. The operating system may write parts of it to a swap or hibernation file. Full-disk encryption covers a lost or stolen computer.
- Malware on the computer can read the seeds while the tool runs.
- The capture is protected by your Authy backup password alone. Someone who copies the file can try passwords offline, so delete it when you are done. Deleting a file on an SSD does not guarantee that its data is gone.
- 2FAS derives its key with only 10,000 rounds of PBKDF2. This is why the tool insists on an export password of at least 16 characters. A generated one is much stronger than most chosen ones.
- `authy-export codes` shows valid login codes, but only in a terminal. Each one expires after about 30 seconds, but do not run the command while sharing your screen.
- If you copy the export password in the window, the clipboard is cleared after 60 seconds while the window is open. Clipboard history or synchronization in Windows can keep a copy. Turn them off first, or type the password.
- The tool warns about files in OneDrive on Windows and in the standard cloud folders of macOS. It does not recognize other synchronization or backup programs.
- An iOS device that trusts the mitmproxy certificate stays exposed until you remove the certificate.

If you think a seed has leaked, renew the two-factor setup on the website concerned. Deleting copies is not enough.

## Cryptography

| Data | Key derivation | Encryption |
| --- | --- | --- |
| Authy capture | PBKDF2-HMAC-SHA1, usually 100,000 rounds | AES-256-CBC |
| 2FAS backup | PBKDF2-HMAC-SHA256, 10,000 rounds | AES-256-GCM |
| Aegis vault | scrypt (N=32768, r=8, p=1) | AES-256-GCM |
| KeePassXC import file | PBKDF2-HMAC-SHA256, 600,000 rounds, then HKDF | AES-256-CBC with HMAC-SHA256 |

Each scheme is fixed by the app concerned. The primitives come from the [cryptography](https://cryptography.io) package, the only runtime dependency.
