param([string]$Python)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
if (-not $Python) { $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe" }

Push-Location $ProjectRoot
try {
    & $Python scripts\check_publication_safety.py
    if ($LASTEXITCODE -ne 0) { throw "Publication safety check failed with exit code $LASTEXITCODE" }
    & npm.cmd --prefix frontend run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed with exit code $LASTEXITCODE" }
    & $Python -m pytest
    if ($LASTEXITCODE -ne 0) { throw "Tests failed with exit code $LASTEXITCODE" }
    & $Python -m ruff check backend tests
    if ($LASTEXITCODE -ne 0) { throw "Lint failed with exit code $LASTEXITCODE" }
    & $Python scripts\create_icon.py
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed with exit code $LASTEXITCODE" }

    $Version = (& $Python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])").Trim()
    if (-not $Version) { throw "Could not read the HelioSlate version from pyproject.toml" }

    $DistRoot = Join-Path $ProjectRoot "dist"
    if (Test-Path $DistRoot) {
        Remove-Item -LiteralPath $DistRoot -Recurse -Force
    }
    New-Item -ItemType Directory -Path $DistRoot | Out-Null

    $FrozenApp = Join-Path $ProjectRoot "dist\HelioSlate"
    & $Python "scripts\freeze_windows.py" build_exe
    if ($LASTEXITCODE -ne 0) { throw "Application packaging failed with exit code $LASTEXITCODE" }

    $RuntimeCheck = Start-Process -FilePath (Join-Path $FrozenApp "HelioSlate.exe") -ArgumentList "--check-runtime" -WorkingDirectory $FrozenApp -WindowStyle Hidden -Wait -PassThru
    if ($RuntimeCheck.ExitCode -ne 0) { throw "The packaged TLS runtime failed its startup check. Rebuild with a compatible Windows Python installation." }

    Copy-Item LICENSE "dist\HelioSlate\LICENSE.txt" -Force
    Copy-Item README.md "dist\HelioSlate\README.md" -Force

    # Discard unused greenlet linker inputs that can contain upstream source paths.
    Get-ChildItem -LiteralPath (Join-Path $FrozenApp "lib\greenlet\platform") -Filter "*.obj" -File -ErrorAction SilentlyContinue |
        Remove-Item -Force
    & $Python scripts\check_package_privacy.py
    if ($LASTEXITCODE -ne 0) { throw "Package privacy check failed with exit code $LASTEXITCODE" }

    $PortableZip = Join-Path $ProjectRoot "dist\HelioSlate-Portable-$Version.zip"
    Compress-Archive -Path "dist\HelioSlate\*" -DestinationPath $PortableZip

    $InnoCandidates = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $InnoCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($Iscc) {
        & $Iscc "packaging\windows\HelioSlate.iss"
        if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed with exit code $LASTEXITCODE" }
    } else {
        Write-Warning "Inno Setup is unavailable; portable build created without installer."
    }
}
finally {
    Pop-Location
}
