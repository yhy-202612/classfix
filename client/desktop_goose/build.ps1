param([Parameter(Mandatory=$true)][string]$DesktopGooseFolder)

$ErrorActionPreference = 'Stop'
$gooseFolder = (Resolve-Path $DesktopGooseFolder).Path
$gooseApi = Join-Path $gooseFolder 'GooseModdingAPI.dll'
if ((Get-FileHash -LiteralPath $gooseApi -Algorithm SHA256).Hash -ne 'EFA31DF7AB1394092395365805F913DD023CDCD21796603F133641524FB9AD79') {
    throw 'Choose the original Desktop Goose v0.31 directory.'
}

$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $framework 'csc.exe'
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) {
    throw 'The Windows x64 .NET Framework 4 compiler was not found.'
}
$wpf = Join-Path $framework 'WPF'
$dist = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$refs = @('System.dll', 'System.Core.dll', 'System.Drawing.dll', 'System.Windows.Forms.dll', 'System.Net.Http.dll', 'System.Web.Extensions.dll', 'System.Security.dll')
$refs = @($refs | ForEach-Object { '/r:' + (Join-Path $framework $_) })
$refs += @('UIAutomationClient.dll', 'UIAutomationTypes.dll', 'WindowsBase.dll') | ForEach-Object { '/r:' + (Join-Path $wpf $_) }
$refs += '/r:' + $gooseApi
# System.Speech lives in the GAC on current .NET Framework 4 installs.
$speech = Join-Path $framework 'System.Speech.dll'
if (-not (Test-Path -LiteralPath $speech -PathType Leaf)) {
    $speech = Get-ChildItem -LiteralPath (Join-Path $env:WINDIR 'Microsoft.NET\assembly\GAC_MSIL\System.Speech') -Recurse -Filter 'System.Speech.dll' -File -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
}
if (-not $speech) { throw 'System.Speech.dll was not found; install the .NET Framework 4 speech component.' }
$refs += '/r:' + $speech
$resources = @()
foreach ($asset in @('nest-back.png', 'nest-front.png', 'santa-hat.png')) {
    $file = Join-Path $PSScriptRoot ('assets\' + $asset)
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw ('Missing desktop goose asset: ' + $asset) }
    $resources += '/resource:' + $file
}
$source = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -Filter '*.cs' -File | ForEach-Object { $_.FullName })
$app = Join-Path $dist 'EveTechGoose.exe'
$mod = Join-Path $dist 'EveTechGooseMod.dll'
$smoke = Join-Path $dist 'Smoke.exe'
# Keep the TabTip helper native x64. The mod also runs inside the 32-bit stock host.
& $csc /nologo /langversion:5 /optimize+ /platform:x64 /target:winexe "/out:$app" @refs @resources @source
if ($LASTEXITCODE -ne 0) { throw 'Application build failed.' }
& $csc /nologo /langversion:5 /optimize+ /target:library "/out:$mod" @refs @resources @source
if ($LASTEXITCODE -ne 0) { throw 'Desktop Goose Mod build failed.' }
& $csc /nologo /langversion:5 /optimize+ /platform:x64 /target:exe /main:ClassroomGoose.Smoke "/out:$smoke" @refs @resources @source (Join-Path $PSScriptRoot 'tests\Smoke.cs')
if ($LASTEXITCODE -ne 0) { throw 'Smoke test build failed.' }
