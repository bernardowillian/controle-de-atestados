$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if ($env:OS -ne "Windows_NT") { throw "Execute este script no Windows." }

$icon = "app/assets/GauchaControle.ico"
if (-not (Test-Path -LiteralPath $icon -PathType Leaf)) { throw "Icone ausente: adicione app/assets/GauchaControle.ico antes de compilar." }

python -m PyInstaller --noconfirm --clean --onedir --windowed --name GauchaControle --icon $icon --add-data "app/assets/GauchaControle.ico:app/assets" --collect-all customtkinter --collect-data reportlab --collect-data certifi --exclude-module app.backend --exclude-module fastapi --exclude-module uvicorn main.py
if ($LASTEXITCODE -ne 0) { throw "Falha no PyInstaller." }

$exe = Join-Path $PWD "dist\GauchaControle\GauchaControle.exe"
if (-not (Test-Path $exe)) { throw "Executavel ausente." }

$marker = Join-Path ([System.IO.Path]::GetTempPath()) ("gaucha-smoke-" + [guid]::NewGuid().ToString() + ".txt")
$process = Start-Process -FilePath $exe -ArgumentList @("--self-test", ('"' + $marker + '"')) -PassThru
if (-not $process.WaitForExit(120000)) {
    Stop-Process -Id $process.Id -Force
    throw "Autoteste do executavel excedeu o limite."
}
try {
    if (-not (Test-Path $marker)) { throw "Executavel nao gerou resultado do autoteste." }
    $result = Get-Content -LiteralPath $marker -Raw -Encoding UTF8
    Write-Host $result
    if ($process.ExitCode -ne 0 -or $result.Trim() -ne "OK") { throw "Autoteste do executavel falhou." }
} finally {
    Remove-Item -LiteralPath $marker -ErrorAction SilentlyContinue
}

Copy-Item "docs\WINDOWS.md" "dist\GauchaControle\LEIA-ME.md"
Write-Host "Pacote compilado e autoteste aprovado."
