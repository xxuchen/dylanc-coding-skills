Set-StrictMode -Version Latest

function Get-SpeckitProjectRoot {
    [CmdletBinding()]
    param([string]$StartPath = (Get-Location).Path)

    if (-not (Test-Path -LiteralPath $StartPath -PathType Container)) {
        throw "起始目录不存在：$StartPath"
    }

    $cursor = (Resolve-Path -LiteralPath $StartPath -ErrorAction Stop).Path
    $nearestMarker = $null

    while (-not [string]::IsNullOrWhiteSpace($cursor)) {
        $hasSpecKitMarker = (Test-Path -LiteralPath (Join-Path $cursor '.specify') -PathType Container) -or
            (Test-Path -LiteralPath (Join-Path $cursor 'specs') -PathType Container)

        if ($hasSpecKitMarker -and [string]::IsNullOrWhiteSpace($nearestMarker)) {
            $nearestMarker = $cursor
        }

        if (Test-Path -LiteralPath (Join-Path $cursor '.git')) {
            return $nearestMarker
        }

        $parent = [System.IO.Directory]::GetParent($cursor)
        if ($null -eq $parent) {
            break
        }
        $cursor = $parent.FullName
    }

    return $nearestMarker
}

function ConvertTo-SpeckitPlainText {
    [CmdletBinding()]
    param([AllowNull()][string]$Value)

    if ([string]::IsNullOrWhiteSpace($Value)) {
        return ''
    }

    $text = $Value.Trim()
    $text = [regex]::Replace($text, '<!--[\s\S]*?-->', ' ')
    $text = [regex]::Replace($text, '!\[([^\]]*)\]\([^)]+\)', '$1')
    $text = [regex]::Replace($text, '\[([^\]]+)\]\([^)]+\)', '$1')
    $text = [regex]::Replace($text, '\u0060([^\u0060]*)\u0060', '$1')
    $text = [regex]::Replace($text, '\*\*([^*]+)\*\*', '$1')
    $text = [regex]::Replace($text, '\*([^*]+)\*', '$1')
    $text = [regex]::Replace($text, '~~(.*?)~~', '$1')
    $text = [regex]::Replace($text, '<[^>]+>', ' ')
    $text = [regex]::Replace($text, '\s+', ' ')
    return $text.Trim()
}

function Limit-SpeckitDescription {
    [CmdletBinding()]
    param([AllowNull()][string]$Description, [int]$MaxLength = 120)

    $value = ConvertTo-SpeckitPlainText $Description
    if ($value.Length -gt $MaxLength) {
        return $value.Substring(0, $MaxLength - 1) + '…'
    }
    return $value
}

function Get-SpeckitFirstParagraph {
    [CmdletBinding()]
    param([AllowNull()][string]$Text)

    if ([string]::IsNullOrWhiteSpace($Text)) {
        return ''
    }

    $clean = [regex]::Replace($Text, '(?s)\A(?:\uFEFF)?---\r?\n.*?\r?\n---\s*(?:\r?\n|$)', '')
    $clean = [regex]::Replace($clean, '<!--[\s\S]*?-->', '')
    $paragraph = [System.Collections.Generic.List[string]]::new()

    foreach ($rawLine in ($clean -split '\r?\n')) {
        $line = $rawLine.Trim()

        if ([string]::IsNullOrWhiteSpace($line)) {
            if ($paragraph.Count -gt 0) {
                break
            }
            continue
        }

        if ($line -match '^#{1,6}\s+' -or
            $line -match '^\u0060{3}' -or
            $line -match '^~~~' -or
            $line -match '^\|' -or
            $line -match '^[-*_]{3,}$') {
            continue
        }

        $line = $line -replace '^\s*(?:[-*+]|\d+[.)])\s+', ''
        $line = $line -replace '^\s*>\s?', ''
        if ($line -match '^(待补充|待填写|待确认|暂无|无内容|TODO|TBD)\s*[。.!！]?$') {
            continue
        }

        $paragraph.Add($line)
    }

    return Limit-SpeckitDescription -Description ($paragraph -join ' ')
}

