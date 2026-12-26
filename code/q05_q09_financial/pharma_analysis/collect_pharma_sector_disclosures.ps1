param([string]$Mapping = 'volume_report_sectors.csv')

$companies = @(Import-Csv -Encoding utf8 $Mapping | Where-Object sector -eq '제약')
if (!$companies.Count) { throw 'No 제약 rows in the saved mapping.' }
$results = $companies | ForEach-Object -ThrottleLimit 4 -Parallel {
    $code = $_.code
    $filings = @{}
    $pages = 1
    $errorText = ''
    try {
        for ($page = 1; $page -le $pages; $page++) {
            $params = @{
                textCrpNm = $code
                startDate = '20240301'
                endDate = '20260930'
                currentPage = $page
                maxResults = 100
                maxLinks = 10
                sort = 'date'
                series = 'desc'
                pageGrouping = 'Y'
            }
            $response = Invoke-WebRequest -Method Post -Uri 'https://dart.fss.or.kr/dsab001/search.ax' -Body $params -TimeoutSec 20
            $html = $response.Content
            $paging = [regex]::Match($html, 'class="pageInfo">\s*\[\d+/(\d+)\]')
            if (!$paging.Success) { throw "Page count unavailable for $code" }
            $pages = [int]$paging.Groups[1].Value
            foreach ($row in [regex]::Matches($html, '(?is)<tr\b[^>]*>.*?</tr>')) {
                $report = [regex]::Match($row.Value, '(?is)<a\b[^>]*href="/dsaf001/main\.do\?rcpNo=(\d{14})"[^>]*>(.*?)</a>')
                $issuer = [regex]::Match($row.Value, '(?is)openCorpInfoNew\(''(\d+)''[^>]*>(.*?)</a>')
                if (!$report.Success -or !$issuer.Success) { continue }
                $title = [Net.WebUtility]::HtmlDecode(($report.Groups[2].Value -replace '<[^>]+>', '')).Trim() -replace '\s+', ' '
                if ($title -notmatch '^(사업|반기|분기)보고서\s*\(\d{4}\.\d{2}\)$|영업\s*\(잠정\)\s*실적|손익구조') { continue }
                if ($title.StartsWith('[') -or $title -match '자회사의 주요경영사항|종속회사의 주요경영사항') { continue }
                $id = $report.Groups[1].Value
                $name = [Net.WebUtility]::HtmlDecode(($issuer.Groups[2].Value -replace '<[^>]+>', '')).Trim()
                $filings[$id] = [pscustomobject]@{
                    code = $code
                    name = $name
                    title = $title
                    day = $id.Substring(0,4) + '-' + $id.Substring(4,2) + '-' + $id.Substring(6,2)
                    id = $id
                }
            }
        }
    } catch {
        $errorText = $_.Exception.Message
    }
    [pscustomobject]@{code=$code; pages=$pages; error=$errorText; rows=@($filings.Values)}
}
$results | Select-Object code,pages,error,@{Name='filings';Expression={$_.rows.Count}} |
    Sort-Object code | Export-Csv pharma_sector_disclosure_coverage.csv -NoTypeInformation -Encoding utf8BOM
$results | ForEach-Object { $_.rows } | Sort-Object code,day,id |
    Export-Csv pharma_sector_dart_disclosures.csv -NoTypeInformation -Encoding utf8BOM
$results | Group-Object { [bool]$_.error } | Format-Table Count,Name
