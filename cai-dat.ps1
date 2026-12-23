# Cài CutOnce cho người dùng hiện tại. Không cần quyền quản trị, không cần có sẵn Python hay FFmpeg.
# Gỡ: xoá thư mục %LOCALAPPDATA%\CutOnce và biểu tượng CutOnce trên màn hình. Video đã làm nằm ở thư mục Videos\CutOnce, không bị xoá theo.
param([switch]$KhongMo)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$UvUrl = 'https://github.com/astral-sh/uv/releases/download/0.11.32/uv-x86_64-pc-windows-msvc.zip'
$UvSha = 'acfde570451cfdb8689fa159a138ee805ba4e241c466432750302c86254b0984'
$App = Join-Path $env:LOCALAPPDATA 'CutOnce\app'
$Uv = Join-Path $App 'uv\uv.exe'
$Moi = Join-Path $App 'py'
$Py = Join-Path $Moi 'Scripts\python.exe'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $App 'python'

function Chay([string]$Viec, [scriptblock]$Lenh) {
    Write-Host "`n== $Viec" -ForegroundColor Green
    & $Lenh
    if ($LASTEXITCODE) { throw "Không làm được bước: $Viec" }
}

try {
    if (-not (Test-Path (Join-Path $PSScriptRoot 'pyproject.toml'))) { throw 'Hãy giải nén cả thư mục CutOnce ra trước, rồi mở cai-dat.bat trong đó.' }
    New-Item -ItemType Directory -Force $App | Out-Null
    if (-not (Test-Path $Uv)) {
        Write-Host '== Tải uv, công cụ cài Python (khoảng 20 MB)' -ForegroundColor Green
        $Zip = Join-Path $App 'uv.zip'
        Invoke-WebRequest $UvUrl -OutFile $Zip -UseBasicParsing
        if ((Get-FileHash $Zip -Algorithm SHA256).Hash -ne $UvSha) { Remove-Item $Zip; throw 'Tệp uv tải về không đúng mã kiểm nên đã bỏ. Thử lại sau.' }
        Expand-Archive $Zip (Join-Path $App 'uv') -Force
        Remove-Item $Zip
    }
    if (-not (Test-Path $Py)) { Chay 'Cài Python riêng cho CutOnce' { & $Uv venv --python 3.12 --managed-python $Moi } }
    Chay 'Cài CutOnce và phần nghe lời nói' { & $Uv pip install --python $Py --reinstall-package cutonce "cutonce[loi] @ $(([Uri]$PSScriptRoot).AbsoluteUri)" }
    if (-not (Test-Path (Join-Path $env:SystemRoot 'System32\msvcp140.dll'))) {
        Write-Host "`nMáy thiếu Visual C++ Runtime của Microsoft. Cài từ https://aka.ms/vs/17/release/vc_redist.x64.exe rồi mở CutOnce." -ForegroundColor Yellow
    }
    if (-not (Test-Path (Join-Path $env:LOCALAPPDATA 'CutOnce\ffmpeg\ffprobe.exe')) -and -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
        Chay 'Tải FFmpeg' { & $Py -m cutonce ffmpeg }
    }
    $Tat = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'CutOnce.lnk'))
    $Tat.TargetPath = Join-Path $Moi 'Scripts\pythonw.exe'
    $Tat.Arguments = '-m cutonce nha --tu-tat'
    $Tat.WorkingDirectory = $env:USERPROFILE
    $Tat.Description = 'CutOnce'
    $Tat.Save()
    Write-Host "`nXONG. Từ giờ bấm đúp biểu tượng CutOnce trên màn hình. Xoá thư mục cài này cũng được." -ForegroundColor Green
    if (-not $KhongMo) { Start-Process $Tat.TargetPath $Tat.Arguments }
} catch {
    Write-Host "`nLỖI: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Chạy lại cai-dat.bat là làm tiếp từ bước dang dở.'
    exit 1
}
