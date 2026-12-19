# BackupDrop

**A small desktop app for incremental folder backups.**

![BackupDrop’s monochrome interface with demo folders](docs/backupdrop.png)

Choose a source and a destination by clicking or dragging a folder. BackupDrop copies new files, updates files whose size differs or whose source timestamp is newer, and shows an operation log.

- **Normal mode** keeps destination-only files.
- **Mirror mode** removes destination-only files after a successful non-empty copy scan. Use it only on a folder dedicated to the backup.
- **Automatic backups** run at the selected interval while the app is open.

This is a one-way folder copy, not a versioned backup or content-checksum tool. The interface is in French.

## Download BackupDrop

[Get the portable builds on GitHub Releases](https://github.com/gregboutiere/BackupDrop/releases/latest). No Python installation is needed. Fully extract the archive first and keep the executable with its accompanying runtime.

| Platform | Archive | Open after extraction |
|---|---|---|
| Windows x64 | `BackupDrop-Windows-x64.zip` | `BackupDrop.exe` |
| Linux x64 | `BackupDrop-Linux-x64.tar.gz` | `./BackupDrop` from the extracted directory |
| macOS | `BackupDrop-macOS.zip` | `BackupDrop.app` in the `arm64` folder for Apple Silicon, or `x64` for Intel |

The Linux build targets Ubuntu 24.04 and similarly recent x64 distributions (glibc 2.39+); it uses system graphics libraries. Builds are checked with a real copy of a temporary file on native CI runners, not on every distribution or hardware configuration. The macOS app is not Developer ID-signed or notarized, so Gatekeeper may prevent first launch. The Windows app is not Authenticode-signed. Verify the published `SHA256SUMS.txt` before trusting a download. The app does not require administrator rights for ordinary folders it can already read and write.

Portable means no installer: preferences are still stored per user, not in the extracted folder.

## Run from source

Python 3.10 or newer is required. On Windows, in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Run the tests with `python -m unittest -v` in the same environment. Tests use temporary folders, never your real backup settings.

The application stores the last two folder paths locally in `~/.backupdrop_config.json`. That file is not part of the repository. PySide6 Essentials is a third-party dependency installed separately when running from source. See [third-party notices](docs/THIRD-PARTY.md) for the portable distributions.

## License and credits

**© 2026 Grégory Boutière.** BackupDrop is free for personal and professional use, including paid work. The original code is not open source. The [BackupDrop free-use license](LICENSE) permits use of official versions, including running the unmodified official source locally, but does not grant permission to redistribute, resell or reuse the original application code in another product without written permission, subject to statutory rights and GitHub's terms. It also grants free use of previously published official releases. Your backed-up files remain yours.

Third-party components retain their own licenses, including Qt / PySide6 under LGPL-3.0 as applicable. See [third-party notices](docs/THIRD-PARTY.md) for rights, sources and library replacement instructions.
