$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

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

    $FrozenApp = Join-Path $ProjectRoot "dist\HelioSlate"
    if (Test-Path $FrozenApp) {
        Remove-Item -LiteralPath $FrozenApp -Recurse -Force
    }
    & $Python "scripts\freeze_windows.py" build_exe
    if ($LASTEXITCODE -ne 0) { throw "Application packaging failed with exit code $LASTEXITCODE" }

    Copy-Item LICENSE "dist\HelioSlate\LICENSE.txt" -Force
    Copy-Item README.md "dist\HelioSlate\README.md" -Force

    $PortableZip = Join-Path $ProjectRoot "dist\HelioSlate-Portable.zip"
    if (Test-Path $PortableZip) {
        Remove-Item -LiteralPath $PortableZip -Force
    }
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
