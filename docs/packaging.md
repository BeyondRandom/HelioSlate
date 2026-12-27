# Packaging

The React application is built to `frontend/dist` and bundled into a cx_Freeze
directory distribution. `HelioSlate.exe` starts the loopback API, opens the
browser, and owns the tray icon.

`scripts/build_windows.ps1` creates:

- `dist/HelioSlate/HelioSlate.exe`;
- `dist/HelioSlate-Portable-<version>.zip`;
- `dist/HelioSlate-Setup-<version>.exe` when `ISCC.exe` is available.

The packaged application does not require Python or Node on the target machine.

Before creating the archive and installer, the build runs the frozen executable
with `--check-runtime`. It initializes both client and server TLS contexts and
exits without opening the dashboard or starting collection. A failure stops
packaging. To select another Windows Python environment with the project's
build and test dependencies installed, pass `-Python` with the full path to
its `python.exe` when running `scripts/build_windows.ps1`.

The build uses relative paths in frozen Python modules and a generic build
host name. Before either download is created, `scripts/check_package_privacy.py`
inspects the packaged files, including modules inside `lib/library.zip`. It
rejects local profile paths, the build computer name, common credential
patterns and files such as local settings, databases, logs and private keys.
The bundled public CA certificates must match the installed certifi bundle.

## Upgrades

Installer releases retain the same Inno Setup application ID. Launching a newer
`HelioSlate-Setup-<version>.exe` detects the existing installation, reuses its directory,
closes files held by the running application through Windows Restart Manager,
removes stale bundled runtime files, and updates in place. Mutable configuration,
credentials, logs, and history live under `%LOCALAPPDATA%\HelioSlate` and are not
inside the installation directory, so normal upgrades preserve them.

The setup program also terminates every `HelioSlate.exe` process tree before file
replacement. Closing a browser tab does not stop collection: the desktop process
remains intentionally available in the Windows notification area, where its
tooltip shows current solar, home, and export power. The tray menu provides
**Open Dashboard** and **Exit**; Exit shuts down the local API before ending.
