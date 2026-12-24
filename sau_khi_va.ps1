# Chay: powershell -ExecutionPolicy Bypass -File sau_khi_va.ps1
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m tu_sua.chay va
.\.venv\Scripts\python.exe -m tu_sua.cham_canh_moi va
Write-Host "XONG. Dang mo trang cham..."
Start-Process tu_sua\cham_sau_khi_va.html
