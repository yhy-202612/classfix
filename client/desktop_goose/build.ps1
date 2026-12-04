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
$source = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -Filter '*.cs' -File | ForEach-Object { $_.FullName })
$app = Join-Path $dist 'EveTechGoose.exe'
$mod = Join-Path $dist 'EveTechGooseMod.dll'
$smoke = Join-Path $dist 'Smoke.exe'
# Build the host as x64: csc defaults to anycpu32bitpreferred for exe, which still runs as
# 32-bit on 64-bit Windows. A 32-bit host gets WOW64-redirected away from System32\osk.exe and
# cannot talk to the 64-bit TabTip/InputPane components. This is the root cause of the
# 1.8.3-1.8.4 touch keyboard failures.
& $csc /nologo /langversion:5 /optimize+ /platform:x64 /target:winexe "/out:$app" @refs @source
if ($LASTEXITCODE -ne 0) { throw 'Application build failed.' }
& $csc /nologo /langversion:5 /optimize+ /target:library "/out:$mod" @refs @source
if ($LASTEXITCODE -ne 0) { throw 'Desktop Goose Mod build failed.' }
& $csc /nologo /langversion:5 /optimize+ /platform:x64 /target:exe /main:ClassroomGoose.Smoke "/out:$smoke" @refs @source (Join-Path $PSScriptRoot 'tests\Smoke.cs')
if ($LASTEXITCODE -ne 0) { throw 'Smoke test build failed.' }
