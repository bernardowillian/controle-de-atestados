# Instala, testa, reinstala e desinstala em silêncio. SOMENTE no runner descartável do CI.
param(
    [Parameter(Mandatory = $true)][string]$TestPython,
    [Parameter(Mandatory = $true)][string]$Certificates
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($env:GITHUB_ACTIONS -ne "true") { throw "Este teste altera o perfil: somente no CI." }

$setup = (Get-ChildItem "dist\installer\*.exe" | Select-Object -First 1).FullName
$root = Join-Path $env:RUNNER_TEMP ("gaucha-" + [guid]::NewGuid().ToString())
$target = Join-Path $root "Aplicativo com espaços e acentuação"
New-Item -ItemType Directory -Path $root -Force | Out-Null

function Run-Checked($file, $arguments) {
    $p = Start-Process -FilePath $file -ArgumentList $arguments -PassThru
    if (-not $p.WaitForExit(180000)) { Stop-Process -Id $p.Id -Force; throw "Tempo excedido: $file" }
    if ($p.ExitCode -ne 0) { throw "Falha ($($p.ExitCode)): $file" }
}

# Sentinelas: dados da versão 1 e ajuste técnico da versão 2 devem sobreviver.
$v1Data = Join-Path $env:LOCALAPPDATA "SSTControl\Producao\dados"
$v2Data = Join-Path $env:LOCALAPPDATA "GauchaControle\V2\homologacao\logs"
New-Item -ItemType Directory -Path $v1Data, $v2Data -Force | Out-Null
$sentinels = @((Join-Path $v1Data "controle.db"), (Join-Path $v2Data "preservar.txt"))
foreach ($s in $sentinels) { Set-Content -LiteralPath $s -Value "ficticio" }

# Versão 1 simulada no registro: a instalação silenciosa não pode desinstalá-la.
$v1Key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{4F08A76E-6775-4A5B-9EE4-25EA34AB1E52}_is1"
$trace = Join-Path $root "v1-desinstalada.txt"
New-Item -Path $v1Key -Force | Out-Null
Set-ItemProperty -Path $v1Key -Name UninstallString -Value "cmd.exe /c echo x > `"$trace`""

$silent = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", ('/DIR="' + $target + '"'), "/TASKS=")
try {
    Run-Checked $setup ($silent + ('/LOG="' + (Join-Path $root "setup.log") + '"'))
    if (-not (Select-String -LiteralPath (Join-Path $root "setup.log") -Pattern "1\.x detectada" -Quiet)) {
        throw "Versao 1 nao detectada."
    }
    if (Test-Path $trace) { throw "Instalacao silenciosa desinstalou a versao 1." }
    $exe = Join-Path $target "GauchaControle.exe"
    & $TestPython scripts/smoke-client.py $exe (Join-Path $target "config\cliente.json") $Certificates
    if ($LASTEXITCODE -ne 0) { throw "Autoteste do aplicativo instalado falhou." }
    Run-Checked $setup $silent
    $uninstaller = Get-ChildItem -LiteralPath $target -Filter "unins*.exe" | Select-Object -First 1
    if (-not $uninstaller) { throw "Desinstalador ausente." }
    Run-Checked $uninstaller.FullName @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
    Start-Sleep -Seconds 5
    if (Test-Path $exe) { throw "Desinstalacao incompleta." }
    foreach ($s in $sentinels) { if (-not (Test-Path $s)) { throw "Dado local removido: $s" } }
    if (-not (Test-Path $v1Key)) { throw "Registro da versao 1 alterado." }
    Write-Host "Instalacao, autoteste, reinstalacao e desinstalacao aprovados."
} finally {
    Remove-Item -Path $v1Key -Recurse -Force -ErrorAction SilentlyContinue
}
