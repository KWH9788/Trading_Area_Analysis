[CmdletBinding()]
param([Parameter(Mandatory)][string]$Repository)
$ErrorActionPreference = 'Stop'
if ($Repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw 'Repository must be owner/name.' }
$raw = & gh api "repos/$Repository/branches/main/protection"
if ($LASTEXITCODE -ne 0) { throw 'Cannot read main protection; auto-merge is blocked. Check authentication and repository permissions.' }
$rule = $raw | ConvertFrom-Json
if ($null -eq $rule -or $rule.enforce_admins.enabled -ne $true -or
    $rule.required_status_checks.strict -ne $true -or $null -eq $rule.required_pull_request_reviews -or
    $rule.allow_force_pushes.enabled -ne $false -or $rule.allow_deletions.enabled -ne $false) {
    throw 'main protection is incomplete.'
}
$policy = Get-Content (Join-Path $PSScriptRoot '../.github/main-protection.json') -Raw | ConvertFrom-Json
foreach ($check in $policy.required_status_checks.checks) {
    if (-not @($rule.required_status_checks.checks | Where-Object { $_.context -eq $check.context -and $_.app_id -eq $check.app_id }).Count) {
        throw "Missing GitHub Actions required check: $($check.context)"
    }
}
Write-Output 'PASS: main protection requires the configured GitHub Actions checks.'
