import importlib.metadata as md
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
import tarfile

ROOT = Path(__file__).resolve().parent
SYSTEM = platform.system()
ARCH = {"AMD64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine()]
OUTPUT = ROOT / "dist" / "portables"
NAME = f"BackupDrop-{SYSTEM}-{ARCH}"


def checked(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="backupdrop-build-") as tmp:
        tmp = Path(tmp)
        flags = ["--windowed", "--icon", str(ROOT / "assets/icon.ico")] if SYSTEM == "Windows" else []
        if SYSTEM == "Darwin":
            flags = ["--windowed", "--osx-bundle-identifier", "com.gregboutiere.backupdrop"]
        checked(sys.executable, "-m", "PyInstaller", "--noconfirm", "--noupx", "--onedir", "--name", "BackupDrop",
                "--distpath", str(tmp / "dist"), "--workpath", str(tmp / "build"), "--specpath", str(tmp),
                *flags, str(ROOT / "app.py"), cwd=ROOT)
        package = tmp / NAME
        package.mkdir()
        built = tmp / "dist"
        if SYSTEM == "Darwin":
            shutil.move(built / "BackupDrop.app", package)
            exe = "BackupDrop.app/Contents/MacOS/BackupDrop"
        else:
            for path in (built / "BackupDrop").iterdir():
                shutil.move(path, package)
            exe = "BackupDrop.exe" if SYSTEM == "Windows" else "BackupDrop"
        if SYSTEM == "Linux":
            # The app does not open images, and Qt's optional TIFF plugin requires libtiff5.
            for plugin in package.glob("_internal/PySide6/Qt/plugins/imageformats/libqtiff.so"):
                plugin.unlink()
        copy_notices(package)
        if SYSTEM == "Darwin":
            artifact = OUTPUT / f"BackupDrop-macOS-{ARCH}.zip"
            staged = tmp / artifact.name
            checked("ditto", "-c", "-k", "--keepParent", str(package), str(staged))
            checked("ditto", "-x", "-k", str(staged), str(tmp / "unpacked"))
        elif SYSTEM == "Windows":
            artifact = OUTPUT / f"{NAME}.zip"
            staged = tmp / artifact.name
            shutil.make_archive(str(staged.with_suffix("")), "zip", tmp, NAME)
            with zipfile.ZipFile(staged) as z:
                z.extractall(tmp / "unpacked")
        else:
            artifact = OUTPUT / f"{NAME}.tar.gz"
            staged = tmp / artifact.name
            with tarfile.open(staged, "w:gz") as t:
                t.add(package, arcname=NAME)
            with tarfile.open(staged) as t:
                t.extractall(tmp / "unpacked", filter="data")
        report = tmp / "smoke.txt"
        env = dict(os.environ, BACKUPDROP_SMOKE_REPORT=str(report))
        env.pop("QT_QPA_PLATFORM", None)
        binary = tmp / "unpacked" / NAME / exe
        checked(str(binary), "--packaging-smoke-test", env=env, cwd=tmp, timeout=30)
        if report.read_text(encoding="utf-8").strip() != "OK":
            raise RuntimeError("The relocated binary did not validate a real backup.")
        shutil.copyfile(staged, artifact)
        print("Verified packaged UI and copy:", artifact, flush=True)


def copy_notices(package):
    shutil.copyfile(ROOT / "LICENSE", package / "LICENSE")
    third_party = package / "Third-party"
    third_party.mkdir()
    shutil.copyfile(ROOT / "docs" / "THIRD-PARTY.md", third_party / "README.md")
    for license_name in ('GPL-3.0.txt', 'LGPL-3.0.txt'):
        shutil.copyfile(ROOT / 'docs' / license_name, third_party / license_name)
    versions = [f"Python {platform.python_version()}"]
    for name in ["PySide6-Essentials", "shiboken6", "pyinstaller"]:
        dist = md.distribution(name)
        versions.append(f"{name} {dist.version}")
        found = 0
        for file in dist.files or []:
            path = dist.locate_file(file)
            if ".dist-info" in str(file) and any(x in path.name.lower() for x in ("license", "copying")) and path.is_file():
                destination = third_party / name
                destination.mkdir(exist_ok=True)
                shutil.copyfile(path, destination / path.name)
                found += 1
        if not found and name == "pyinstaller":
            raise RuntimeError(f"No license files found for {name}.")
    base = Path(sys.base_prefix)
    license_file = next((x for x in (base / "LICENSE.txt", base / "LICENSE", base / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "LICENSE.txt") if x.is_file()), None)
    if license_file is None:
        from urllib.request import urlopen
        url = f"https://raw.githubusercontent.com/python/cpython/v{platform.python_version()}/LICENSE"
        with urlopen(url, timeout=15) as response:
            content = response.read(100_000)
        if b"PYTHON SOFTWARE FOUNDATION LICENSE" not in content or len(content) < 10000:
            raise RuntimeError("Could not verify CPython license text.")
        (third_party / "CPython-LICENSE.txt").write_bytes(content)
    else:
        shutil.copyfile(license_file, third_party / "CPython-LICENSE.txt")
    (third_party / "versions.txt").write_text("\n".join(versions) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
