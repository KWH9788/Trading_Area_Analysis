# Isolated local Git repositories and mocked GitHub; no writes to GitHub.
$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$workflow = Join-Path $PSScriptRoot 'team-workflow.ps1'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('trading-workflow-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
function G {
    & git @args | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Fixture git failed: $args" }
}
function Reject([string]$Label, [scriptblock]$Operation, [string]$Expected) {
    $caught = $false
    try { & $Operation | Out-Host } catch {
        if ($_.Exception.Message -notlike "*$Expected*") { throw }
        $caught = $true
    }
    if (-not $caught) { throw "Expected rejection: $Label" }
    Write-Output "PASS: $Label"
}
$global:mockPr = $null
$global:mockPublished = $false
$global:mockEdited = $false
$global:mockMerged = $false
$global:mockApiFailure = $false
$global:mockAdminRead = $false
$global:mockCheckOverride = $null
$policy = Get-Content (Join-Path $source '.github/main-protection.json') -Raw | ConvertFrom-Json
$global:mockProtection = @{
    enforce_admins=@{enabled=$true}; required_status_checks=@{strict=$true; checks=$policy.required_status_checks.checks}
    required_pull_request_reviews=@{required_approving_review_count=0}
    allow_force_pushes=@{enabled=$false}; allow_deletions=@{enabled=$false}
}
function global:gh {
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'repo') { '{"nameWithOwner":"fixture/repo"}'; return }
    if ($args[0] -eq 'api' -and $args[1] -like '*/check-runs?*') {
        if ($global:mockApiFailure) { $global:LASTEXITCODE = 1; return }
        $check = @{id=1; name='main-protection'; head_sha=(git rev-parse HEAD); app=@{id=15368}; status='completed'; conclusion='success'}
        if ($null -ne $global:mockCheckOverride) { $check = $global:mockCheckOverride }
        ConvertTo-Json -InputObject @(@{check_runs=@($check)}) -Depth 10
        return
    }
    if ($args[0] -eq 'api' -and $args[1] -eq 'repos/fixture/repo/branches/main/protection') {
        if (-not $global:mockAdminRead) { throw 'Write collaborator cannot read protection API.' }
        if ($global:mockApiFailure) { $global:LASTEXITCODE = 1; return }
        $global:mockProtection | ConvertTo-Json -Depth 10
        return
    }
    if ($args[0] -eq 'pr' -and $args[1] -eq 'view') { $global:mockPr | ConvertTo-Json -Depth 5; return }
    if ($args[0] -eq 'pr' -and $args[1] -eq 'list') {
        if ($global:mockPublished) { '[{"number":1,"url":"https://example.invalid/pr/1"}]' } else { '[]' }
        return
    }
    if ($args[0] -eq 'pr' -and $args[1] -eq 'create') { $global:mockPublished = $true; return }
    if ($args[0] -eq 'pr' -and $args[1] -eq 'edit') { $global:mockEdited = $true; return }
    if ($args[0] -eq 'pr' -and $args[1] -eq 'merge') {
        if ($args -contains '--admin' -or $args -notcontains '--match-head-commit') { throw 'Unsafe merge arguments' }
        $global:mockMerged = $true
        return
    }
    throw "Unexpected GitHub operation: $args"
}
Push-Location $fixture
try {
    G init --bare remote.git
    G --git-dir remote.git symbolic-ref HEAD refs/heads/main
    G clone (Join-Path $fixture 'remote.git') work
    Set-Location work
    G config user.name Fixture
    G config user.email fixture@example.invalid
    New-Item -ItemType Directory scripts | Out-Null
    # The actual checks run separately in CI. Stubs keep orchestration tests independent.
    [IO.File]::WriteAllText((Join-Path (Get-Location) 'scripts/check_repository.py'), 'print("fixture check")')
    [IO.File]::WriteAllText((Join-Path (Get-Location) 'scripts/test-team-workflow.ps1'), 'exit 0')
    [IO.File]::WriteAllText((Join-Path (Get-Location) 'README.md'), 'Fixture')
    G add -- README.md scripts/check_repository.py scripts/test-team-workflow.ps1
    G commit -m Initial
    G push origin main
    Reject 'main publish blocked' { & $workflow -Action Publish -Title Test -BodyFile README.md } 'require the current codex/'
    Reject 'invalid branch name blocked' { & $workflow -Action Start -Name '../bad' } 'short lowercase task slug'
    & $workflow -Action Start -Name safety-test | Out-Host
    if ((git branch --show-current) -ne 'codex/safety-test' -or (git rev-parse HEAD) -ne (git rev-parse origin/main)) {
        throw 'Start must use origin/main.'
    }
    Write-Output 'PASS: Start creates branch from origin/main'
    Reject 'existing branch preserved' { & $workflow -Action Start -Name safety-test } 'already exists'
    [IO.File]::WriteAllText((Join-Path (Get-Location) 'task.txt'), 'preserve me')
    Reject 'dirty start blocked' { & $workflow -Action Start -Name other } 'must be clean'
    Reject 'untracked publish blocked' { & $workflow -Action Publish -Title Test -BodyFile README.md } 'Untracked files'
    G add -- task.txt
    & $workflow -Action Publish -Title Test -BodyFile README.md | Out-Host
    if (-not $global:mockPublished -or -not $global:mockMerged) { throw 'Publish must create PR and request guarded auto-merge.' }
    & $workflow -Action Publish -Title Test -BodyFile README.md | Out-Host
    if (-not $global:mockEdited) { throw 'Publish did not update existing PR.' }
    Write-Output 'PASS: Publish creates or updates PR and pins merge to HEAD'
    $global:mockMerged = $false
    $global:mockApiFailure = $true
    Reject 'unreadable protection blocks merge' { & $workflow -Action Publish -Title Test -BodyFile README.md } 'Cannot read protection check evidence'
    if ($global:mockMerged) { throw 'Merged without protection evidence.' }
    $global:mockApiFailure = $false
    $waitProtection = Join-Path $source 'scripts/wait-protection-check.ps1'
    $evidenceSha = git rev-parse HEAD
    $goodCheck = @{id=1; name='main-protection'; head_sha=$evidenceSha; app=@{id=15368}; status='completed'; conclusion='success'}
    foreach ($conclusion in @('failure', 'cancelled', 'skipped', 'neutral', 'timed_out', 'action_required', 'stale', $null)) {
        $global:mockCheckOverride = $goodCheck.Clone()
        $global:mockCheckOverride.conclusion = $conclusion
        Reject "unsuccessful evidence $conclusion rejected" { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'did not succeed'
    }
    foreach ($field in @('head_sha', 'name', 'app', 'status')) {
        $global:mockCheckOverride = $goodCheck.Clone()
        $global:mockCheckOverride[$field] = $null
        Reject "missing evidence $field rejected" { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'Timed out'
    }
    $global:mockCheckOverride = $goodCheck.Clone()
    $global:mockCheckOverride.app = @{id=1}
    Reject 'foreign evidence app rejected' { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'Timed out'
    $global:mockCheckOverride = $goodCheck.Clone()
    $global:mockCheckOverride.head_sha = '0000000000000000000000000000000000000000'
    Reject 'previous commit evidence rejected' { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'Timed out'
    $global:mockCheckOverride = @()
    Reject 'absent evidence rejected' { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'Timed out'
    $newFailure = $goodCheck.Clone()
    $newFailure.id = 2
    $newFailure.conclusion = 'failure'
    $global:mockCheckOverride = @($goodCheck, $newFailure)
    Reject 'old success cannot hide newer failure' { & $waitProtection -Repository fixture/repo -HeadSha $evidenceSha -TimeoutSeconds 0 } 'did not succeed'
    $global:mockCheckOverride = $null
    $global:mockAdminRead = $true
    $checkProtection = Join-Path $PSScriptRoot 'check-main-protection.ps1'
    foreach ($flag in @('enforce_admins', 'allow_force_pushes', 'allow_deletions')) {
        $original = $global:mockProtection[$flag].enabled
        $global:mockProtection[$flag].enabled = -not $original
        Reject "weakened $flag blocked" { & $checkProtection -Repository fixture/repo } 'main protection is incomplete'
        $global:mockProtection[$flag].enabled = $original
    }
    $global:mockProtection.required_status_checks.strict = $false
    Reject 'non-strict protection blocked' { & $checkProtection -Repository fixture/repo } 'main protection is incomplete'
    $global:mockProtection.required_status_checks.strict = $true
    $checks = $global:mockProtection.required_status_checks.checks
    foreach ($check in $checks) {
        $global:mockProtection.required_status_checks.checks = @($checks | Where-Object { $_.context -ne $check.context })
        Reject "missing $($check.context) blocked" { & $checkProtection -Repository fixture/repo } 'Missing GitHub Actions required check'
    }
    $global:mockProtection.required_status_checks.checks = $checks
    $checks[0].app_id = 1
    Reject 'wrong check provider blocked' { & $checkProtection -Repository fixture/repo } 'Missing GitHub Actions required check'
    $checks[0].app_id = 15368
    $sha = git rev-parse HEAD
    $global:mockPr = @{state='OPEN'; baseRefName='main'; headRefName='codex/safety-test'; headRefOid=$sha; mergeCommit=@{oid=$sha}; isCrossRepository=$false}
    Reject 'unmerged branch preserved' { & $workflow -Action Complete -PullRequest 1 } 'matching this branch and exact local HEAD'
    $global:mockPr.state = 'MERGED'
    $global:mockPr.headRefOid = '0000000000000000000000000000000000000000'
    Reject 'different local HEAD preserved' { & $workflow -Action Complete -PullRequest 1 } 'matching this branch and exact local HEAD'
    $global:mockPr.headRefOid = $sha
    $global:mockPr.isCrossRepository = $true
    Reject 'fork PR rejected' { & $workflow -Action Complete -PullRequest 1 } 'matching this branch and exact local HEAD'
    $global:mockPr.isCrossRepository = $false
    # Simulate a server squash merge with another clone of the local bare remote.
    G clone (Join-Path $fixture 'remote.git') (Join-Path $fixture 'merger')
    Push-Location (Join-Path $fixture 'merger')
    try {
        G config user.name Fixture
        G config user.email fixture@example.invalid
        G merge --squash origin/codex/safety-test
        G commit -m Squash
        $global:mockPr.mergeCommit.oid = git rev-parse HEAD
        G push origin main
        G switch -c codex/safety-test origin/codex/safety-test
        G commit --allow-empty -m Additional
        G push origin codex/safety-test
    } finally { Pop-Location }
    Reject 'advanced remote branch preserved' { & $workflow -Action Complete -PullRequest 1 } 'additional commits'
    # A separate fresh PR fixture is unnecessary: restore only the test bare ref, never a user repository.
    G --git-dir (Join-Path $fixture 'remote.git') update-ref refs/heads/codex/safety-test $sha
    & $workflow -Action Complete -PullRequest 1 | Out-Host
    if ((git branch --show-current) -ne 'main' -or (git branch --list codex/safety-test)) { throw 'Merged branch was not cleaned.' }
    if (git ls-remote --heads origin refs/heads/codex/safety-test) { throw 'Remote task branch remains.' }
    Write-Output 'PASS: confirmed squash merge cleanup'
} finally {
    Pop-Location
    Remove-Item Function:\gh
    # Keep the isolated fixture for diagnosis; do not recursively delete computed paths.
    Write-Output "Fixture retained: $fixture"
}
