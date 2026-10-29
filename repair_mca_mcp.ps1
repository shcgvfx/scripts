$ErrorActionPreference = 'Stop'
$repo = Join-Path $env:USERPROFILE 'Documents\mca-maya-mcp'
$venv = Join-Path $repo '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path (Join-Path $repo 'pyproject.toml'))) { throw "Installation source missing: $repo" }
# Keep the checkout and user changes; replace only the installed environment.
$stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
$backup = "$venv.backup-$stamp"
$hadEnvironment = Test-Path $venv
$basePython = $null
if (Test-Path $python) {
    $candidate = & $python -c "import sys; print(sys._base_executable)"
    if ($LASTEXITCODE -eq 0 -and (Test-Path $candidate)) { $basePython = $candidate }
}
try {
    if ($hadEnvironment) { Move-Item $venv $backup }
    if ($basePython) {
        & $basePython -m venv $venv
    } else {
        & py -3 -m venv $venv
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment.' }
    & $python -c "import sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.10+ required.' }
    & $python -m pip install --no-cache-dir -e $repo
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
} catch {
    if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
    if ($hadEnvironment -and (Test-Path $backup)) { Move-Item $backup $venv }
    throw
}

# Verify the actual stdio handshake, tool discovery and live MCA API.
$check = @'
import asyncio
import sys
from datetime import timedelta
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable, args=['-m', 'mca_maya_mcp'])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            expected = {'capture_maya_viewport', 'capture_maya_outliner', 'read_mca_output'}
            if not expected <= names:
                raise RuntimeError('Missing tools: ' + repr(expected - names))
            print('PASS: MCP handshake and all three tools')
            result = await session.call_tool('read_mca_output', {'max_lines': 1})
            if result.isError:
                print('MCA API unavailable:', result.content)
                print('Open MCA Editor inside Maya and retry this script.')
            else:
                print('PASS: live Maya / MCA Editor API')

asyncio.run(main())
'@
$check | & $python -
if ($LASTEXITCODE -ne 0) { throw 'MCP verification failed; configuration was not changed.' }

$config = Join-Path $env:USERPROFILE '.codex\config.toml'
$text = if (Test-Path $config) { [IO.File]::ReadAllText($config) } else { '' }
$section = "[mcp_servers.mca-maya]`ncommand = '$python'`nargs = [`"-m`", `"mca_maya_mcp`"]`nstartup_timeout_sec = 30`n"
$pattern = '(?ms)^\[mcp_servers\.mca-maya\][^\r\n]*\r?\n.*?(?=^\[|\z)'
if ([regex]::IsMatch($text, $pattern)) {
    $text = [regex]::Replace($text, $pattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $section + "`n" })
} else {
    $text = $text.TrimEnd() + "`n`n" + $section
}
if (Test-Path $config) { Copy-Item $config ($config + '.backup-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff')) }
[IO.Directory]::CreateDirectory((Split-Path $config)) | Out-Null
[IO.File]::WriteAllText($config, $text, [Text.UTF8Encoding]::new($false))
Write-Host 'PASS: fresh installation and Windows Codex configuration.'
if ($hadEnvironment) { Write-Host "Previous environment preserved at: $backup" }
Write-Host 'Fully restart Codex and select Windows execution for Maya MCP. The WSL configuration is separate.'
