# Gera o instalador experimental a partir de dist/GauchaControle.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($env:OS -ne "Windows_NT") { throw "Execute no Windows." }

$info = Get-Content -LiteralPath "dist/build-info.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($compiler) {
    $iscc = $compiler.Source
} else {
    $candidates = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Inno Setup 6 nao encontrado." }

& $iscc "/DAppEnv=$($info.ambiente)" "/DAppVersion=$($info.versao)" "installer\GauchaControleV2.iss"
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar instalador." }
$name = "GauchaControle2-Setup-$($info.versao)-$($info.ambiente)-experimental-x64.exe"
$setup = Join-Path $PWD "dist\installer\$name"
if (-not (Test-Path $setup)) { throw "Instalador ausente." }

$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLower()
Set-Content -LiteralPath "dist\installer\SHA256.txt" -Value "$hash  $name" -Encoding ascii
Copy-Item "dist\build-info.json" "dist\installer\build-info.json"
Copy-Item "dist\modulos-do-pacote.txt" "dist\installer\modulos-do-pacote.txt"
Write-Host "Instalador: $name"
Write-Host "SHA-256: $hash  (commit $($info.commit))"
