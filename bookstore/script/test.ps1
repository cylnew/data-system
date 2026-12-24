$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $pythonPath = Join-Path (Split-Path (Get-Location) -Parent) '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = 'python' }
    & $pythonPath -m pytest tests fe/test --cov=be --cov-branch --cov-report=term-missing --cov-report=json:reports/coverage.json --cov-report=html:reports/htmlcov --junitxml=reports/junit.xml @args
    $testResult = $LASTEXITCODE
} finally { Pop-Location }
exit $testResult
