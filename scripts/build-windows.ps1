# Compila o cliente V2. O Python ativo deve ter somente requirements-build.txt.
param(
    [string]$Config = "installer/config/experimental/cliente.json",
    [Parameter(Mandatory = $true)][string]$Ca
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($env:OS -ne "Windows_NT") { throw "Execute este script no Windows." }

python scripts/build-client.py --config $Config --ca $Ca
if ($LASTEXITCODE -ne 0) { throw "Falha na compilacao do cliente." }