function Get-SpeckitFirstH1 {
    [CmdletBinding()]
    param([AllowNull()][string]$Text)

    if ([string]::IsNullOrWhiteSpace($Text)) {
        return ''
    }

    foreach ($line in ($Text -split '\r?\n')) {
        if ($line -match '^\s*#\s+(?<title>.+?)\s*#*\s*$') {
            return Limit-SpeckitDescription -Description $Matches['title']
        }
    }

    return ''
}

function Get-SpeckitSectionDescription {
    [CmdletBinding()]
    param(
        [AllowNull()][string]$Text,
        [Parameter(Mandatory)][string]$HeadingPattern
    )

    if ([string]::IsNullOrWhiteSpace($Text)) {
        return ''
    }

    $lines = $Text -split '\r?\n'

    for ($index = 0; $index -lt $lines.Count; $index++) {
        $line = $lines[$index].Trim()

        if ($line -match ('^(?:#{1,6}\s*)?(?<label>' + $HeadingPattern + ')\s*[:：]\s*(?<inline>.+)$')) {
            $inline = Limit-SpeckitDescription -Description $Matches['inline']
            if (-not [string]::IsNullOrWhiteSpace($inline)) {
                return $inline
            }
        }

        if ($line -match '^#{1,6}\s+(?<heading>.+?)\s*#*\s*$' -and
            $Matches['heading'] -match $HeadingPattern) {
            $sectionLines = [System.Collections.Generic.List[string]]::new()

            for ($next = $index + 1; $next -lt $lines.Count; $next++) {
                if ($lines[$next] -match '^\s*#{1,6}\s+') {
                    break
                }
                $sectionLines.Add($lines[$next])
            }

            $description = Get-SpeckitFirstParagraph -Text ($sectionLines -join [Environment]::NewLine)
            if (-not [string]::IsNullOrWhiteSpace($description)) {
                return $description
            }
        }
    }

    return ''
}

function Get-SpeckitSpecDescription {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$Content)

    $heading = Get-SpeckitFirstH1 -Text $Content
    if (-not [string]::IsNullOrWhiteSpace($heading)) {
        return [pscustomobject]@{
            Description = $heading
            UsedFallback = $false
        }
    }

    $fallback = Get-SpeckitFirstParagraph -Text $Content
    return [pscustomobject]@{
        Description = $fallback
        UsedFallback = $true
    }
}

