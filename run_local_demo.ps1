$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RepoRoot "SWE307_Backend\SWE307_Backend"
$VenvPython = Join-Path (Split-Path -Parent $RepoRoot) ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    $LocalVenv = Join-Path $BackendDir ".venv\Scripts\python.exe"
    if (Test-Path $LocalVenv) {
        $VenvPython = $LocalVenv
    } else {
        $VenvPython = "python"
    }
}

$env:SECRET_KEY = if ($env:SECRET_KEY) { $env:SECRET_KEY } else { "swe307-local-demo-key-not-production" }
$env:DEBUG = "true"
$env:USE_SQLITE = "true"
$env:ACADEMIC_CALENDAR_FILE = "core/academic_calendar.demo.json"

Push-Location $BackendDir
try {
    & $VenvPython manage.py migrate --noinput
    & $VenvPython manage.py seed_data
    Write-Host ""
    Write-Host "Starting Smart Course Registration & Advising Assistant at http://127.0.0.1:8000/" -ForegroundColor Green
    Write-Host "Demo Student 1: student1@istinye.edu.tr / DemoStudent2026!" -ForegroundColor Cyan
    Write-Host "Demo Student 2: student2@istinye.edu.tr / DemoStudent2026!" -ForegroundColor Cyan
    Write-Host "Demo Advisor  : selim.arslan@istinye.edu.tr / DemoAdvisor2026!" -ForegroundColor Cyan
    Write-Host ""
    & $VenvPython manage.py runserver 127.0.0.1:8000 --noreload
} finally {
    Pop-Location
}
