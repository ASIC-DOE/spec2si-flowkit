<#
.SYNOPSIS
  Open the artifact browser for this checkout or a sibling repository.

.EXAMPLE
  .\browse.ps1
.EXAMPLE
  .\browse.ps1 --list
.EXAMPLE
  .\browse.ps1 tsmc28 --status
#>

# Leave arguments in $args so Python handles flags such as --list and --status.
$launch = Join-Path $PSScriptRoot 'browse\launch.py'
if (-not (Test-Path -LiteralPath $launch -PathType Leaf)) {
    Write-Error "browse: implementation not found at $launch"
    exit 2
}

$python = Get-Command python.exe, py.exe -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
if (-not $python) {
    Write-Error "browse: no Python on PATH (looked for python.exe and py.exe)"
    exit 2
}

$checkoutAliases = @{
    aiml = 'tsmc65'
    aiml_asic = 'tsmc65'
    onr = 'tsmc28'
    onr_adft_asic = 'tsmc28'
    xt011_asic = 'xt011'
}
if ($args.Count -gt 0 -and $checkoutAliases.ContainsKey($args[0])) {
    $args[0] = $checkoutAliases[$args[0]]
}

& $python.Source $launch @args
exit $LASTEXITCODE
