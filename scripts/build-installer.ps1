$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($env:OS -ne "Windows_NT") { throw "Execute no Windows." }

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

& $iscc "installer\GauchaControle.iss"
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar instalador." }
$setup = Join-Path $PWD "dist\installer\GauchaControle-Setup-1.0.0-rc12-x64.exe"
if (-not (Test-Path $setup)) { throw "Instalador ausente." }

# This integration test is intended for the disposable CI runner only.
if ($env:GITHUB_ACTIONS -eq "true") {
    $root = Join-Path $env:RUNNER_TEMP ("gaucha-installer-" + [guid]::NewGuid().ToString())
    $target = Join-Path $root "app"
    $marker = Join-Path $root "self-test.txt"
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $data = Join-Path $env:LOCALAPPDATA "SSTControl\Desenvolvimento\dados"
    New-Item -ItemType Directory -Path $data -Force | Out-Null
    $sentinel = Join-Path $data ("ci-preservacao-" + [guid]::NewGuid().ToString() + ".txt")
    Set-Content -LiteralPath $sentinel -Value "ficticio" -Encoding UTF8
    function Run-Checked($file, $arguments) {
        $p = Start-Process -FilePath $file -ArgumentList $arguments -PassThru
        if (-not $p.WaitForExit(120000)) {
            Stop-Process -Id $p.Id -Force
            throw "Tempo limite excedido: $file"
        }
        if ($p.ExitCode -ne 0) { throw "Falha ($($p.ExitCode)): $file" }
    }
    try {
        Run-Checked $setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", ('/DIR="' + $target + '"'), "/TASKS=")
        $exe = Join-Path $target "GauchaControle.exe"
        if (-not (Test-Path $exe)) { throw "Executavel instalado ausente." }
        Run-Checked $exe @("--self-test", ('"' + $marker + '"'))
        if ((Get-Content -LiteralPath $marker -Raw -Encoding UTF8).Trim() -ne "OK") { throw "Autoteste instalado falhou." }
        # Reinstall in place and confirm the data folder is not touched.
        Run-Checked $setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", ('/DIR="' + $target + '"'), "/TASKS=")
        if (-not (Test-Path $sentinel)) { throw "Atualizacao removeu dados." }
        $uninstaller = Get-ChildItem -LiteralPath $target -Filter "unins*.exe" | Select-Object -First 1
        if (-not $uninstaller) { throw "Desinstalador ausente." }
        Run-Checked $uninstaller.FullName @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
        if (Test-Path $exe) { throw "Desinstalacao incompleta." }
        if (-not (Test-Path $sentinel)) { throw "Desinstalacao removeu dados." }
        Write-Host "Instalacao, autoteste, reinstalacao e desinstalacao aprovados."
    } finally {
        Remove-Item -LiteralPath $sentinel -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}
$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLower()
Set-Content -LiteralPath (Join-Path $PWD "dist\installer\SHA256.txt") -Value "$hash  $(Split-Path $setup -Leaf)" -Encoding ascii
Write-Host "Instalador gerado: $setup"
