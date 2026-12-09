# Creates the CareLink Play Store upload key in a private folder OUTSIDE the repo.
#
# Run once from PowerShell:
#   powershell -ExecutionPolicy Bypass -File C:\CareLink-Repo\apps\patient_app\tool\create_upload_key.ps1
#
# It makes:  <your user folder>\CareLink-Keys\
#              carelink-upload.jks   the signing key
#              key.properties        passwords Gradle reads when building
#              README.txt            what to back up
# Only your Windows account can open that folder. Nothing is written to the repo.

$ErrorActionPreference = 'Stop'

$folder   = Join-Path $env:USERPROFILE 'CareLink-Keys'
$keystore = Join-Path $folder 'carelink-upload.jks'
$props    = Join-Path $folder 'key.properties'
$alias    = 'upload'

if (Test-Path $keystore) {
    Write-Host "A CareLink upload key already exists at $keystore" -ForegroundColor Yellow
    Write-Host 'Nothing was changed. Never replace it once the app is on Google Play.'
    exit 1
}

# 1. Find keytool (comes with Java / Android Studio).
$candidates = @()
if ($env:JAVA_HOME) { $candidates += (Join-Path $env:JAVA_HOME 'bin\keytool.exe') }
$candidates += 'C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe'
$candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Android Studio\jbr\bin\keytool.exe')
$onPath = Get-Command keytool -ErrorAction SilentlyContinue
if ($onPath) { $candidates += $onPath.Source }
$keytool = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $keytool) {
    $javaLine = (flutter doctor -v 2>$null) | Select-String 'Java binary at:' | Select-Object -First 1
    if ($javaLine) {
        $java = ($javaLine.ToString() -replace '.*Java binary at:\s*', '').Trim()
        $guess = Join-Path (Split-Path $java) 'keytool.exe'
        if (Test-Path $guess) { $keytool = $guess }
    }
}
if (-not $keytool) {
    Write-Host 'Could not find keytool.exe. Install Android Studio, or set JAVA_HOME, then run this again.' -ForegroundColor Red
    exit 1
}
Write-Host "Using keytool: $keytool"

# 2. Private folder: only the current Windows user can access it.
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$me = "$env:USERDOMAIN\$env:USERNAME"
icacls $folder /inheritance:r /grant:r "${me}:(OI)(CI)F" | Out-Null

# 3. Strong random password (letters and digits only, so no escaping problems).
$chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$password = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })

# 4. Create the key (valid for about 27 years).
& $keytool -genkeypair -v `
    -keystore $keystore -storetype PKCS12 `
    -alias $alias -keyalg RSA -keysize 2048 -validity 10000 `
    -storepass $password -keypass $password `
    -dname 'CN=CareLink, OU=Mobile, O=CareLink Team, L=Islamabad, C=PK'
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $keystore)) {
    Write-Host 'keytool failed. Nothing was saved.' -ForegroundColor Red
    exit 1
}

# 5. key.properties for Gradle (forward slashes: Java properties treat \ as escape).
@(
    "storePassword=$password"
    "keyPassword=$password"
    "keyAlias=$alias"
    "storeFile=$($keystore.Replace('\', '/'))"
) | Set-Content -Path $props -Encoding ASCII

@(
    'CareLink upload key'
    '==================='
    'BACK UP THIS WHOLE FOLDER (for example to a private USB drive or a private cloud folder).'
    'If carelink-upload.jks or key.properties is lost, you must ask Google Play support to reset'
    'the upload key before you can publish updates.'
    ''
    'Never commit these files, never send them in chat or email, never put them in the repo.'
) | Set-Content -Path (Join-Path $folder 'README.txt') -Encoding ASCII

# 6. Fingerprints (public, safe to copy into Google Cloud / Facebook settings).
Write-Host ''
Write-Host 'Upload key fingerprints (these are public, safe to share):' -ForegroundColor Cyan
& $keytool -list -v -keystore $keystore -alias $alias -storepass $password |
    Select-String 'SHA1:|SHA256:'

Write-Host ''
Write-Host "Done. Key saved in $folder" -ForegroundColor Green
Write-Host 'Back up that folder now. Then build with: flutter build appbundle --release'