function Test-SpeckitActualFixRecord {
    [CmdletBinding()]
    param([AllowNull()][string]$Content)

    if ([string]::IsNullOrWhiteSpace($Content)) {
        return $false
    }

    $clean = [regex]::Replace($Content, '(?s)\A(?:\uFEFF)?---\r?\n.*?\r?\n---\s*(?:\r?\n|$)', '')
    $clean = [regex]::Replace($clean, '<!--[\s\S]*?-->', '')
    $lines = $clean -split '\r?\n'

    $actualHeadingPattern = '(?i)^(?:实际修复|实际修复内容|修复记录|修复内容|修复详情|修复总结|修复实施|修复执行|修复情况|实际修改|修改内容|修改说明|修改记录|代码修改|代码变更|变更内容|变更记录|变更文件|修改文件|修复结果|处理结果|实施内容|实施结果|实现内容|实现记录|实施记录|完成记录|修复过程|变更说明|changes made|implementation details|files changed)$'
    $actionPattern = '(?i)(已修复|已修改|已新增|已删除|已调整|已替换|已修正|已实现|已补充|已更新|已移除|已完成|修复完成|完成修复|修改完成|增加了|新增了|删除了|修改了|调整了|替换了|修正了|实现了|补充了|更新了|移除了|添加了|更改了|修复失败|fix failed|implemented|fixed|updated|changed|removed|added)'
    $pendingPattern = '(?i)^\s*(?:[-*+]\s*)?(?:本次)?(?:待|计划|建议|拟|尚未|未实施|未修复|未开始|TODO|TBD|仅分析)'
    $negativePattern = '(?i)(未修改任何代码|没有修改代码|没有实际修改|没有修复内容|暂无修复内容|尚未修复|暂未修复|未开始修复|未开始修改|待修复|待实施|尚未实施|尚未开展修复|仅分析|待补充|待填写|暂无实际修复|未完成修复|尚未完成修复|修复尚未完成|修复未开始)'

    for ($index = 0; $index -lt $lines.Count; $index++) {
        $heading = $lines[$index].Trim()

        if ($heading -match '^#{1,6}\s+(?<name>.+?)\s*#*\s*$') {
            $name = ConvertTo-SpeckitPlainText $Matches['name']

            if ($name -match $actualHeadingPattern) {
                $sectionLines = [System.Collections.Generic.List[string]]::new()

                for ($next = $index + 1; $next -lt $lines.Count; $next++) {
                    if ($lines[$next] -match '^\s*#{1,6}\s+') {
                        break
                    }

                    $candidate = $lines[$next].Trim()
                    if ([string]::IsNullOrWhiteSpace($candidate) -or
                        $candidate -match '^[-*_]{3,}$' -or
                        $candidate -match '^(待补充|待填写|待确认|暂无|TODO|TBD)\s*[。.!！]?$') {
                        continue
                    }

                    $sectionLines.Add($candidate)
                }

                $sectionText = $sectionLines -join ' '
                if ([string]::IsNullOrWhiteSpace($sectionText) -or $sectionText -match $pendingPattern) {
                    continue
                }

                if ($sectionText -match $actionPattern) {
                    return $true
                }

                if ($sectionText -match $negativePattern) {
                    continue
                }

                if ($sectionText.Length -ge 8) {
                    return $true
                }
            }
        }

        if ($lines[$index] -match '^\s*(?:实际修复|修复内容|实际修改|修改内容|修改记录|代码变更|修改文件|变更文件)\s*[:：]\s*(?<value>.+)$') {
            $value = $Matches['value'].Trim()
            if ($value -notmatch $pendingPattern -and
                $value -notmatch $negativePattern -and
                $value.Length -ge 8) {
                return $true
            }
        }

        if ($lines[$index] -match $actionPattern -and $lines[$index] -notmatch $pendingPattern) {
            return $true
        }
    }

    return $false
}

function Get-SpeckitBugDescription {
    [CmdletBinding()]
    param(
        [AllowNull()][string]$FixContent,
        [AllowNull()][string]$AssessmentContent
    )

    $issueHeadingPattern = '(问题描述|问题现象|缺陷描述|故障现象|问题摘要|现象描述|issue description|problem statement)'

    $description = Get-SpeckitSectionDescription -Text $FixContent -HeadingPattern $issueHeadingPattern
    if (-not [string]::IsNullOrWhiteSpace($description)) {
        return $description
    }

    $fixHeading = Get-SpeckitFirstH1 -Text $FixContent
    if (-not [string]::IsNullOrWhiteSpace($fixHeading) -and
        $fixHeading -notmatch '^(?i)(bug fix|bug fix record|fix record|修复记录|缺陷修复记录|bug修复记录)$') {
        $fixHeading = $fixHeading -replace '^(?i)(bug fix|fix record|修复记录)\s*[:：-]\s*', ''
        return Limit-SpeckitDescription -Description $fixHeading
    }

    $description = Get-SpeckitSectionDescription -Text $AssessmentContent -HeadingPattern $issueHeadingPattern
    if (-not [string]::IsNullOrWhiteSpace($description)) {
        return $description
    }

    $assessmentHeading = Get-SpeckitFirstH1 -Text $AssessmentContent
    if (-not [string]::IsNullOrWhiteSpace($assessmentHeading) -and
        $assessmentHeading -notmatch '^(?i)(bug assessment|assessment|问题分析|缺陷分析)$') {
        return $assessmentHeading
    }

    $description = Get-SpeckitFirstParagraph -Text $AssessmentContent
    if (-not [string]::IsNullOrWhiteSpace($description)) {
        return $description
    }

    return Get-SpeckitFirstParagraph -Text $FixContent
}

