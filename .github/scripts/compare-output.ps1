param (
  [Parameter(Position=0, Mandatory=$true)][string]$Actual,
  [Parameter(Position=1, Mandatory=$true)][string]$Expected,
  [Parameter(Position=2                 )][string]$ComparedActual,
  [Parameter(Position=3                 )][string]$ComparedExpected,
  [Parameter(Position=4                 )][string]$Diff,
  [Parameter(Position=5                 )][string]$ResultJson
)

$ErrorActionPreference = 'Stop'

function Write-IfExists {
  param (
    [Parameter(Mandatory = $true, Position=0)]
    [Object[]]$Data,
    [Parameter(Position=1)]
    [string]$Path
  )

  if ($Path) {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($Path, [string[]]$Data, $utf8NoBom)
  }
}

function Write-Status {
  param (
    [Parameter(Mandatory = $true, Position=0)]
    [string]$Status
  )

  Write-IfExists "status=${Status}" ${env:GITHUB_OUTPUT}
}

function Update-ResultJsonStatuses {
  param (
    [Parameter(Mandatory = $true, Position=0)]
    [string]$Path,
    [Parameter(Mandatory = $true, Position=1)]
    [string[]]$Providers
  )

  Write-Host "Updating JSON results"
  if (-not $Path -or -not (Test-Path $Path)) {
    Write-Host "JSON results file not found, exiting"
    return
  }

  $uniqueProviders = $Providers | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique
  if (-not $uniqueProviders) {
    Write-Host "No unique providers, exiting"
    return
  }

  $json = Get-Content $Path -Raw | ConvertFrom-Json
  Write-Host "Processing providers data"
  foreach ($provider in $uniqueProviders) {
    $providerData = $json.PSObject.Properties[$provider]
    if (-not $providerData) {
      Write-Host "No data for provider '$provider', skipping"
      continue
    }

    foreach ($payment in $providerData.Value.payments) {
      Write-Host "Setting 'failure' status for provider '$provider'"
      $payment.status = "failure"
      $reasonProperty = $payment.PSObject.Properties["reason"]
      if ($reasonProperty) {
        $reasonProperty.Value = "diff changed"
      } else {
        $payment | Add-Member -NotePropertyName "reason" -NotePropertyValue "diff changed"
      }
    }
  }

  $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
  [System.IO.File]::WriteAllText($Path, ($json | ConvertTo-Json -Depth 100), $utf8NoBom)
}

function Compare-Lines {
  param (
      [Parameter(Mandatory = $true, Position=0)]
      [AllowEmptyString()]
      [string]$Left,
      [Parameter(Mandatory = $true, Position=1)]
      [AllowEmptyString()]
      [string]$Right,
      [Parameter(Mandatory = $false, Position=2)]
      [bool]$IgnoreWhitespace = $false
    )

    $result = [PSCustomObject]@{
        Left = ""
        Right  = ""
        IsEqual = $false
    }
    $pattern = '^(\S+)\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+(.*))?$'
    $leftMatch = [regex]::Match($Left, $pattern)
    $rightMatch = [regex]::Match($Right, $pattern)
    if ($leftMatch.Success) {
      $result.Left = $leftMatch.Groups[1].Value
    }
    if ($rightMatch.Success) {
      $result.Right = $rightMatch.Groups[1].Value
    }
    if (-not $leftMatch.Success -or
        -not $rightMatch.Success -or
        $leftMatch.Groups.Count -ne $rightMatch.Groups.Count)
    {
      return $result
    }
    for ($i = 1; $i -lt $leftMatch.Groups.Count; $i++) {
      $lval = $leftMatch.Groups[$i].Value
      $rval = $rightMatch.Groups[$i].Value
      if ($lval.Contains('{{IGNORE}}') -or $rval.Contains('{{IGNORE}}')) {
        continue
      }
      if ($i -eq 4) {
        $leftAmount = $leftMatch.Groups[2].Value
        $rightAmount = $rightMatch.Groups[2].Value
        if ($leftAmount -eq '0,00' -and $rightAmount -eq '0,00') {
          continue
        }
      }
      if ($IgnoreWhitespace) {
        $lval = $lval.Trim()
        $rval = $rval.Trim()
      }
      if ($lval -ne $rval) {
        return $result
      }
    }
    $result.IsEqual = $true
    return $result
}

function Get-LineProvider {
  param (
    [Parameter(Position=0)]
    [AllowNull()]
    [AllowEmptyString()]
    [string]$Line
  )

  if ($null -eq $Line) {
    return ""
  }

  $pattern = '^(\S+)\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+(.*))?$'
  $match = [regex]::Match($Line, $pattern)
  if ($match.Success) {
    return $match.Groups[1].Value
  }

  return ""
}

