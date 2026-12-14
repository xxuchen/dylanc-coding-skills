[CmdletBinding()]
param(
    [ValidateSet('Global', 'Project')]
    [string]$Scope = 'Global',
    [string]$ProjectPath = (Get-Location).Path,
    [switch]$RemoveDispatcher,
    [string]$ProfilePath = $PROFILE.CurrentUserAllHosts,
    [string]$LocalAppData = $env:LOCALAPPDATA
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'speckit-ext-show CLI 卸载要求 PowerShell 7 或更高版本。'
}
if (-not $IsWindows) {
    throw '当前 CLI 卸载器面向 Windows PowerShell 7。'
}

if ($Scope -eq 'Global') {
    if ([string]::IsNullOrWhiteSpace($LocalAppData)) {
        throw '无法确定 LOCALAPPDATA。'
    }
    $targetRoot = Join-Path $LocalAppData 'DylanC\speckit-ext-show'
}
else {
    if (-not (Test-Path -LiteralPath $ProjectPath -PathType Container)) {
        throw "项目目录不存在：$ProjectPath"
    }
    $resolvedProject = (Resolve-Path -LiteralPath $ProjectPath -ErrorAction Stop).Path
    $targetRoot = Join-Path $resolvedProject '.specify\tools\speckit-ext-show'
}

if (Test-Path -LiteralPath $targetRoot) {
    Remove-Item -LiteralPath $targetRoot -Recurse -Force -ErrorAction Stop
    Write-Host "已卸载 $Scope CLI：$targetRoot"
}
else {
    Write-Host "未发现 $Scope CLI 安装目录：$targetRoot"
}

if ($RemoveDispatcher) {
    $startMarker = '# >>> speckit-ext-show >>>'
    $endMarker = '# <<< speckit-ext-show <<<'

    if (Test-Path -LiteralPath $ProfilePath -PathType Leaf) {
        $profileContent = [System.IO.File]::ReadAllText($ProfilePath, [System.Text.Encoding]::UTF8)
        $managedPattern = [regex]::Escape($startMarker) + '[\s\S]*?' + [regex]::Escape($endMarker) + '\s*'
        $updatedContent = [regex]::Replace($profileContent, $managedPattern, '')
        [System.IO.File]::WriteAllText($ProfilePath, $updatedContent, [System.Text.UTF8Encoding]::new($false))
    }

    $currentCommand = Get-Command speckit -ErrorAction SilentlyContinue
    if ($null -ne $currentCommand -and $currentCommand.CommandType -eq 'Function' -and $currentCommand.Definition -match 'speckit-ext-show') {
        Remove-Item Function:\speckit -ErrorAction SilentlyContinue
    }

    Write-Host '已移除 PowerShell Profile 中的 speckit 命令分发器。'
}
else {
    Write-Host 'Profile 分发器已保留。确认没有其他项目级或全局安装后，可使用 -RemoveDispatcher 一并移除。'
}
