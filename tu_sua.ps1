# Chay: powershell -ExecutionPolicy Bypass -File tu_sua.ps1
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path .venv)) { python -m venv .venv }
& $py -m pip install -q -r requirements.txt
if (-not (Test-Path tu_sua\giong\vi_VN-vais1000-medium.onnx)) {
  New-Item -ItemType Directory -Force tu_sua\giong | Out-Null
  & $py -m piper.download_voices --download-dir tu_sua\giong vi_VN-vais1000-medium
}
Write-Host "1/2. Thu bo cham tren 20 video hom qua"
& $py -m tu_sua.chay thu
Write-Host "2/2. Chay day chuyen tu sua"
& $py -m tu_sua.chay chay
Write-Host "XONG"
