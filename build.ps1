# Runs the tests, then builds one Rattib.exe.
#   .\build.ps1                                  uses .venv, build\ and dist\ in this folder
#   .\build.ps1 -Env D:\env -Out D:\build        puts the environment and the output elsewhere
param(
    [string]$Env = "$PSScriptRoot\.venv",
    [string]$Out = $PSScriptRoot
)
$ErrorActionPreference = 'Stop'
$python = "$Env\Scripts\python.exe"

function Invoke-Step([string[]]$Arguments) {
    & $python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed: python $Arguments" }
}

if (-not (Test-Path $python)) {
    python -m venv $Env
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the environment' }
}
Invoke-Step @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-r', "$PSScriptRoot\requirements.txt", 'pyinstaller==6.22.3')

Push-Location $PSScriptRoot
try {
    Invoke-Step @('-m', 'unittest', 'discover', '-s', 'tests')
    $options = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--name', 'Rattib',
        '--workpath', "$Out\build", '--distpath', "$Out\dist", '--specpath', "$Out\build",
        '--exclude-module', 'PySide6.QtNetwork', '--exclude-module', 'tkinter')
    $icon = "$PSScriptRoot\assets\icon.ico"
    if (Test-Path $icon) { $options += @('--icon', $icon, '--add-data', "$icon;assets") }
    Invoke-Step ($options + "$PSScriptRoot\rattib.py")
}
finally { Pop-Location }
Get-Item "$Out\dist\Rattib.exe" | Select-Object FullName, Length
