# BackupDrop

**A small desktop app for incremental folder backups.**

![BackupDrop’s monochrome interface with demo folders](docs/backupdrop.png)

Choose a source and a destination by clicking or dragging a folder. BackupDrop copies new files, updates files whose size differs or whose source timestamp is newer, and shows an operation log.

- **Normal mode** keeps destination-only files.
- **Mirror mode** removes destination-only files after a successful non-empty copy scan. Use it only on a folder dedicated to the backup.
- **Automatic backups** run at the selected interval while the app is open.

This is a one-way folder copy, not a versioned backup or content-checksum tool. The interface is in French. The current revision was tested on Windows.

## Run from source

Python 3.10 or newer is required. On Windows, in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Run the tests with `python -m unittest -v` in the same environment. Tests use temporary folders, never your real backup settings.

The application stores the last two folder paths locally in `~/.backupdrop_config.json`. That file is not part of the repository. PySide6 is a third-party dependency installed separately.
