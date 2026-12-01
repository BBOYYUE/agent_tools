param()

$ErrorActionPreference = "Stop"
$Root = (& git rev-parse --show-toplevel).Trim()
if ($LASTEXITCODE -ne 0) {
    throw "Run this installer from the Agent Tools repository."
}
Set-Location $Root

$Python = $null
$PythonArgs = @()
foreach ($Candidate in @("python3", "python")) {
    $Command = Get-Command $Candidate -ErrorAction SilentlyContinue
    if ($null -eq $Command -or [System.IO.Path]::GetExtension($Command.Source) -ne ".exe") {
        continue
    }
    & $Command.Source -B -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $Python = $Command.Source
        break
    }
}
if ($null -eq $Python) {
    $Py = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $Py) {
        & $Py.Source -3 -B -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $Python = $Py.Source
            $PythonArgs = @("-3")
        }
    }
}

if ($null -eq $Python) {
    $Runtime = Join-Path $HOME ".local/share/agent-tools"
    $Python = Join-Path $Runtime "bin/python3.12.exe"
    if (-not (Test-Path $Python -PathType Leaf)) {
        $UvCommand = Get-Command uv -ErrorAction SilentlyContinue
        $Uv = if ($null -ne $UvCommand) { $UvCommand.Source } else { Join-Path $Runtime "bin/uv.exe" }
        if (-not (Test-Path $Uv -PathType Leaf)) {
            $Installer = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), "ps1")
            try {
                Invoke-WebRequest "https://astral.sh/uv/install.ps1" -OutFile $Installer
                $env:UV_INSTALL_DIR = Join-Path $Runtime "bin"
                $env:UV_NO_MODIFY_PATH = "1"
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Installer
                if ($LASTEXITCODE -ne 0) {
                    throw "uv installation failed."
                }
            }
            finally {
                Remove-Item $Installer -Force -ErrorAction SilentlyContinue
            }
        }
        $env:UV_PYTHON_BIN_DIR = Join-Path $Runtime "bin"
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $Runtime "python"
        & $Uv --no-config python install 3.12
        if ($LASTEXITCODE -ne 0) {
            throw "Python 3.12 installation failed."
        }
    }
    $PythonArgs = @()
}

& $Python @PythonArgs -B -m agent_tools bootstrap
exit $LASTEXITCODE
