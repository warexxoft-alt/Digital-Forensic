# Windows: only Administrators and SYSTEM may read, copy, move or change the application.
# Run in an elevated PowerShell:  .\scripts\harden.ps1 -App C:\dfir_academy
param([Parameter(Mandatory)][string]$App)
if (-not (Test-Path (Join-Path $App "app.py"))) { throw "Not the application folder: $App" }
icacls $App /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F"
icacls "$App\*" /reset /T
Write-Host "Done. Run the app from an administrator or SYSTEM service."