function Get-ComparisonOperations {
  param (
    [Parameter(Mandatory = $true, Position=0)]
    [AllowEmptyCollection()]
    [AllowEmptyString()]
    [string[]]$ExpectedLines,
    [Parameter(Mandatory = $true, Position=1)]
    [AllowEmptyCollection()]
    [AllowEmptyString()]
    [string[]]$ActualLines,
    [Parameter(Mandatory = $false, Position=2)]
    [bool]$IgnoreWhitespace = $false
  )

  $expectedCount = $ExpectedLines.Count
  $actualCount = $ActualLines.Count
  $lcs = for ($row = 0; $row -le $expectedCount; $row++) {
    ,([int[]]::new($actualCount + 1))
  }

  for ($i = $expectedCount - 1; $i -ge 0; $i--) {
    for ($j = $actualCount - 1; $j -ge 0; $j--) {
      $comparison = Compare-Lines $ExpectedLines[$i] $ActualLines[$j] $IgnoreWhitespace
      if ($comparison.IsEqual) {
        $lcs[$i][$j] = $lcs[$i + 1][$j + 1] + 1
      } else {
        $lcs[$i][$j] = [Math]::Max($lcs[$i + 1][$j], $lcs[$i][$j + 1])
      }
    }
  }

  $operations = New-Object System.Collections.Generic.List[object]
  $i = 0
  $j = 0

  while ($i -lt $expectedCount -and $j -lt $actualCount) {
    $comparison = Compare-Lines $ExpectedLines[$i] $ActualLines[$j] $IgnoreWhitespace
    if ($comparison.IsEqual) {
      $operations.Add([PSCustomObject]@{
        Type = "equal"
        Line = $ExpectedLines[$i]
      })
      $i++
      $j++
      continue
    }

    if ($lcs[$i + 1][$j] -ge $lcs[$i][$j + 1]) {
      $operations.Add([PSCustomObject]@{
        Type = "delete"
        Line = $ExpectedLines[$i]
      })
      $i++
    } else {
      $operations.Add([PSCustomObject]@{
        Type = "add"
        Line = $ActualLines[$j]
      })
      $j++
    }
  }

  while ($i -lt $expectedCount) {
    $operations.Add([PSCustomObject]@{
      Type = "delete"
      Line = $ExpectedLines[$i]
    })
    $i++
  }

  while ($j -lt $actualCount) {
    $operations.Add([PSCustomObject]@{
      Type = "add"
      Line = $ActualLines[$j]
    })
    $j++
  }

  return $operations
}

function Read-NormalizedLines {
  param (
    [Parameter(Mandatory = $true, Position=0)]
    [string]$Path,
    [Parameter(Mandatory = $true, Position=1)]
    [string]$Today,
    [Parameter(Mandatory = $true, Position=2)]
    [string]$CurrentMonth
  )

  $lines = Get-Content $Path
  if ($null -eq $lines) {
    return @()
  }

  return @($lines | ForEach-Object {
    ($_ -replace "{{TODAY}}", $Today) -replace "{{CURRENT MONTH}}", $CurrentMonth
  })
}

if (-not (Test-Path $Actual)) {
  Write-Host "Actual not found, assuming change"
  Write-Status "changed"
  Exit 0
}

if (-not (Test-Path $Expected)) {
  Write-Host "Reference not found, assuming change"
  Write-Status "changed"
  Exit 0
}

$_today = Get-Date -Format "dd-MM-yyyy"
$_current_month = ($_today -split '-')[1]
$_actual = @(Read-NormalizedLines $Actual $_today $_current_month)
$_expected = @(Read-NormalizedLines $Expected $_today $_current_month)
$_ignore_whitespace = [bool]($_actual -match '<unknown>')

$_diff = @()
$_changedProviders = @()

foreach ($operation in (Get-ComparisonOperations $_expected $_actual $_ignore_whitespace)) {
  switch ($operation.Type) {
    "equal" {
      $_diff += "✔ $($operation.Line)"
    }
    "delete" {
      $_diff += "➖ $($operation.Line)"
      $_changedProviders += Get-LineProvider $operation.Line
    }
    "add" {
      $_diff += "➕ $($operation.Line)"
      $_changedProviders += Get-LineProvider $operation.Line
    }
  }
}

if ($($_diff -join "") -match "➖|➕") {
  Write-Host "🔍 Differences found:"
  $_diff | Write-Host
  if ($ResultJson) {
    $_providersToUpdate = @($_changedProviders | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique)
    if ($_providersToUpdate.Count -gt 0) {
      Update-ResultJsonStatuses -Path $ResultJson -Providers $_providersToUpdate
    }
  }
  Write-IfExists $_actual $ComparedActual
  Write-IfExists $_expected $ComparedExpected
  Write-IfExists $_diff $Diff
  Write-Status "changed"
} else {
  Write-Host "✅ No changes."
  Write-Status "unchanged"
}
