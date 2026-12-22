# Installs an Android 16 emulator (first run only), starts it, and installs the test build of Sarkari Naukri.
$tools = "C:\Users\ABDURR~1\android-tools"
$env:JAVA_HOME = "$tools\jdk-17.0.21.1+2"
$env:ANDROID_HOME = "$tools\sdk"
$env:ANDROID_SDK_ROOT = "$tools\sdk"
$env:ANDROID_AVD_HOME = "$tools\avd"
$android = "$tools\sdk\cmdline-tools\latest\bin\android.exe"
$img = "system-images;android-36;google_apis_playstore;x86_64"
$log = Join-Path $PSScriptRoot "emulator.log"
"=== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File $log -Encoding utf8
function Write-Log($text) { "$text" | Out-File $log -Append -Encoding utf8; Write-Host $text }

$parts = @(@("emulator", "$tools\sdk\emulator\emulator.exe"), @($img, "$tools\sdk\system-images\android-36\google_apis_playstore\x86_64\system.img"))
foreach ($p in $parts) {
    for ($try = 1; $try -le 3 -and -not (Test-Path $p[1]); $try++) {
        Write-Log "Installing $($p[0]) (try $try)..."
        & $android --sdk="$tools\sdk" sdk install $p[0] 2>&1 | ForEach-Object { Write-Log $_ }
    }
    if (-not (Test-Path $p[1])) { Write-Log "FAILED to install $($p[0])"; exit 1 }
}
New-Item -ItemType Directory -Force $env:ANDROID_AVD_HOME | Out-Null
if (-not (Test-Path "$env:ANDROID_AVD_HOME\phone.avd")) {
    Write-Log "Creating test phone..."
    "no" | & "$tools\sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd -n phone -k $img -d pixel_7 2>&1 | ForEach-Object { Write-Log $_ }
}
Write-Log "Hardware acceleration check:"
& "$tools\sdk\emulator\emulator.exe" -accel-check 2>&1 | ForEach-Object { Write-Log $_ }
Write-Log "Starting emulator..."
Start-Process "$tools\sdk\emulator\emulator.exe" -ArgumentList "-avd phone -no-snapshot-save -no-boot-anim"
$adb = "$tools\sdk\platform-tools\adb.exe"
& $adb wait-for-device
do { Start-Sleep 3; $boot = (& $adb shell getprop sys.boot_completed 2>$null) } while ("$boot".Trim() -ne "1")
Write-Log "Booted. Installing app..."
& $adb install -r (Join-Path $PSScriptRoot "app\build\outputs\apk\debug\app-debug.apk") 2>&1 | ForEach-Object { Write-Log $_ }
Write-Log "READY"
