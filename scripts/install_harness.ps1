#Requires -Version 5.1
# 仅为已初始化的 Harness desktop 档案添加本地、零依赖插件。无需重装其他 bundle。
[CmdletBinding()]
param(
    [string]$Executable = (Join-Path $PSScriptRoot "Agent-Usage\agent-usage.exe"),
    [string]$Plugin = (Join-Path $PSScriptRoot "dsh-agent-usage"),
    [string]$DshHome = $(if ($env:DSH_HOME) { $env:DSH_HOME } else { Join-Path $HOME ".dsh" }),
    [string]$BackupRoot = (Join-Path $PSScriptRoot "backups")
)
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$id = "dsh-agent-usage"
$profileDir = (Resolve-Path -LiteralPath (Join-Path $DshHome "profiles\desktop")).ProviderPath
$pkg = (Resolve-Path -LiteralPath $Plugin).ProviderPath.TrimEnd('\')
$exe = (Resolve-Path -LiteralPath $Executable).ProviderPath
if ($exe -notmatch '^[a-zA-Z]:\\.*\\agent-usage\.exe$' -or !(Test-Path -LiteralPath (Join-Path (Split-Path $exe) "_internal") -PathType Container)) { throw 'Select the Windows Agent Usage program.' }
if ($pkg -notmatch '^[a-zA-Z]:\\' -or $pkg -match "['#`r`n]") { throw 'Choose a local plugin directory without YAML escape characters.' }
$manifest = [IO.File]::ReadAllText((Join-Path $pkg 'package.json')) | ConvertFrom-Json
if ($manifest.name -ne $id -or $manifest.dependencies -or $manifest.scripts) { throw 'Expected the prebuilt, dependency-free dsh-agent-usage plugin.' }
foreach ($file in @('host.js','client.js','cordis.patch.yml','locale\zh.json','locale\en.json','icon.svg')) {
    if (!(Test-Path -LiteralPath (Join-Path $pkg $file) -PathType Leaf)) { throw "Incomplete package. Missing $file" }
}
$version = & $exe --version
if ($LASTEXITCODE -or !$version -or $version -notmatch '^1\.(?:[4-9]|\d{2,})\.') { throw 'Agent Usage 1.4 or a newer 1.x version is required.' }

$packageFile = Join-Path $profileDir "package.json"
$nodeDir = Join-Path $profileDir "node_modules"
$link = Join-Path $nodeDir $id
$pointer = Join-Path $DshHome "$id.json"
$target = "link:" + $pkg.Replace('\','/')
$original = [IO.File]::ReadAllText($packageFile)
$doc = $original | ConvertFrom-Json
$bundles = @($doc.dsh.profile.bundles)
if (!$doc.dependencies -or !$bundles.Count -or !$bundles[0]) {throw 'Unexpected Harness profile. Start the desktop app once first.'}
if (Test-Path -LiteralPath $pointer) {
    $binding = [IO.File]::ReadAllText($pointer) | ConvertFrom-Json
    if ($binding.executable -ne $exe) { throw 'An existing plugin binding uses a different executable. Back it up before changing it.' }
}
if ($doc.dependencies.$id -or $bundles -contains $id -or (Test-Path -LiteralPath $link)) {
    if ($doc.dependencies.$id -eq $target -and $bundles -contains $id -and (Test-Path -LiteralPath $pointer) -and
        (Test-Path -LiteralPath $link) -and (Get-Item -LiteralPath $link -Force).Target -contains $pkg) {
        Write-Output 'Agent Usage is already registered.'
        return
    }
    throw 'A different or incomplete registration already exists. No profile files changed.'
}
if ((Test-Path -LiteralPath $nodeDir) -and ((Get-Item -LiteralPath $nodeDir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'The profile node_modules is a redirect. Use the Harness plugin manager.'
}
$doc.dependencies | Add-Member -MemberType NoteProperty -Name $id -Value $target
$doc.dsh.profile.bundles = @($bundles + $id)
$writes = [ordered]@{}
if (!(Test-Path -LiteralPath $pointer)) { $writes[$pointer] = (@{executable=$exe} | ConvertTo-Json) + "`n" }

# 仅改 pnpm 9 格式中根 importer 的本地 link 记录，保留其他依赖、锁定版本和完整性字段。
# 主锁文件和已安装模块的锁均有可能存在。遇到未知格式停止，不执行全量 pnpm install。
foreach ($relative in @("pnpm-lock.yaml","node_modules\.pnpm\lock.yaml")) {
    $path = Join-Path $profileDir $relative
    if (!(Test-Path -LiteralPath $path)) { continue }
    $raw = [IO.File]::ReadAllText($path)
    $pattern = '(?m)^importers:\r?\n(?:\r?\n)*  \.:\r?\n    dependencies:\r?\n'
    $match = [regex]::Match($raw, $pattern)
    if ($raw -notmatch "^lockfileVersion: '9\.0'" -or !$match.Success -or $raw.Contains($id)) {
        throw 'Unsupported pnpm lock or existing entry. No lock file changed.'
    }
    $lf = if ($raw.Contains("`r`n")) {"`r`n"} else {"`n"}
    $row = "      ${id}:${lf}        specifier: '$target'${lf}        version: '$target'${lf}"
    $writes[$path] = $raw.Insert($match.Index + $match.Length, $row)
}
# package.json 最后替换，确保宿主看到新条目时已可解析模块。
$writes[$packageFile] = ($doc | ConvertTo-Json -Depth 90) + "`n"
$backup = Join-Path $BackupRoot ("harness-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
$hashes = @{}
foreach ($path in $writes.Keys) {
    if (Test-Path -LiteralPath $path) {
        $hashes[$path] = (Get-FileHash -LiteralPath $path).Hash
        Copy-Item -LiteralPath $path -Destination (Join-Path $backup (Split-Path $path -Leaf)) -ErrorAction Stop
    }
}
if ([IO.File]::ReadAllText($packageFile) -cne $original) { throw 'Profile changed during setup. Run again.' }

# 在同一目录原子替换，回滚时仍需确认文件未被别的程序改动。
function Write-HarnessConfig([string]$path, [string]$content) {
    $staged = $path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    [IO.File]::WriteAllText($staged, $content, $utf8)
    if (Test-Path -LiteralPath $path) { [IO.File]::Replace($staged, $path, [NullString]::Value) }
    else { [IO.File]::Move($staged, $path) }
}
$updated = @()
$linked = $false
try {
    if (!(Test-Path -LiteralPath $nodeDir)) { New-Item -ItemType Directory -Path $nodeDir | Out-Null }
    New-Item -ItemType Junction -Path $link -Target $pkg -ErrorAction Stop | Out-Null
    $linked = $true
    foreach ($path in $writes.Keys) {
        if ($hashes.ContainsKey($path)) {
            if ($hashes[$path] -ne (Get-FileHash -LiteralPath $path).Hash) { throw 'Profile changed during setup.' }
        } elseif (Test-Path -LiteralPath $path) { throw 'Binding was created by another process.' }
        Write-HarnessConfig $path $writes[$path]
        $updated += $path
    }
    $saved = [IO.File]::ReadAllText($packageFile) | ConvertFrom-Json
    if ($saved.dependencies.$id -ne $target -or @($saved.dsh.profile.bundles).Count -ne $bundles.Count+1 -or
        !(Test-Path -LiteralPath (Join-Path $link 'client.js'))) {throw 'Registration verification failed.'}
} catch {
    [array]::Reverse($updated)
    foreach ($path in $updated) {
        if ([IO.File]::ReadAllText($path) -cne $writes[$path]) { continue }
        if ($hashes.ContainsKey($path)) { Copy-Item -LiteralPath (Join-Path $backup (Split-Path $path -Leaf)) -Destination $path -Force }
        else { Remove-Item -LiteralPath $path -Force }
    }
    # 仅移除本次创建的联接本身，不递归处理插件目录。
    if ($linked -and (Get-Item -LiteralPath $link -Force).Target -contains $pkg) { [IO.Directory]::Delete($link, $false) }
    throw
}
Write-Output "Registered Agent Usage $($manifest.version). Profile backup: $backup"
Write-Output 'Restart DeepSeek Harness after your current task finishes to load the new panel.'
