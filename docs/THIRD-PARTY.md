# BackupDrop: bundled third-party software

BackupDrop is distributed with unmodified, dynamically loaded Qt and Qt for Python (PySide6 and Shiboken) libraries under LGPL-3.0. BackupDrop's original application code is subject to its separate free-use license (see the LICENSE file in the distribution or the official repository). The terms of these third-party licenses, including the right to modify and replace LGPL-covered libraries and reverse engineer to debug those modifications, are not restricted.

- [Qt 6.11.1 corresponding source, module by module](https://download.qt.io/official_releases/qt/6.11/6.11.1/submodules/), including Qt Base, SVG, Image Formats and (Linux) Wayland. Qt Base contains notices and source for third-party code used within it. [Qt 6 third-party notices](https://doc.qt.io/qt-6/licenses-used-in-qt.html).
- [PySide6 and Shiboken 6.11.1 corresponding source](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.1-src/pyside-setup-everywhere-src-6.11.1.tar.xz) and [third-party notices](https://doc.qt.io/qtforpython-6/licenses.html).
- [PyInstaller 6.20.0 source and license exception](https://github.com/pyinstaller/pyinstaller/tree/v6.20.0) for its bootloader.
- CPython version and license are included in each build. [CPython release sources](https://www.python.org/downloads/source/).

These source links are available without charge; consult the exact versions in each platform's Third-party/versions.txt. See the packaging script and workflow in the release tag for build instructions. Qt is kept outside the executable: use compatible ABI builds of replacement libraries in the extracted runtime tree (in the macOS bundle, use Contents/Frameworks and its linked resources). Re-sign your modified macOS bundle ad hoc if necessary. No application signing or integrity check blocks replacement. The platform's own security rules still apply.