function Get-SpeckitInventory {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$ProjectRoot,
        [ValidateSet('all', 'spec', 'bug')][string]$Mode = 'all'
    )

    $records = [System.Collections.Generic.List[object]]::new()
    $warnings = [System.Collections.Generic.List[string]]::new()
    $seenArtifacts = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)

    if ($Mode -in @('all', 'spec')) {
        $specsRoot = Join-Path $ProjectRoot 'specs'

        if (-not (Test-Path -LiteralPath $specsRoot -PathType Container)) {
            $warnings.Add('未找到 specs/ 目录，需求列表为空。')
        }
        else {
            foreach ($directory in @(Get-ChildItem -LiteralPath $specsRoot -Directory -Force -ErrorAction Stop | Sort-Object -Property Name)) {
                $specPath = Join-Path $directory.FullName 'spec.md'

                if (-not (Test-Path -LiteralPath $specPath -PathType Leaf)) {
                    $warnings.Add("已跳过需求目录 '$($directory.Name)'：缺少 spec.md。")
                    continue
                }

                $canonicalPath = [System.IO.Path]::GetFullPath($specPath)
                if (-not $seenArtifacts.Add($canonicalPath)) {
                    continue
                }

                try {
                    $content = [System.IO.File]::ReadAllText($specPath, [System.Text.Encoding]::UTF8)
                }
                catch {
                    $warnings.Add("无法读取需求文件 '$specPath'：$($_.Exception.Message)")
                    continue
                }

                if ([string]::IsNullOrWhiteSpace($content)) {
                    $warnings.Add("已跳过需求目录 '$($directory.Name)'：spec.md 为空。")
                    continue
                }

                $parsed = Get-SpeckitSpecDescription -Content $content
                if ([string]::IsNullOrWhiteSpace($parsed.Description)) {
                    $warnings.Add("已跳过需求目录 '$($directory.Name)'：无法从 spec.md 识别描述。")
                    continue
                }

                if ($parsed.UsedFallback) {
                    $warnings.Add("需求 '$($directory.Name)' 未找到一级标题，描述已回退到首段内容。")
                }

                $description = Limit-SpeckitDescription -Description $parsed.Description
                $records.Add([pscustomobject]@{
                    Type = '需求'
                    Id = $directory.Name
                    Description = $description
                    SourcePath = $specPath
                })
            }
        }
    }

    if ($Mode -in @('all', 'bug')) {
        $bugsRoot = Join-Path (Join-Path $ProjectRoot '.specify') 'bugs'

        if (-not (Test-Path -LiteralPath $bugsRoot -PathType Container)) {
            $warnings.Add('未找到 .specify/bugs/ 目录，Bug 列表为空。')
        }
        else {
            foreach ($directory in @(Get-ChildItem -LiteralPath $bugsRoot -Directory -Force -ErrorAction Stop | Sort-Object -Property Name)) {
                $fixPath = Join-Path $directory.FullName 'fix.md'
                $assessmentPath = Join-Path $directory.FullName 'assessment.md'

                if (-not (Test-Path -LiteralPath $fixPath -PathType Leaf)) {
                    $warnings.Add("已排除 Bug '$($directory.Name)'：缺少 fix.md，当前只有分析记录或无修复记录。")
                    continue
                }

                $canonicalPath = [System.IO.Path]::GetFullPath($fixPath)
                if (-not $seenArtifacts.Add($canonicalPath)) {
                    continue
                }

                try {
                    $fixContent = [System.IO.File]::ReadAllText($fixPath, [System.Text.Encoding]::UTF8)
                }
                catch {
                    $warnings.Add("无法读取 Bug 修复文件 '$fixPath'：$($_.Exception.Message)")
                    continue
                }

                if (-not (Test-SpeckitActualFixRecord -Content $fixContent)) {
                    $warnings.Add("已排除 Bug '$($directory.Name)'：fix.md 未包含可识别的实际修复记录。")
                    continue
                }

                $assessmentContent = ''
                if (Test-Path -LiteralPath $assessmentPath -PathType Leaf) {
                    try {
                        $assessmentContent = [System.IO.File]::ReadAllText($assessmentPath, [System.Text.Encoding]::UTF8)
                    }
                    catch {
                        $warnings.Add("无法读取 Bug 分析文件 '$assessmentPath'，将仅依据 fix.md 提取描述。")
                    }
                }

                $description = Limit-SpeckitDescription -Description (Get-SpeckitBugDescription -FixContent $fixContent -AssessmentContent $assessmentContent)
                if ([string]::IsNullOrWhiteSpace($description)) {
                    $description = '描述未识别'
                    $warnings.Add("Bug '$($directory.Name)' 已识别为有修复记录，但未能提取问题描述。")
                }

                $records.Add([pscustomobject]@{
                    Type = 'Bug'
                    Id = $directory.Name
                    Description = $description
                    SourcePath = $fixPath
                })
            }
        }
    }

    $specRecords = @($records | Where-Object { $_.Type -eq '需求' } | Sort-Object -Property Id)
    $bugRecords = @($records | Where-Object { $_.Type -eq 'Bug' } | Sort-Object -Property Id)

    return [pscustomobject]@{
        Records = @($specRecords) + @($bugRecords)
        Warnings = @($warnings)
    }
}

