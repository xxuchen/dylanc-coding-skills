[CmdletBinding()]
param(
    [Parameter(Position = 0, ValueFromRemainingArguments = $true)]
    [string[]]$Arguments
)

$ErrorActionPreference = 'Stop'
$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $scriptDirectory 'Show.Core.ps1')

function Write-SpeckitUsage {
    Write-Output @'
speckit-ext-show v1.0.0

用法：
  speckit show
  speckit show spec
  speckit show bug
  speckit show html [--no-open] [--output-dir <目录>]

说明：
  show       显示全部需求和有实际修复记录的 Bug
  spec       只显示需求
  bug        只显示有实际修复记录的 Bug
  html       生成完整 HTML 清单并默认使用浏览器打开

HTML 默认目录：
  .specify/reports/speckit-ext-show/

项目配置：
  .specify/speckit-ext-show.json
  { "reportDirectory": "docs/reports/speckit-ext-show" }
'@
}

try {
    if ($null -eq $Arguments -or $Arguments.Count -eq 0 -or $Arguments[0] -in @('help', '--help', '-h')) {
        Write-SpeckitUsage
        return
    }

    if ($Arguments[0] -ne 'show') {
        throw "不支持的命令：$($Arguments[0])。请使用 speckit show。"
    }

    $mode = 'all'
    $optionIndex = 1
    if ($Arguments.Count -gt 1 -and -not $Arguments[1].StartsWith('--')) {
        $mode = $Arguments[1].ToLowerInvariant()
        $optionIndex = 2
    }

    if ($mode -notin @('all', 'spec', 'bug', 'html')) {
        throw "不支持的查询类型：$mode。可选值：spec、bug、html。"
    }

    $noOpen = $false
    $outputDirectory = $null

    for ($index = $optionIndex; $index -lt $Arguments.Count; $index++) {
        switch ($Arguments[$index]) {
            '--no-open' {
                $noOpen = $true
            }
            '--output-dir' {
                $index++
                if ($index -ge $Arguments.Count -or [string]::IsNullOrWhiteSpace($Arguments[$index])) {
                    throw '--output-dir 后必须提供目录路径。'
                }
                $outputDirectory = $Arguments[$index]
            }
            default {
                throw "无法识别的参数：$($Arguments[$index])"
            }
        }
    }

    $projectRoot = Get-SpeckitProjectRoot -StartPath (Get-Location).Path
    if ([string]::IsNullOrWhiteSpace($projectRoot)) {
        throw '未识别到 Spec Kit 项目：当前目录及所属 Git 仓库中未发现 .specify/ 或 specs/。请在 Spec Kit 项目目录中执行。'
    }

    if ($mode -eq 'html') {
        $inventory = Get-SpeckitInventory -ProjectRoot $projectRoot -Mode 'all'
    }
    else {
        $inventory = Get-SpeckitInventory -ProjectRoot $projectRoot -Mode $mode
    }

    foreach ($warning in $inventory.Warnings) {
        Write-Warning $warning
    }

    if ($mode -eq 'html') {
        $reportPath = New-SpeckitHtmlReport -ProjectRoot $projectRoot -Records $inventory.Records -OutputDirectory $outputDirectory
        Write-Output "HTML 报告已生成：$reportPath"
        if (-not $noOpen) {
            try {
                Start-Process -FilePath $reportPath -ErrorAction Stop
                Write-Output '已请求使用默认浏览器打开报告。'
            }
            catch {
                Write-Warning "报告已生成，但浏览器自动打开失败：$($_.Exception.Message)"
                Write-Output "请手动打开：$reportPath"
            }
        }
        return
    }

    Write-SpeckitRecordsTable -Records $inventory.Records
}
catch {
    Write-Error $_
    throw
}
