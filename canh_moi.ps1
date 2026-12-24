# Chay: powershell -ExecutionPolicy Bypass -File canh_moi.ps1
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m tu_sua.chay canh
.\.venv\Scripts\python.exe -m tu_sua.cham_canh_moi
Write-Host "XONG. Dang mo trang cham..."
Start-Process tu_sua\cham_canh_moi.html