function Get-SpeckitReportDirectory {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$ProjectRoot,
        [AllowNull()][string]$OverrideDirectory
    )

    if (-not [string]::IsNullOrWhiteSpace($OverrideDirectory)) {
        return $OverrideDirectory
    }

    $configPath = Join-Path (Join-Path $ProjectRoot '.specify') 'speckit-ext-show.json'
    if (Test-Path -LiteralPath $configPath -PathType Leaf) {
        try {
            $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        }
        catch {
            throw "配置文件格式错误：$configPath。$($_.Exception.Message)"
        }

        $property = $config.PSObject.Properties['reportDirectory']
        if ($null -ne $property -and -not [string]::IsNullOrWhiteSpace([string]$property.Value)) {
            return [string]$property.Value
        }
    }

    return '.specify/reports/speckit-ext-show'
}

function New-SpeckitHtmlReport {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$ProjectRoot,
        [Parameter(Mandatory)][AllowEmptyCollection()][object[]]$Records,
        [AllowNull()][string]$OutputDirectory
    )

    $reportDirectory = Get-SpeckitReportDirectory -ProjectRoot $ProjectRoot -OverrideDirectory $OutputDirectory
    if ([System.IO.Path]::IsPathRooted($reportDirectory)) {
        $absoluteDirectory = [System.IO.Path]::GetFullPath($reportDirectory)
    }
    else {
        $absoluteDirectory = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot $reportDirectory))
    }

    New-Item -ItemType Directory -Path $absoluteDirectory -Force -ErrorAction Stop | Out-Null
    $reportPath = Join-Path $absoluteDirectory 'index.html'
    $generatedAt = [DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz')
    $builder = [System.Text.StringBuilder]::new()

    [void]$builder.AppendLine('<!doctype html>')
    [void]$builder.AppendLine('<html lang="zh-CN">')
    [void]$builder.AppendLine('<head>')
    [void]$builder.AppendLine('  <meta charset="utf-8">')
    [void]$builder.AppendLine('  <meta name="viewport" content="width=device-width, initial-scale=1">')
    [void]$builder.AppendLine('  <title>Spec Kit 成果清单</title>')
    [void]$builder.AppendLine('  <style>')
    [void]$builder.AppendLine('    :root { color-scheme: light; font-family: "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2937; background: #f5f7fa; }')
    [void]$builder.AppendLine('    body { margin: 0; padding: 36px 20px; }')
    [void]$builder.AppendLine('    main { max-width: 1120px; margin: 0 auto; padding: 28px; background: #fff; border: 1px solid #e5e7eb; border-radius: 14px; box-shadow: 0 8px 28px rgba(15, 23, 42, .05); }')
    [void]$builder.AppendLine('    h1 { margin: 0 0 8px; font-size: 24px; font-weight: 650; }')
    [void]$builder.AppendLine('    .meta { margin: 0 0 24px; color: #6b7280; font-size: 13px; }')
    [void]$builder.AppendLine('    table { width: 100%; border-collapse: collapse; table-layout: fixed; }')
    [void]$builder.AppendLine('    th, td { padding: 13px 14px; border-bottom: 1px solid #e5e7eb; text-align: left; vertical-align: top; overflow-wrap: anywhere; line-height: 1.6; }')
    [void]$builder.AppendLine('    th { color: #4b5563; background: #f8fafc; font-size: 13px; font-weight: 650; }')
    [void]$builder.AppendLine('    td { font-size: 14px; }')
    [void]$builder.AppendLine('    th:first-child, td:first-child { width: 90px; }')
    [void]$builder.AppendLine('    th:nth-child(2), td:nth-child(2) { width: 240px; }')
    [void]$builder.AppendLine('    .empty { padding: 28px; color: #6b7280; text-align: center; }')
    [void]$builder.AppendLine('    @media (max-width: 640px) { body { padding: 12px; } main { padding: 16px; } th:first-child, td:first-child { width: 56px; } th:nth-child(2), td:nth-child(2) { width: 120px; } th, td { padding: 10px 8px; } }')
    [void]$builder.AppendLine('  </style>')
    [void]$builder.AppendLine('</head>')
    [void]$builder.AppendLine('<body>')
    [void]$builder.AppendLine('  <main>')
    [void]$builder.AppendLine('    <h1>Spec Kit 成果清单</h1>')
    [void]$builder.AppendLine(('    <p class="meta">生成时间：{0}</p>' -f [System.Net.WebUtility]::HtmlEncode($generatedAt)))
    [void]$builder.AppendLine('    <table>')
    [void]$builder.AppendLine('      <thead><tr><th>类型</th><th>ID</th><th>描述</th></tr></thead>')
    [void]$builder.AppendLine('      <tbody>')

    if ($Records.Count -eq 0) {
        [void]$builder.AppendLine('        <tr><td class="empty" colspan="3">无记录</td></tr>')
    }
    else {
        foreach ($record in $Records) {
            $type = [System.Net.WebUtility]::HtmlEncode([string]$record.Type)
            $id = [System.Net.WebUtility]::HtmlEncode([string]$record.Id)
            $description = [System.Net.WebUtility]::HtmlEncode([string]$record.Description)
            [void]$builder.AppendLine(('        <tr><td>{0}</td><td>{1}</td><td>{2}</td></tr>' -f $type, $id, $description))
        }
    }

    [void]$builder.AppendLine('      </tbody>')
    [void]$builder.AppendLine('    </table>')
    [void]$builder.AppendLine('  </main>')
    [void]$builder.AppendLine('</body>')
    [void]$builder.AppendLine('</html>')

    $encoding = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($reportPath, $builder.ToString(), $encoding)
    return $reportPath
}

function Write-SpeckitRecordsTable {
    [CmdletBinding()]
    param([Parameter(Mandatory)][AllowEmptyCollection()][object[]]$Records)

    if ($Records.Count -eq 0) {
        Write-Output '无记录。'
        return
    }

    $displayRows = $Records | Select-Object @{ Name = '类型'; Expression = { $_.Type } }, @{ Name = 'ID'; Expression = { $_.Id } }, @{ Name = '描述'; Expression = { $_.Description } }
    $formatted = $displayRows | Format-Table -Property '类型', 'ID', '描述' -Wrap -AutoSize | Out-String -Width 240
    Write-Output $formatted.TrimEnd()
}
