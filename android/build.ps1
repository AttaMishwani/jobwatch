# Installs what the Android build needs (first run only) and builds the Sarkari Naukri app.
# Output also goes to build.log next to this file.
param([string]$Task = "assembleRelease")
$ErrorActionPreference = "Continue"
$tools = "C:\Users\ABDURR~1\android-tools"
$env:JAVA_HOME = "$tools\jdk-17.0.21.1+2"
$env:ANDROID_HOME = "$tools\sdk"
$env:ANDROID_SDK_ROOT = "$tools\sdk"
$env:Path = "$env:JAVA_HOME\bin;$tools\gradle-9.9.4\bin;$tools\sdk\platform-tools;$env:Path"
$log = Join-Path $PSScriptRoot "build.log"
Set-Location $PSScriptRoot
"=== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') task $Task" | Out-File $log -Encoding utf8

function Write-Log($text) { $text | Tee-Object -FilePath $log -Append }

$android = "$tools\sdk\cmdline-tools\latest\bin\android.exe"
if (-not (Test-Path "$tools\sdk\platforms\android-36")) {
    Write-Log "Installing Android platform 36, build tools and platform tools..."
    & $android --sdk="$tools\sdk" sdk install "platforms;android-36" "platform-tools" 2>&1 | ForEach-Object { Write-Log "$_" }
}
"sdk.dir=$($tools -replace '\\','/')/sdk" | Out-File (Join-Path $PSScriptRoot "local.properties") -Encoding ascii

Write-Log "Building ($Task)..."
& gradle.bat --no-daemon --console=plain ($Task -split " ") 2>&1 | ForEach-Object { Write-Log "$_" }
Write-Log "EXIT $LASTEXITCODE"
