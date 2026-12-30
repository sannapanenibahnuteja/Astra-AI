param([string]$Python = "$PSScriptRoot\..\venv\Scripts\python.exe", [string]$ReleaseDir = 'dist/release-0.12.0', [switch]$Archive, [switch]$HighAccuracySpeech)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path "$PSScriptRoot\..").Path
Push-Location "$projectRoot\frontend"
try {
    # Audit the lockfile before installing packages or executing dependency scripts.
    if (!(Test-Path -LiteralPath 'package-lock.json')) { throw 'Frontend package-lock.json missing; cannot audit a reproducible build.' }
    Write-Host 'Checking frontend dependency security...'
    & npm.cmd audit --package-lock-only --include=dev --include=optional --include=peer --audit-level=low
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Audit did not pass. Attempting compatible lockfile-only security updates (no lifecycle scripts, no force).'
        & npm.cmd audit fix --package-lock-only --ignore-scripts --include=dev --include=optional --include=peer --audit-level=low
        # A fix may return nonzero if issues remain. A fresh audit is authoritative.
        & npm.cmd audit --package-lock-only --include=dev --include=optional --include=peer --audit-level=low
        if ($LASTEXITCODE -ne 0) { throw 'Frontend audit still fails or registry unavailable. Share the npm audit output; no packaging attempted.' }
    }
    & npm.cmd ci --include=dev --include=optional --include=peer
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    & npm.cmd audit --include=dev --include=optional --include=peer --audit-level=low
    if ($LASTEXITCODE -ne 0) { throw 'Post-install frontend audit failed. No frontend compilation or packaging attempted.' }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
} finally { Pop-Location }
Push-Location $projectRoot
try {
    & $Python -m pip install -r desktop/requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Desktop dependency installation failed.' }
    & $Python -m unittest discover -s tests -p 'test_*.py'
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & $Python scripts/download-speech-model.py
    if ($LASTEXITCODE -ne 0) { throw 'Speech model download failed.' }
    if ($HighAccuracySpeech) {
        & $Python scripts/download-large-speech-model.py
        if ($LASTEXITCODE -ne 0) { throw 'Higher-capacity speech model download failed.' }
    }
    & $Python scripts/download-speaker-model.py
    if ($LASTEXITCODE -ne 0) { throw 'Speaker model download failed.' }
    & $Python scripts/download-local-intelligence.py
    if ($LASTEXITCODE -ne 0) { throw 'Offline intelligence model setup or inference failed.' }
    & $Python -m PyInstaller --noconfirm --distpath $ReleaseDir desktop/Bob.spec
    if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
    if ($Archive) { & $Python scripts/package-release.py --release-dir $ReleaseDir }
    else { & $Python scripts/package-release.py --release-dir $ReleaseDir --folder-only }
    if ($LASTEXITCODE -ne 0) { throw 'Release archive failed.' }
    Get-FileHash -LiteralPath (Join-Path $ReleaseDir 'Bob/Bob.exe') -Algorithm SHA256 | Format-List
} finally { Pop-Location }
