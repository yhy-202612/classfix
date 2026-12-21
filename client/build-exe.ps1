param(
    [string]$Python = (Join-Path $PSScriptRoot '.venv\Scripts\python.exe'),
    [string]$Destination = (Join-Path $PSScriptRoot 'dist'),
    [string]$BuildDirectory = (Join-Path $PSScriptRoot 'build'),
    [string]$FFprobeBundle = '',
    [string]$DesktopGooseFolder = ''
)

$ErrorActionPreference = 'Stop'
$Python = (Get-Command $Python).Source
$Destination = [IO.Path]::GetFullPath($Destination)
$BuildDirectory = [IO.Path]::GetFullPath($BuildDirectory)
New-Item -ItemType Directory -Force -Path $BuildDirectory,$Destination | Out-Null
if (Test-Path -LiteralPath (Join-Path $Destination 'EveTech')) {
    throw 'EveTech already exists in the destination. Choose a fresh destination for the new build.'
}
if ($DesktopGooseFolder) {
    & (Join-Path $PSScriptRoot 'desktop_goose\build.ps1') -DesktopGooseFolder $DesktopGooseFolder
}
$icon = Join-Path $BuildDirectory 'EveTech.ico'
& $Python (Join-Path $PSScriptRoot 'tools\build_icon.py') $icon
if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }

& $Python (Join-Path $PSScriptRoot 'tools\build_dsp.py')
if ($LASTEXITCODE -ne 0) { throw 'Audio DSP build failed. Install x64 MinGW-w64 g++.' }

$versionFile = Join-Path $BuildDirectory 'version_info.txt'
& $Python (Join-Path $PSScriptRoot 'tools\make_version_info.py') $versionFile
if ($LASTEXITCODE -ne 0) { throw 'Version info generation failed.' }

# comtypes creates its gen package on the first client import in a fresh environment.
& $Python -c "import comtypes.client, comtypes.gen"
if ($LASTEXITCODE -ne 0) { throw 'comtypes initialization failed.' }

