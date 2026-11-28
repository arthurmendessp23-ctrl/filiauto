param(
    [ValidateSet('development','staging')]
    [string]$Environment = 'development',
    [ValidateSet('web','emulators','test')]
    [string]$Service = 'web'
)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $env:FILIAUTO_ENV = $Environment
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONUTF8 = '1'
    $env:XDG_CONFIG_HOME = Join-Path $env:TEMP 'filiauto-firebase-config'
    $port = 18089
    if ($Environment -eq 'staging') { $port = 28089 }
    $env:FIRESTORE_EMULATOR_HOST = "127.0.0.1:$port"
    $env:FIREBASE_AUTH_EMULATOR_HOST = "127.0.0.1:$($port + 1010)"
    $env:GOOGLE_CLOUD_PROJECT = "demo-filiauto-$Environment"
    $env:GCLOUD_PROJECT = $env:GOOGLE_CLOUD_PROJECT
    if ($Service -eq 'emulators') {
        & npx.cmd --yes firebase-tools@15.36.0 emulators:start --only auth,firestore --project $env:GOOGLE_CLOUD_PROJECT --config "firebase.$Environment.json"
    } elseif ($Service -eq 'test') {
        if ($Environment -ne 'development') { throw 'Os testes usam somente emuladores development.' }
        & .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    } else {
        & .\.venv\Scripts\python.exe -m server
    }
    if ($LASTEXITCODE -ne 0) { throw "Processo terminou com código $LASTEXITCODE." }
} finally { Pop-Location }
