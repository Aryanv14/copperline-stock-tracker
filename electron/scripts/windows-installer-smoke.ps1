$ErrorActionPreference = 'Stop'

$installer = Get-ChildItem -Path 'release' -Filter '*Setup*.exe' | Select-Object -First 1
if (-not $installer) { throw 'The Copperline NSIS installer was not produced.' }

$installDir = Join-Path $env:RUNNER_TEMP 'CopperlineInstallerSmoke'
if (Test-Path $installDir) { Remove-Item -Path $installDir -Recurse -Force }

$install = Start-Process -FilePath $installer.FullName -ArgumentList @('/S', "/D=$installDir") -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "The Copperline installer exited with code $($install.ExitCode)." }

$app = Join-Path $installDir 'Copperline.exe'
if (-not (Test-Path $app)) { throw "The installed Copperline application was not found at $app." }

$env:COPPERLINE_SMOKE_EXE = $app
npm run smoke:packaged
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
