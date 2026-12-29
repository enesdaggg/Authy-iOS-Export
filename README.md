# Authy-iOS-Export

[![CI](https://github.com/enesdaggg/Authy-iOS-Export/actions/workflows/ci.yml/badge.svg)](https://github.com/enesdaggg/Authy-iOS-Export/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

<a href="README.tr.md"><img src="docs/images/flag-tr.svg" alt="" height="14"> Türkçe</a>

Move your own Authy accounts to another authenticator app. Authy has no export feature, so this guide captures the encrypted account list that Authy downloads when you sign in on an iPhone or iPad. The `authy-export` tool then decrypts it with your backup password and creates an encrypted backup for [2FAS Auth](https://2fas.com), [Aegis](https://getaegis.app) or [KeePassXC](https://keepassxc.org).

- Decrypted seeds stay in memory. The only file the tool writes is a password-protected backup.
- The tool works offline and never replaces an existing file.
- Accounts that cannot be decrypted are listed by name, so none goes missing unnoticed.

Use it only with your own Authy account.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-accounts-dark.png">
  <img src="docs/images/window-accounts-light.png" alt="The window lists seven invented accounts with their current codes. The panel on the left offers a backup for 2FAS Auth, Aegis or KeePassXC." width="820">
</picture>

The window follows the light or dark mode of your system. The accounts in the pictures are invented.

```mermaid
flowchart LR
    A[Authy on iOS] -->|encrypted list| B[mitmproxy]
    B -->|authenticator_tokens.json| C[authy-export]
    C -->|encrypted backup| D[2FAS Auth, Aegis or KeePassXC]
```

## Commands

`authenticator_tokens.json` is the encrypted account list that you save from mitmproxy in step 2. The commands read it but never change it.

There are three ways to use the tool: the window (`authy-export gui`), a menu that asks for each step (`authy-export` without a command), and the commands below.

| Command | What it does |
| --- | --- |
| `authy-export check authenticator_tokens.json` | Tests the backup password and lists accounts that cannot be decrypted |
| `authy-export 2fas authenticator_tokens.json -o accounts.2fas` | Creates an encrypted backup for 2FAS Auth |
| `authy-export aegis authenticator_tokens.json -o accounts.json` | Creates an encrypted backup for Aegis |
| `authy-export keepassxc authenticator_tokens.json -o keepassxc.json` | Creates an encrypted file that KeePassXC can import |
| `authy-export codes accounts.2fas` | Shows the current codes in a backup, so you can compare them with your apps. Also accepts `authenticator_tokens.json` |
| `authy-export sample -o sample.2fas` | Creates a backup with invented accounts for a trial import |
| `authy-export gui` | Opens a window to decrypt the Authy file, compare codes and save a backup |

`codes` prints a numbered list. This one comes from the sample accounts:

```text
Valid for 21 more seconds:
   1   742 224   Sample only
   2   739 079   Sample with issuer / test@example.com
   3   137 210   Café with accents
   4  6082 1293  Sample 8 digits
```

## Requirements

- A computer with Python 3.11 or newer and [mitmproxy](https://www.mitmproxy.org)
- An iPhone or iPad, preferably not your main device
- Authy cloud backups turned on, and your backup password
- Full-disk encryption on the computer, such as BitLocker, FileVault or LUKS

> [!WARNING]
> If you use Authy on one device only, [enable multi-device](https://help.twilio.com/articles/19753646900379-Enable-or-Disable-Authy-Multi-Device) before you remove the app. Without it you cannot sign in again until Twilio recovers your account, which takes at least 24 hours.

## Step 1: Set up mitmproxy

1. On the computer, run `mitmweb --allow-hosts "api.authy.com"`. Only traffic to Authy will be decrypted.
2. On the iOS device, open Settings > Wi-Fi > (your network) > Configure Proxy and select Manual. Enter the private IP address of the computer (often `192.168.x.x` or `10.x.x.x`) and port `8080`.
3. In Safari, open `http://mitm.it`. Type `http://`, because the page does not load over HTTPS. Download the iOS certificate.
4. In Settings, tap "Profile Downloaded" and install the profile.
5. In Settings > General > About > Certificate Trust Settings, turn on full trust for the mitmproxy certificate. Authy shows an SSL error if you skip this step.

mitmproxy creates this certificate on your computer and does not share it. Anyone who has its private key can read the traffic of a device that trusts it, so remove it in step 5.

## Step 2: Capture the account list

1. Delete Authy from the iOS device and install it again. The app has no sign-out button.
2. Sign in with the proxy on, and stop when Authy asks for the backup password.
3. In mitmweb, search the flow list for `authenticator_tokens`. Open the request whose response starts like this:

   `{"message": "success", "authenticator_tokens": [{"account_type": "authenticator", "digits": 6, "encrypted_seed": ...`

4. In the Flow tab, select Download and save the file as `authenticator_tokens.json`.
5. Turn the proxy off on the device, then stop mitmweb with Ctrl+C.

> [!NOTE]
> If Authy reports an attestation or integrity error, turn the proxy off, enter your phone number, and turn the proxy on again before you choose SMS, call or existing device. Users have [reported](https://github.com/AlexTech01/Authy-iOS-MiTM/issues/8) that this works. Twilio can block this method at any time.

## Step 3: Create the backup

Download this repository:

```sh
git clone https://github.com/enesdaggg/Authy-iOS-Export.git
cd Authy-iOS-Export
```

Install the tool. On Windows, use PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install .
.\.venv\Scripts\Activate.ps1
```

On macOS and Linux:

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install .
source .venv/bin/activate
```

Test your backup password first. This command writes no file:

```sh
authy-export check authenticator_tokens.json
```

Then create the backup for your new app:

```sh
authy-export 2fas authenticator_tokens.json -o accounts.2fas
authy-export aegis authenticator_tokens.json -o accounts.json
authy-export keepassxc authenticator_tokens.json -o keepassxc.json
```

The tool shows a generated export password once. Save it in your password manager and keep a second copy on paper, because nobody can recover it. To set your own password, add `--choose-password`.

In the window, choose the file, enter your backup password and select Save backup. It shows the generated password in the same way:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-saved-dark.png">
  <img src="docs/images/window-saved-light.png" alt="After saving, the window shows the export password with a Copy button and the next three steps." width="820">
</picture>

To try the import before using real accounts, create a backup with invented ones: `authy-export sample -o sample.2fas`.

## Step 4: Import and compare

1. Send the backup file to your phone.
2. In 2FAS, open the 2FAS Backup settings and import the file. In Aegis, use Settings > Import & Export. Enter the export password.
3. On the computer, run `authy-export codes accounts.2fas`. It lists the current code of every account. Compare the list with the new app and with Authy.

### KeePassXC

KeePassXC on your computer can create the codes too. It stores the seeds as standard `otpauth://` addresses and can show each one as a QR code, so the copy does not depend on one phone app.

1. In KeePassXC, open Database > Import… and select "Bitwarden (.json)". The tool uses this format because KeePassXC can read it encrypted. You do not need Bitwarden.
2. Select `keepassxc.json`, enter the export password and import into a new database with its own password. If your two-factor codes are in the same database as your passwords, anyone who opens it has both.
3. Right-click an entry and select TOTP > Show TOTP to see its code. The entry list only shows a clock icon.
4. Compare the codes, then delete `keepassxc.json`. Its password is no longer needed. Keep a copy of the database on another device.

The clocks of both devices must be correct. Keep Authy until every account matches.

| App | Status |
| --- | --- |
| 2FAS Auth on iOS | Import and codes checked on an iPhone with sample accounts, and a real account list imported, December 2026 |
| 2FAS Auth on Android | Same file format, import not tested |
| Aegis | Opens with the [decryption script](https://github.com/beemdevelopment/Aegis/blob/master/docs/decrypt.py) of the Aegis project, import in the app not tested |
| KeePassXC 2.8.0 | Import and codes checked on Windows, December 2026 |

## Step 5: Clean up

1. On the iOS device, set Configure Proxy to Off.
2. Remove the mitmproxy profile in Settings > General > VPN & Device Management.
3. Delete `authenticator_tokens.json`. Your backup password is its only protection.
4. Delete the `.mitmproxy` folder in your home directory if you do not use mitmproxy for anything else.
5. Renew the two-factor setup of your most important accounts, such as email, banking and your password manager. This makes any leftover copy of the old seeds useless.

[SECURITY.md](SECURITY.md) explains what the tool protects against and what it cannot prevent.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| "No account could be decrypted" | Check the backup password. It is not your Authy PIN or your Twilio password. Spaces and letter case count. If the password is right, `authenticator_tokens.json` may be damaged or incomplete. |
| "the seed is not Base32 (the IV may be wrong)" | The password is probably right, but the `unique_iv` value does not belong to this account. Capture the list again. |
| "missing" or "invalid" value | Authy sent this account without the value, or in a form the tool cannot read. The other accounts are not affected. Capture the list again. If the message stays, add the account to your new app by hand and export the others with `--skip-failed`. |
| "Passwords can only be typed in an interactive terminal" | Use PowerShell or Windows Terminal instead of Git Bash. |
| "The window cannot be opened" | Try again, or run `authy-export` without a command to use the menu. On Windows, Python 3.13.0 cannot open windows from a virtual environment. Install a newer version. |
| "may upload" | The file is in a cloud folder such as OneDrive. Move it to a local folder, then delete the online copy and empty the online recycle bin. |
| "Same seed" | Two entries are copies of one account. 2FAS keeps only one of them. |
| Codes differ | Set the clock of both devices automatically and compare again. |

Accounts that Authy created itself, usually with 7-digit codes, are not in the `authenticator_tokens` list. Set up two-factor authentication again on those websites.

This method does not work on unrooted Android devices, because Authy for Android trusts only system certificates.

## Development

```sh
python -m pip install -e ".[dev]"
pytest
ruff check . && ruff format --check . && mypy
```

The tests use invented accounts only. Never add a real capture or backup to the repository or to an issue.

To support another app, add a module with a `BackupFormat` to `src/authy_export/exporters` and register it in `FORMATS`. The shared tests and the command line pick it up from there.

## License

[MIT](LICENSE). This project began as a fork of [Authy-iOS-MiTM](https://github.com/AlexTech01/Authy-iOS-MiTM) by Alex K, who described the capture method.

Authy is a trademark of Twilio. This project is not affiliated with Twilio, 2FAS, Aegis, KeePassXC or Bitwarden.
