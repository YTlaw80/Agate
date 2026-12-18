# Building Agate

Build from a clean checkout. No game installation, mod files or private credentials are needed. Desktop packages use pinned Python runtime archives from GitHub. The first build requires internet access. Inspect the workflow in [.github/workflows/build.yml](.github/workflows/build.yml) for the runner configurations.

## Desktop

Use Python 3.14, curl and a native compiler. On Windows open an x64 Native Tools Command Prompt for Visual Studio with the C++ desktop workload and Windows SDK installed. On macOS install the Xcode command line tools with a macOS 14 or newer SDK.

From the desktop directory run these commands using the host Python.

```sh
cd desktop
python -B build.py
```

The build verifies runtime archives against runtime-lock.json. It recreates the target folder in desktop/out and writes the ZIP and its SHA-256 to desktop/dist. The two JSON files in core/data are per-platform GD 2.2091 comparison fingerprints. Packaging copies the selected table to data/2.2091.json. A release version change requires updating both version.txt and core/agate.py.

Run the scanner tests and packaged runtime checks from the same directory.

**Windows x64 · cmd**

```bat
set PYTHONPATH=core
set PYTHONUTF8=1
python -B -m unittest test_agate
out\win\Agate\runtime\python.exe -I -S -B check.py
```

**macOS · shell**

```sh
PYTHONPATH=core python3 -B -m unittest test_agate
out/mac/Agate.app/Contents/MacOS/Agate --check
out/mac/Agate.app/Contents/Resources/runtime/bin/python3.14 -I -S -B check.py
```

The runtime check reads a synthetic Zstandard ZIP and checks the public catalog. It does not launch Geometry Dash. The additional legacy decompression test needs the optional python-zstandard module.

## Android preview

Use JDK 21 and Android SDK 35 with Build Tools 35.0.0. Set ANDROID_HOME and run from the repository root on Linux or macOS.

```sh
bash android/build.sh preview
```

The APK in android/build is signed with a local test key. CI generates a different key on each run. Export any data you need before switching builds. APK signature verification is part of the build. The optional emulator suite requires a disposable device and network access. See [Android notes](android/README.md).

## Automation

Pushes to main, version tags matching v*, pull requests and manual dispatches run the three native builds. Jobs have read-only repository access. Artifacts expire after 14 days. Builds do not publish releases or alter the download site.
