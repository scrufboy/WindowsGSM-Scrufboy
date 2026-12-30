# Executed exclusively by the canonical build after the signed runtime checks.
param([string]$Work,[string]$Digest)
$ErrorActionPreference='Stop'
$lib=Join-Path $root10 'sdk\10.0.405\Microsoft.NET.HostModel.dll'
$single=Join-Path $root10 'packs\Microsoft.NETCore.App.Host.win-x64\10.0.16\runtimes\win-x64\native\singlefilehost.exe'
if ((Get-FileHash -LiteralPath $lib).Hash -cne 'C256554A87168FB3E646ABFD736E7A576592A93C1DCD7CC2A1358C49B222B5DC' -or
    (Get-FileHash -LiteralPath $single).Hash -cne '78E79FE8C2F964F47D28063A30CCD4B0CB1CC9522D58774E8F478B556915B189'){
    throw 'Unexpected SDK packaging inputs'
}
$assembly=[Reflection.Assembly]::LoadFrom($lib)
if ($assembly.Location -ine $lib){throw 'Unexpected HostModel assembly'}
$tool=Join-Path $PSScriptRoot 'Package10.py'
Invoke-CheckedBuildStep $python @('-B',$tool,'prepare',$Work,$Digest)
$resource=Join-Path $Work 'owner.resources'
$hostInput=Join-Path $Work 'WindowsGSM.host'
$testInput=Join-Path $Work 'Verification.host'
[Microsoft.NET.HostModel.AppHost.HostWriter]::CreateAppHost($single,$hostInput,'WindowsGSM.dll',$true,$resource)
[Microsoft.NET.HostModel.AppHost.HostWriter]::CreateAppHost($single,$testInput,'Verification.dll',$false)
Invoke-CheckedBuildStep $python @('-B',$tool,'pack',$Work,$Digest)
$oldExtract=$env:DOTNET_BUNDLE_EXTRACT_BASE_DIR
try {
    $env:DOTNET_BUNDLE_EXTRACT_BASE_DIR=Join-Path $Work 'verify-extraction'
    $report=Invoke-CheckedBuildStep "$Work\test-bundle\Verification.exe" @()
    if(!($report -cmatch '^Verified self-contained Core, WPF and Windows Forms\.$') -or
       !($report -cmatch '^Windows Desktop fixtures on \.NET 10\.0\.16$') -or
       !($report -cmatch '^Passed 73 checks\.$')){throw 'Bundle verification failed'}
    'Bundled fixture passed all 73 checks under its own .NET 10.0.16 host.'
} finally {
    $env:DOTNET_BUNDLE_EXTRACT_BASE_DIR=$oldExtract
}
Invoke-CheckedBuildStep $python @('-B',$tool,'verify',$Work,$Digest)
