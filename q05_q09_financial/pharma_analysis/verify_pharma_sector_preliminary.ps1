$sources = @(Import-Csv -Encoding utf8 pharma_sector_preliminary_review.csv |
    Group-Object source | ForEach-Object { $_.Group[0] })
$out = $sources | ForEach-Object -ThrottleLimit 5 -Parallel {
    $r = $_
    $id = ($r.source -split '=')[-1]
    $status = ''
    $first = ''
    $last = ''
    try {
        $landing = (Invoke-WebRequest $r.source -TimeoutSec 15).Content
        $doc = [regex]::Match($landing, 'viewDoc\("' + $id + '",\s*"(\d+)",\s*"0",\s*"0",\s*"0",\s*"HTML"')
        if (!$doc.Success) { throw 'DART document identifier unavailable' }
        $docID = $doc.Groups[1].Value
        $html = (Invoke-WebRequest "https://dart.fss.or.kr/report/viewer.do?rcpNo=$id&dcmNo=$docID&eleId=0&offset=0&length=0&dtd=HTML" -TimeoutSec 15).Content
        $rows = foreach ($match in [regex]::Matches($html, '(?is)<tr\b[^>]*>.*?</tr>')) {
            $part = $match.Value -replace '(?is)</t[dh]>', ' | ' -replace '<[^>]+>', ' '
            ([Net.WebUtility]::HtmlDecode($part) -replace '\s+', ' ').Trim()
        }
        $actualPeriod = $rows | Where-Object { $_ -match '^당기\s*실적\s*\|.*\d{4}-\d{1,2}-\d{1,2}.*\d{4}-\d{1,2}-\d{1,2}' } | Select-Object -First 1
        $profit = $rows | Where-Object { $_ -match '^영업\s*(이익|손실)(?:\s*\([^)]*\))?\s*\|\s*(당해실적\s*\|\s*)?\(?[+−-]?\d' } | Select-Object -First 1
        $text = $rows -join ' '
        if ($actualPeriod -and $profit) {
            $days = [regex]::Matches($actualPeriod, '\d{4}-\d{1,2}-\d{1,2}')
            $first = ([datetime]$days[0].Value).ToString('yyyy-MM-dd')
            $last = ([datetime]$days[1].Value).ToString('yyyy-MM-dd')
            $status = 'dated_profit'
        } elseif ($r.title -match '손익구조') {
            $q4 = [regex]::Match($text, '(?:당해|당기)\s*4\s*분기.{0,85}?(\d{4})\s*[.\-/]\s*10\s*[.\-/]\s*0?1.{0,16}?(\d{4})\s*[.\-/]\s*12\s*[.\-/]\s*31.{0,110}?영업\s*(?:이익|손실)\s*[:：]?\s*[-−+]?\(?\d')
            if ($q4.Success -and $q4.Groups[1].Value -eq $q4.Groups[2].Value) {
                $first = $q4.Groups[1].Value + '-10-01'
                $last = $q4.Groups[1].Value + '-12-31'
                $status = 'dated_profit'
            } else {
                $status = 'annual_or_unverified'
            }
        } else {
            $status = 'period_or_profit_not_verified'
        }
    } catch {
        $status = 'unreadable: ' + $_.Exception.Message
    }
    [pscustomobject]@{code=$r.code; name=$r.name; filing_date=$r.candidate_date; title=$r.title; source=$r.source; first=$first; last=$last; status=$status}
}
$out | Sort-Object code,filing_date,source | Export-Csv pharma_sector_preliminary_verified.csv -NoTypeInformation -Encoding utf8BOM
$out | Group-Object status | Select-Object Count,Name | Format-Table -AutoSize
