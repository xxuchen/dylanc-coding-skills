$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$skillRoot = Split-Path -Parent $PSScriptRoot
$corePath = Join-Path $skillRoot 'scripts\Show.Core.ps1'
$cliPath = Join-Path $skillRoot 'scripts\speckit-show.ps1'
. $corePath

$script:assertionCount = 0

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) {
        throw "ASSERT FAILED: $Message"
    }
    $script:assertionCount++
}

function Assert-Equal {
    param([AllowNull()][object]$Actual, [AllowNull()][object]$Expected, [string]$Message)
    if ($Actual -ne $Expected) {
        throw "ASSERT FAILED: $Message. Expected=[$Expected], Actual=[$Actual]"
    }
    $script:assertionCount++
}

function Write-TestFile {
    param([string]$Path, [string]$Content)
    $parent = Split-Path -Parent $Path
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
    [System.IO.File]::WriteAllText($Path, $Content, [System.Text.UTF8Encoding]::new($false))
}

$testRoot = Join-Path ([System.IO.Path]::GetTempPath()) ('speckit-ext-show-' + [guid]::NewGuid().ToString('N'))
$projectRoot = Join-Path $testRoot 'sample-project'
$originalLocation = Get-Location

try {
    New-Item -ItemType Directory -Path (Join-Path $projectRoot '.git') -Force | Out-Null

    Write-TestFile -Path (Join-Path $projectRoot 'specs\002-order-export\spec.md') -Content @'
# 订单导出 & 文件下载

## User Story
用户可以导出订单数据。
'@

    Write-TestFile -Path (Join-Path $projectRoot 'specs\001-auth\spec.md') -Content @'
# 用户登录与权限

## Requirements
支持用户登录。
'@

    New-Item -ItemType Directory -Path (Join-Path $projectRoot 'specs\003-missing-spec') -Force | Out-Null
    Write-TestFile -Path (Join-Path $projectRoot 'specs\004-empty-spec\spec.md') -Content ''

    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\analysis-only\assessment.md') -Content @'
# 订单查询异常

## 问题描述
订单查询在参数为空时出现异常。
'@

    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\planned-only\assessment.md') -Content @'
# 报价空值处理

## 问题描述
报价结果为空时页面无法提交。
'@
    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\planned-only\fix.md') -Content @'
# 修复记录

## 修复方案
建议在 QuoteService 中增加空值校验，后续安排实施。
'@

    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\planned-bullet\fix.md') -Content @'
# 修复记录

## 修复内容
- 建议在 QuoteService 中增加空值校验，后续安排实施。
'@

    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\fixed-quote-null\assessment.md') -Content @'
# 旧版分析标题

## 问题描述
这是分析文件中的旧描述，不应覆盖修复记录中的问题描述。
'@
    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\fixed-quote-null\fix.md') -Content @'
# Bug Fix Record

## 问题描述
报价服务返回空结果时页面提交失败。

## 修复记录
- 在 QuoteService.java 增加空值校验，避免空结果触发提交异常。
'@

    Write-TestFile -Path (Join-Path $projectRoot '.specify\bugs\fixed-aaa\fix.md') -Content @'
# 修复记录

## 问题描述
Tracking 查询未返回承运商的最新状态。

## 修复内容
- 在 TrackingService.java 增加状态回退处理。
'@

    $nestedPath = Join-Path $projectRoot 'src\services\orders'
    New-Item -ItemType Directory -Path $nestedPath -Force | Out-Null
    $detectedRoot = Get-SpeckitProjectRoot -StartPath $nestedPath
    Assert-Equal -Actual $detectedRoot -Expected $projectRoot -Message '应从项目子目录识别项目根目录'

    $inventory = Get-SpeckitInventory -ProjectRoot $projectRoot -Mode 'all'
    Assert-Equal -Actual $inventory.Records.Count -Expected 4 -Message '全部查询应包含 2 个需求和 1 个已修复 Bug'
    Assert-Equal -Actual $inventory.Records[0].Type -Expected '需求' -Message '需求应排在 Bug 前面'
    Assert-Equal -Actual $inventory.Records[0].Id -Expected '001-auth' -Message '需求应按 ID 排序'
    Assert-Equal -Actual $inventory.Records[1].Id -Expected '002-order-export' -Message '第二个需求 ID 应正确'
    Assert-Equal -Actual $inventory.Records[1].Description -Expected '订单导出 & 文件下载' -Message '需求描述应优先使用 spec.md 一级标题'
    Assert-Equal -Actual $inventory.Records[2].Type -Expected 'Bug' -Message 'Bug 应排在需求之后'
    Assert-Equal -Actual $inventory.Records[2].Id -Expected 'fixed-aaa' -Message 'Bug 应按 ID 排序'
    Assert-Equal -Actual $inventory.Records[3].Id -Expected 'fixed-quote-null' -Message 'Bug ID 应使用实际目录名'
    Assert-Equal -Actual $inventory.Records[3].Description -Expected '报价服务返回空结果时页面提交失败。' -Message 'Bug 描述应优先使用 fix.md 中的问题描述'
    Assert-True -Condition ($inventory.Warnings.Count -ge 3) -Message '缺失 spec、空 spec、分析-only/计划-only Bug 应给出提示'

    $specInventory = Get-SpeckitInventory -ProjectRoot $projectRoot -Mode 'spec'
    Assert-Equal -Actual $specInventory.Records.Count -Expected 2 -Message 'spec 模式只返回有效需求'

    $bugInventory = Get-SpeckitInventory -ProjectRoot $projectRoot -Mode 'bug'
    Assert-Equal -Actual $bugInventory.Records.Count -Expected 2 -Message 'bug 模式只返回存在实际修复记录的 Bug'

    Set-Location $nestedPath
    $cliAll = (& $cliPath show | Out-String)
    Assert-True -Condition ($cliAll.Contains('001-auth') -and $cliAll.Contains('fixed-quote-null')) -Message 'CLI show 应输出需求和 Bug'

    $cliSpec = (& $cliPath show spec | Out-String)
    Assert-True -Condition ($cliSpec.Contains('001-auth') -and -not $cliSpec.Contains('fixed-quote-null')) -Message 'CLI show spec 应只输出需求'

    $cliBug = (& $cliPath show bug | Out-String)
    Assert-True -Condition ($cliBug.Contains('fixed-aaa') -and $cliBug.Contains('fixed-quote-null') -and -not $cliBug.Contains('analysis-only')) -Message 'CLI show bug 应排除未修复 Bug'

    $htmlOutput = (& $cliPath show html --no-open | Out-String)
    $htmlPath = Join-Path $projectRoot '.specify\reports\speckit-ext-show\index.html'
    Assert-True -Condition (Test-Path -LiteralPath $htmlPath -PathType Leaf) -Message 'HTML 命令应生成默认报告文件'
    $html = [System.IO.File]::ReadAllText($htmlPath, [System.Text.Encoding]::UTF8)
    Assert-True -Condition ($html.Contains('<meta charset="utf-8">')) -Message 'HTML 应声明 UTF-8'
    Assert-True -Condition ($html.Contains('<th>类型</th><th>ID</th><th>描述</th>')) -Message 'HTML 应使用三个规定字段'
    Assert-True -Condition ($html.Contains('fixed-aaa') -and $html.Contains('fixed-quote-null') -and $html.Contains('002-order-export')) -Message 'HTML 应包含完整需求和 Bug 清单'
    Assert-True -Condition ($html.Contains('订单导出 &amp; 文件下载')) -Message 'HTML 应对动态内容进行转义'
    Assert-True -Condition ($html -notmatch '(?i)(src|href)\s*=\s*["'']https?://') -Message 'HTML 不应依赖外部网络资源'
    Assert-True -Condition ($htmlOutput.Contains('HTML 报告已生成')) -Message 'HTML 命令应返回报告路径'

    Write-TestFile -Path (Join-Path $projectRoot '.specify\speckit-ext-show.json') -Content '{ "reportDirectory": "docs/reports/speckit-ext-show" }'
    $configuredPath = New-SpeckitHtmlReport -ProjectRoot $projectRoot -Records $inventory.Records
    Assert-Equal -Actual $configuredPath -Expected (Join-Path $projectRoot 'docs\reports\speckit-ext-show\index.html') -Message '应读取项目配置中的报告目录'

    $emptyProject = Join-Path $testRoot 'empty-project'
    New-Item -ItemType Directory -Path (Join-Path $emptyProject '.specify') -Force | Out-Null
    $emptyInventory = Get-SpeckitInventory -ProjectRoot $emptyProject -Mode 'all'
    Assert-Equal -Actual $emptyInventory.Records.Count -Expected 0 -Message '空 Spec Kit 项目应正常返回零条记录'
    $emptyHtml = New-SpeckitHtmlReport -ProjectRoot $emptyProject -Records $emptyInventory.Records
    Assert-True -Condition (Test-Path -LiteralPath $emptyHtml -PathType Leaf) -Message '空项目也应生成 HTML'
    Assert-True -Condition ([System.IO.File]::ReadAllText($emptyHtml).Contains('无记录')) -Message '空项目 HTML 应明确显示无记录'

    $plainProject = Join-Path $testRoot 'plain-project'
    New-Item -ItemType Directory -Path (Join-Path $plainProject '.git') -Force | Out-Null
    $plainRoot = Get-SpeckitProjectRoot -StartPath $plainProject
    Assert-True -Condition ($null -eq $plainRoot) -Message '非 Spec Kit Git 项目应识别为无项目根目录'

    $existingSpeckitCommand = Get-Command speckit -ErrorAction SilentlyContinue
    if ($null -eq $existingSpeckitCommand) {
        $originalLocalAppData = $env:LOCALAPPDATA
        $fakeLocalAppData = Join-Path $testRoot 'fake-localappdata'
        $fakeProfilePath = Join-Path $testRoot 'profile\Microsoft.PowerShell_profile.ps1'
        $installScript = Join-Path $skillRoot 'scripts\install.ps1'
        $uninstallScript = Join-Path $skillRoot 'scripts\uninstall.ps1'
        $env:LOCALAPPDATA = $fakeLocalAppData

        try {
            & $installScript -Scope Global -LocalAppData $fakeLocalAppData -ProfilePath $fakeProfilePath
            $globalCliPath = Join-Path $fakeLocalAppData 'DylanC\speckit-ext-show\scripts\speckit-show.ps1'
            Assert-True -Condition (Test-Path -LiteralPath $globalCliPath -PathType Leaf) -Message '全局安装应复制 CLI 文件'
            $profileText = [System.IO.File]::ReadAllText($fakeProfilePath)
            Assert-Equal -Actual ([regex]::Matches($profileText, '# >>> speckit-ext-show >>>').Count) -Expected 1 -Message '全局安装应注册一个 Profile 分发器'

            & $installScript -Scope Global -LocalAppData $fakeLocalAppData -ProfilePath $fakeProfilePath -Force
            $profileText = [System.IO.File]::ReadAllText($fakeProfilePath)
            Assert-Equal -Actual ([regex]::Matches($profileText, '# >>> speckit-ext-show >>>').Count) -Expected 1 -Message '全局升级不得重复写入 Profile 分发器'

            & $installScript -Scope Project -ProjectPath $projectRoot -LocalAppData $fakeLocalAppData -ProfilePath $fakeProfilePath
            $projectCliPath = Join-Path $projectRoot '.specify\tools\speckit-ext-show\scripts\speckit-show.ps1'
            Assert-True -Condition (Test-Path -LiteralPath $projectCliPath -PathType Leaf) -Message '项目级安装应复制 CLI 文件'
            . $fakeProfilePath

            $projectDispatchOutput = (& speckit show spec | Out-String)
            Assert-True -Condition ($projectDispatchOutput.Contains('001-auth')) -Message 'Profile 分发器应优先调用项目级 CLI'

            & $uninstallScript -Scope Project -ProjectPath $projectRoot -LocalAppData $fakeLocalAppData -ProfilePath $fakeProfilePath
            Assert-True -Condition (-not (Test-Path -LiteralPath $projectCliPath)) -Message '项目级卸载应移除项目 CLI'
            Assert-True -Condition ((Test-Path -LiteralPath $fakeProfilePath) -and ([System.IO.File]::ReadAllText($fakeProfilePath).Contains('# >>> speckit-ext-show >>>'))) -Message '项目级卸载默认应保留 Profile 分发器'

            $globalDispatchOutput = (& speckit show spec | Out-String)
            Assert-True -Condition ($globalDispatchOutput.Contains('001-auth')) -Message '项目 CLI 卸载后应回退到全局 CLI'

            & $uninstallScript -Scope Global -LocalAppData $fakeLocalAppData -ProfilePath $fakeProfilePath -RemoveDispatcher
            Assert-True -Condition (-not (Test-Path -LiteralPath $globalCliPath)) -Message '全局卸载应移除全局 CLI'
            Assert-True -Condition (-not ([System.IO.File]::ReadAllText($fakeProfilePath).Contains('# >>> speckit-ext-show >>>'))) -Message 'RemoveDispatcher 应移除 Profile 分发器'
            Assert-True -Condition ($null -eq (Get-Command speckit -ErrorAction SilentlyContinue)) -Message '移除分发器后当前会话不应保留 speckit 函数'
        }
        finally {
            $env:LOCALAPPDATA = $originalLocalAppData
        }
    }
    else {
        Write-Warning '检测到当前会话已有 speckit 命令，跳过安装器集成测试以避免覆盖用户命令。'
    }

    Write-Host "PASS: $script:assertionCount assertions"
}
finally {
    Set-Location $originalLocation
    if (Test-Path -LiteralPath $testRoot) {
        Remove-Item -LiteralPath $testRoot -Recurse -Force
    }
}