& $Python -m PyInstaller --noconfirm --onedir --windowed --noupx --name EveTech --icon $icon --version-file $versionFile `
    --paths $PSScriptRoot --distpath $Destination --workpath $BuildDirectory --specpath $BuildDirectory `
    --hidden-import _cffi_backend --hidden-import comtypes.gen --hidden-import comtypes.client.dynamic `
    --hidden-import pythoncom --hidden-import win32com.client --hidden-import win32timezone `
    --collect-data pywv2 --hidden-import pywv2 --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtWebChannel `
    (Join-Path $PSScriptRoot 'main.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
$output = Join-Path $Destination 'EveTech'
$licenses = Join-Path $output 'licenses'
New-Item -ItemType Directory -Path $licenses | Out-Null
Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'licenses') -Filter '*.txt' -File | Copy-Item -Destination $licenses
$examples = Join-Path $output 'examples'
New-Item -ItemType Directory -Path $examples | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'examples\index.html'),(Join-Path $PSScriptRoot 'examples\controls.html'),(Join-Path $PSScriptRoot 'examples\sweep.html'),(Join-Path $PSScriptRoot 'examples\LICENSES.txt') -Destination $examples
$assets = Join-Path $output 'assets'
New-Item -ItemType Directory -Force -Path $assets | Out-Null
Copy-Item -Path (Join-Path $PSScriptRoot 'assets\*') -Destination $assets -Recurse
$wallpapers = Join-Path $output 'wallpapers'
New-Item -ItemType Directory -Path $wallpapers | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\wallpapers\aurora-sky') -Destination $wallpapers -Recurse
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\wallpapers\eso') -Destination $wallpapers -Recurse
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\wallpapers\lively') -Destination $wallpapers -Recurse
$gooseHelper = Join-Path $PSScriptRoot 'desktop_goose\dist\EveTechGoose.exe'
if (Test-Path -LiteralPath $gooseHelper -PathType Leaf) {
    $toolDirectory = Join-Path $output 'tools'
    New-Item -ItemType Directory -Force -Path $toolDirectory | Out-Null
    Copy-Item -LiteralPath $gooseHelper -Destination $toolDirectory
    $gooseMod = Join-Path $PSScriptRoot 'desktop_goose\dist\EveTechGooseMod.dll'
    if (Test-Path -LiteralPath $gooseMod -PathType Leaf) {
        Copy-Item -LiteralPath $gooseMod -Destination $toolDirectory
    }
}
if ($FFprobeBundle) {
    $FFprobeBundle = [IO.Path]::GetFullPath($FFprobeBundle)
    $ffprobe = Get-ChildItem -LiteralPath $FFprobeBundle -Recurse -File -Filter 'ffprobe.exe' | Select-Object -First 1
    if (-not $ffprobe) { throw 'FFprobeBundle does not contain ffprobe.exe.' }
    $toolDirectory = Join-Path $output 'tools'
    New-Item -ItemType Directory -Force -Path $toolDirectory | Out-Null
    Copy-Item -LiteralPath $ffprobe.FullName -Destination $toolDirectory
    Get-ChildItem -LiteralPath $ffprobe.DirectoryName -File -Filter '*.dll' | Copy-Item -Destination $toolDirectory
    $license = Get-ChildItem -LiteralPath $FFprobeBundle -Recurse -File -Filter 'LICENSE.txt' | Select-Object -First 1
    if ($license) {
        Copy-Item -LiteralPath $license.FullName -Destination (Join-Path $toolDirectory 'FFmpeg-LICENSE.txt')
    }
    else {
        Write-Warning ('No LICENSE.txt found under {0}. Copy the FFmpeg licence text to tools\FFmpeg-LICENSE.txt before distributing this build.' -f $FFprobeBundle)
    }
}

& $Python (Join-Path $PSScriptRoot 'tools\bundle_components.py') $output
if ($LASTEXITCODE -ne 0) { throw 'Component verification failed.' }
& $Python (Join-Path $PSScriptRoot 'tools\write_package_meta.py') $output
if ($LASTEXITCODE -ne 0) { throw 'Package metadata failed.' }
# comtypes creates its gen package on the first client import in a fresh environment.
& $Python -c "import comtypes.client, comtypes.gen"
if ($LASTEXITCODE -ne 0) { throw 'comtypes initialization failed.' }

& $Python -m PyInstaller --noconfirm --onefile --console --noupx --name EveTechGooseSetup --icon $icon `
    --version-file $versionFile --paths $PSScriptRoot --distpath $Destination --workpath $BuildDirectory `
    --specpath $BuildDirectory (Join-Path $PSScriptRoot 'goose_setup.py')
if ($LASTEXITCODE -ne 0) { throw 'Desktop Goose downloader build failed.' }
# The Explorer action always starts this console executable, never the Qt process.
& $Python -m PyInstaller --noconfirm --onefile --console --noupx --name PowerPointTrace --icon $icon --version-file $versionFile `
    --paths $PSScriptRoot --distpath $Destination --workpath $BuildDirectory --specpath $BuildDirectory `
    --hidden-import comtypes.gen --hidden-import comtypes.client.dynamic --hidden-import pythoncom `
    --hidden-import win32com.client --hidden-import win32timezone --exclude-module PySide6 `
    (Join-Path $PSScriptRoot 'ppt_trace.py')
if ($LASTEXITCODE -ne 0) { throw 'PowerPointTrace build failed.' }
$traceTools = Join-Path $output 'tools'
New-Item -ItemType Directory -Force -Path $traceTools | Out-Null
Copy-Item -LiteralPath (Join-Path $Destination 'PowerPointTrace.exe') -Destination $traceTools
Write-Output (Join-Path $Destination 'PowerPointTrace.exe')
Write-Output (Join-Path $Destination 'EveTech\EveTech.exe')
Write-Output (Join-Path $Destination 'EveTechGooseSetup.exe')
