$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'TenerifeWindows'
$modelName = 'sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8'
$destination = Join-Path $root $modelName
$url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$modelName.tar.bz2"
$expectedHash = '1495e91b59d7fc53ddca91f3431758ec99f8fa253fdb0e1e851be0f72b14b0f9'
$required = @('encoder.int8.onnx', 'decoder.int8.onnx', 'joiner.int8.onnx', 'tokens.txt')
New-Item -ItemType Directory -Force -Path $root | Out-Null
if ((Test-Path $destination) -and (@($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $destination $_) -PathType Leaf) }).Count -eq 0)) {
    Write-Host 'The required model files already exist. No download is needed.'
    exit 0
}
if (Test-Path $destination) { throw "An incomplete model directory exists at $destination. Rename or delete it before retrying." }
$stage = Join-Path $root ('.download-' + [Guid]::NewGuid().ToString('N'))
$archive = Join-Path $stage 'model.tar.bz2'
try {
    New-Item -ItemType Directory -Path $stage | Out-Null
    Write-Host 'Downloading the Parakeet model (approximately 465 MiB). This may take several minutes...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive
    Write-Host 'Verifying SHA-256...'
    $actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { throw 'Downloaded model failed SHA-256 verification. Nothing was installed.' }
    Write-Host 'Extracting verified model...'
    & tar.exe -xjf $archive -C $stage
    if ($LASTEXITCODE -ne 0) { throw 'Model extraction failed. Windows tar.exe must support bzip2.' }
    $extracted = Join-Path $stage $modelName
    foreach ($file in $required) {
        if (-not (Test-Path -LiteralPath (Join-Path $extracted $file) -PathType Leaf)) { throw "Model archive is missing $file." }
    }
    Move-Item -LiteralPath $extracted -Destination $destination
    Write-Host 'Model installed. Run Start.bat.'
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
