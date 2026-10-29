# 설명: mca-maya-mcp 가상환경 재설치와 Windows Codex MCP 설정 갱신 도구입니다.
# 사용: Maya의 MCA Editor를 열고 해당 MCP 사용을 중지한 뒤 .\repair_mca_mcp.ps1 실행.
# 또는 같은 폴더의 reinstall_mca_mcp.cmd를 더블클릭합니다.
# 준비: 사용자 Documents\mca-maya-mcp 소스와 pyproject.toml, Python 3.10 이상, 설치 네트워크.
# 기존 환경의 기본 Python 또는 py -3로 새 .venv를 만들고 로컬 소스를 editable 설치합니다.
# 기존 .venv는 날짜가 붙은 백업으로 보존합니다. 설치 단계 실패 시 기존 환경을 복원합니다.
# 이후 MCP 검증 단계의 실패에는 환경 자동 복원이 적용되지 않습니다. 백업을 확인하세요.
# MCP 연결과 도구 목록을 검사합니다. MCA API 오류 결과는 경고만 표시하고 계속할 수 있습니다.
# 검증 후 사용자 .codex\config.toml의 mcp_servers.mca-maya 항목을 갱신합니다.
# 기존 설정은 날짜가 붙은 백업을 남깁니다. 완료 후 Windows Codex를 완전히 재시작하세요.
# WSL 설정은 별도입니다. 가상환경과 설정 파일을 변경하므로 단순 연결 재시도와 구분하세요.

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
