# hireframe one-step installer for Windows (beta: not yet tested on a Windows machine).
#
#   irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
#
# It finds Python 3.8+, downloads hireframe to %USERPROFILE%\hireframe (git clone,
# or the zip from GitHub), then runs `scripts\hireframe.py install`. Set
# $env:HIREFRAME_HOME first to use another folder. Your data is never sent anywhere.

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/joselblas/hireframe"
$ZipUrl = "https://codeload.github.com/joselblas/hireframe/zip/refs/heads/master"
$Dest = if ($env:HIREFRAME_HOME) { $env:HIREFRAME_HOME } else { Join-Path $HOME "hireframe" }

# 1. Python
$Py = $null
foreach ($c in @("py", "python", "python3")) {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd) {
    & $cmd.Source -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $Py = $cmd.Source; break }
  }
}
if (-not $Py) {
  Write-Host "hireframe needs Python 3.8 or later, and it was not found."
  Write-Host "Install it with:  winget install Python.Python.3.12   then open a new window and run this again."
  return
}

# 2. The hireframe files
if (Test-Path (Join-Path $Dest ".git")) {
  if (Get-Command git -ErrorAction SilentlyContinue) { Write-Host "Updating hireframe in $Dest"; git -C $Dest pull --ff-only --quiet }
} elseif ((Get-Command git -ErrorAction SilentlyContinue) -and -not (Test-Path $Dest)) {
  Write-Host "Downloading hireframe to $Dest"
  git clone --depth 1 --quiet $RepoUrl $Dest
} else {
  if ((Test-Path $Dest) -and -not (Test-Path (Join-Path $Dest "scripts\hireframe.py"))) {
    Write-Host "$Dest exists and is not hireframe. Set `$env:HIREFRAME_HOME to another folder and run this again."
    return
  }
  Write-Host "Downloading hireframe to $Dest (zip)"
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ("hireframe-" + [Guid]::NewGuid().ToString("N"))
  New-Item -ItemType Directory -Path $tmp | Out-Null
  $zip = Join-Path $tmp "hireframe.zip"
  Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
  Expand-Archive -Path $zip -DestinationPath $tmp -Force
  $root = Get-ChildItem $tmp -Directory | Select-Object -First 1
  New-Item -ItemType Directory -Path $Dest -Force | Out-Null
  Copy-Item -Path (Join-Path $root.FullName "*") -Destination $Dest -Recurse -Force
}

# 3. Everything else happens in Python
& $Py (Join-Path $Dest "scripts\hireframe.py") install
