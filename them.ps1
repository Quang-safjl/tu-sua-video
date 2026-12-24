# Chay: powershell -ExecutionPolicy Bypass -File them.ps1
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m tu_sua.chay them
Write-Host "XONG"
