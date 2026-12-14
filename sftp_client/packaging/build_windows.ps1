# ==============================================================================
# OneSmarter Secure SFTP Desktop Client — Windows .EXE & Multi-OS Release Builder
# ==============================================================================
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ClientDir = Split-Path -Parent $ScriptDir
$RepoRoot  = Split-Path -Parent $ClientDir
$ReleaseDir = Join-Path $ClientDir "dist_releases"
$BuildWork  = Join-Path $ClientDir "_build_tmp"

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
if (Test-Path $BuildWork) { Remove-Item -Recurse -Force $BuildWork }
New-Item -ItemType Directory -Force -Path $BuildWork | Out-Null

Push-Location $RepoRoot
try {
    Write-Host "[1/4] Compiling standalone Windows executable via PyInstaller..." -ForegroundColor Cyan
    $IcoPath = Join-Path $ScriptDir "onesmarter.ico"
    $PngPath = Join-Path $ScriptDir "onesmarter.png"
    pyinstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name "OneSmarter-SFTP-Client" `
        --icon $IcoPath `
        --add-data "$IcoPath;." `
        --add-data "$PngPath;." `
        --collect-all customtkinter `
        --hidden-import keyring.backends.Windows `
        --distpath $ReleaseDir `
        --workpath (Join-Path $BuildWork "work") `
        --specpath $BuildWork `
        (Join-Path $ClientDir "run_client.py")

    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed with exit code $LASTEXITCODE" }

    Write-Host "[2/4] Packaging macOS & Linux cross-platform distributions + build scripts..." -ForegroundColor Cyan
    python -c "
import os, json, hashlib, tarfile, zipfile

repo = r'$RepoRoot'
client = r'$ClientDir'
rel = r'$ReleaseDir'
pkg = os.path.join(client, 'packaging')

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()

def add_client_tree(tar):
    for root, dirs, files in os.walk(client):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', 'dist_releases', '_build_tmp', '.pytest_cache')]
        for fn in files:
            if fn.endswith(('.pyc', '.pyo')):
                continue
            full = os.path.join(root, fn)
            arc = os.path.join('OneSmarter-SFTP-Client', os.path.relpath(full, repo))
            tar.add(full, arcname=arc)

# macOS tarball
mac_tar = os.path.join(rel, 'OneSmarter-SFTP-Client-macOS.tar.gz')
with tarfile.open(mac_tar, 'w:gz') as tf:
    add_client_tree(tf)

# Linux tarball
lin_tar = os.path.join(rel, 'OneSmarter-SFTP-Client-Linux.tar.gz')
with tarfile.open(lin_tar, 'w:gz') as tf:
    add_client_tree(tf)

exe_path = os.path.join(rel, 'OneSmarter-SFTP-Client.exe')
artifacts = {
    'version': '1.0.0',
    'company': 'OneSmarter',
    'website': 'https://www.onesmarter.com/',
    'platforms': {
        'windows': {
            'os_label': 'Windows 10 / 11 (64-bit)',
            'filename': 'OneSmarter-SFTP-Client.exe',
            'package_type': 'Standalone Native Executable (.exe)',
            'size_bytes': os.path.getsize(exe_path),
            'sha256': sha256_file(exe_path),
            'launch_hint': 'Double-click OneSmarter-SFTP-Client.exe to launch immediately.'
        },
        'macos': {
            'os_label': 'macOS (Apple Silicon & Intel)',
            'filename': 'OneSmarter-SFTP-Client-macOS.tar.gz',
            'package_type': 'macOS App Bundle Source + Build Script (.tar.gz)',
            'size_bytes': os.path.getsize(mac_tar),
            'sha256': sha256_file(mac_tar),
            'launch_hint': 'Extract tarball and run ./sftp_client/packaging/build_macos.sh (or python3 -m sftp_client).'
        },
        'linux': {
            'os_label': 'Linux (Ubuntu / Debian / RHEL)',
            'filename': 'OneSmarter-SFTP-Client-Linux.tar.gz',
            'package_type': 'Linux Tarball + Binary Build Script (.tar.gz)',
            'size_bytes': os.path.getsize(lin_tar),
            'sha256': sha256_file(lin_tar),
            'launch_hint': 'Extract tarball and run ./sftp_client/packaging/build_linux.sh (or python3 -m sftp_client).'
        }
    }
}
manifest_path = os.path.join(rel, 'manifest.json')
with open(manifest_path, 'w', encoding='utf-8') as mf:
    json.dump(artifacts, mf, indent=2)
print('MANIFEST_WRITTEN:', manifest_path)
"
}
finally {
    Pop-Location
    if (Test-Path $BuildWork) { Remove-Item -Recurse -Force $BuildWork }
}

Write-Host "[4/4] Release artifacts ready inside: $ReleaseDir" -ForegroundColor Green
Get-ChildItem $ReleaseDir | Format-Table Name, Length
