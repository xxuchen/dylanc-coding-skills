[CmdletBinding()]
param(
    [ValidateSet('Global', 'Project')]
    [string]$Scope = 'Global',
    [string]$ProjectPath = (Get-Location).Path,
    [switch]$Force,
    [string]$ProfilePath = $PROFILE.CurrentUserAllHosts,
    [string]$LocalAppData = $env:LOCALAPPDATA
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'speckit-ext-show CLI 安装要求 PowerShell 7 或更高版本。'
}
if (-not $IsWindows) {
    throw '当前 CLI 安装器面向 Windows PowerShell 7。'
}

$sourceRoot = Split-Path -Parent $PSScriptRoot
$startMarker = '# >>> speckit-ext-show >>>'
$endMarker = '# <<< speckit-ext-show <<<'

if ($Scope -eq 'Global') {
    if ([string]::IsNullOrWhiteSpace($LocalAppData)) {
        throw '无法确定 LOCALAPPDATA，不能执行全局安装。'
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

$resolvedSource = [System.IO.Path]::GetFullPath($sourceRoot)
$resolvedTarget = [System.IO.Path]::GetFullPath($targetRoot)
if ($resolvedSource.TrimEnd('\') -eq $resolvedTarget.TrimEnd('\')) {
    throw '安装源目录与目标目录相同。请从仓库克隆目录执行安装。'
}

$existingCommand = Get-Command speckit -ErrorAction SilentlyContinue
if ($null -ne $existingCommand -and
    ($existingCommand.CommandType -ne 'Function' -or $existingCommand.Definition -notmatch 'speckit-ext-show')) {
    throw "检测到已有 speckit 命令（$($existingCommand.CommandType)）。为避免覆盖现有命令，安装已停止。"
}

if (Test-Path -LiteralPath $targetRoot) {
    if (-not $Force) {
        throw "目标目录已存在：$targetRoot。升级请增加 -Force；如需覆盖，请先检查现有文件。"
    }
    Remove-Item -LiteralPath $targetRoot -Recurse -Force -ErrorAction Stop
}

$targetParent = Split-Path -Parent $targetRoot
New-Item -ItemType Directory -Path $targetParent -Force -ErrorAction Stop | Out-Null
New-Item -ItemType Directory -Path $targetRoot -Force -ErrorAction Stop | Out-Null
Copy-Item -Path (Join-Path $sourceRoot '*') -Destination $targetRoot -Recurse -Force -ErrorAction Stop

$profileBlock = @'
# >>> speckit-ext-show >>>
function global:speckit {
    [CmdletBinding()]
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$SpeckitArgs
    )

    $cursor = (Get-Location).Path
    while (-not [string]::IsNullOrWhiteSpace($cursor)) {
        $projectScript = Join-Path $cursor '.specify\tools\speckit-ext-show\scripts\speckit-show.ps1'
        if (Test-Path -LiteralPath $projectScript -PathType Leaf) {
            & $projectScript @SpeckitArgs
            return
        }

        $parent = [System.IO.Directory]::GetParent($cursor)
        if ($null -eq $parent) {
            break
        }
        $cursor = $parent.FullName
    }

    $globalScript = Join-Path $env:LOCALAPPDATA 'DylanC\speckit-ext-show\scripts\speckit-show.ps1'
    if (Test-Path -LiteralPath $globalScript -PathType Leaf) {
        & $globalScript @SpeckitArgs
        return
    }

    throw 'speckit-ext-show CLI 未安装。请执行 install.ps1，或在已安装项目目录中运行。'
}
# <<< speckit-ext-show <<<
'@

$profileDirectory = Split-Path -Parent $ProfilePath
New-Item -ItemType Directory -Path $profileDirectory -Force -ErrorAction Stop | Out-Null
$profileContent = ''
if (Test-Path -LiteralPath $ProfilePath -PathType Leaf) {
    $profileContent = [System.IO.File]::ReadAllText($ProfilePath, [System.Text.Encoding]::UTF8)
}

$managedPattern = [regex]::Escape($startMarker) + '[\s\S]*?' + [regex]::Escape($endMarker)
if ($profileContent -match [regex]::Escape($startMarker)) {
    $replacement = [System.Text.RegularExpressions.MatchEvaluator]{ param($match) return $profileBlock.TrimEnd() }
    $profileContent = [regex]::Replace($profileContent, $managedPattern, $replacement)
}
else {
    if (-not [string]::IsNullOrWhiteSpace($profileContent)) {
        $profileContent = $profileContent.TrimEnd() + [Environment]::NewLine + [Environment]::NewLine
    }
    $profileContent += $profileBlock
}

[System.IO.File]::WriteAllText($ProfilePath, $profileContent + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))

Write-Host "speckit-ext-show CLI 安装完成（$Scope）。"
Write-Host "安装目录：$targetRoot"
Write-Host "PowerShell Profile：$ProfilePath"
Write-Host '请重新打开 PowerShell 7，或执行 . $PROFILE.CurrentUserAllHosts 后使用 speckit show。'
