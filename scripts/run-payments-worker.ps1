# Run the Windows worker checkout interactively, using its persistent Chrome profile.
[CmdletBinding()]
param(
    [string[]]$Provider,
    [switch]$Headed,
    [switch]$ListProviders,
    [string]$RunnerWorkRoot = 'C:\actions-runner\_work\payments',
    [string]$PythonPath = (Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python\Python311\python.exe')
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

if (-not (Test-Path -LiteralPath $RunnerWorkRoot -PathType Container)) {
    throw "Runner work root not found at '$RunnerWorkRoot'. Set -RunnerWorkRoot to the profile base directory used by the Windows workflow."
}
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "Python not found at '$PythonPath'. Set -PythonPath to the python.exe used by the Windows workflow."
}

$RunnerWorkRoot = (Resolve-Path -LiteralPath $RunnerWorkRoot).ProviderPath
$PythonPath = (Resolve-Path -LiteralPath $PythonPath).ProviderPath
$workspace = Join-Path $RunnerWorkRoot 'payments'
$checkout = Join-Path $workspace 'payments'
$browserCheckout = Join-Path $workspace 'browser'

if (-not (Test-Path -LiteralPath (Join-Path $checkout 'payments\__main__.py') -PathType Leaf)) {
    throw "Payments checkout not found at '$checkout'. Check -RunnerWorkRoot."
}
if (-not (Test-Path -LiteralPath (Join-Path $browserCheckout 'browser\__init__.py') -PathType Leaf)) {
    throw "Browser checkout not found at '$browserCheckout'. Check -RunnerWorkRoot."
}

$headless = (-not $Headed.IsPresent).ToString().ToLowerInvariant()
$paymentsArgs = @(
    '-X', 'utf8', '-u', '-m', 'payments', '-v',
    '--headless', $headless,
    '--persistent-profile-dir', $RunnerWorkRoot
)
if ($Provider) {
    $paymentsArgs += @('--provider', ($Provider -join ','))
}
if ($ListProviders) {
    $paymentsArgs += '--list-providers'
}

Write-Host "Python  $PythonPath"
Write-Host "Chrome profile  $(Join-Path $RunnerWorkRoot 'myprofile')"

$previousPythonPath = $env:PYTHONPATH
$previousPythonUtf8 = $env:PYTHONUTF8
Push-Location -LiteralPath $checkout
try {
    $env:PYTHONPATH = $browserCheckout
    $env:PYTHONUTF8 = '1'
    & $PythonPath @paymentsArgs
    $paymentsExitCode = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:PYTHONUTF8 = $previousPythonUtf8
    Pop-Location
}
exit $paymentsExitCode
