<#
.SYNOPSIS
Build and deploy the CyberBridge authenticated beta to the AWS sandbox (ap-southeast-5).
.DESCRIPTION
Without -Execute the script only prints the commands it would run. With -Execute it signs nothing in for you:
run `aws sso login --profile sandbox` first. It never creates access keys and never invokes Bedrock.
SAM asks you to review the change set before each deployment.
#>
[CmdletBinding()]
param(
    [string]$StackName = 'cyberbridge-beta',
    [string]$Region = 'ap-southeast-5',
    [string]$ProfileName = 'sandbox',
    [switch]$Execute
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:SAM_CLI_TELEMETRY = '0'
if ($Region -ne 'ap-southeast-5') { throw 'This beta deploys only to ap-southeast-5.' }
if ($StackName -notmatch '^[a-z][a-z0-9-]{2,30}$' -or $StackName -match 'aws|amazon|cognito') {
    throw 'Use a lowercase stack name of 3 to 31 characters without aws, amazon or cognito (it names the Cognito domain).'
}
function Invoke-Step([string]$Tool, [string[]]$Arguments, [switch]$Capture) {
    Write-Host "> $Tool $($Arguments -join ' ')"
    if (-not $Execute) { return $null }
    $output = & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Tool failed with exit code $LASTEXITCODE" }
    if ($Capture) { return $output }
}
function Get-Outputs {
    $json = Invoke-Step 'aws' @('cloudformation', 'describe-stacks', '--stack-name', $StackName, '--region', $Region,
        '--profile', $ProfileName, '--query', 'Stacks[0].Outputs', '--output', 'json') -Capture
    $map = @{}
    foreach ($item in ($json | ConvertFrom-Json)) { $map[$item.OutputKey] = $item.OutputValue }
    return $map
}
function Deploy([string]$SiteDomain) {
    # Every parameter is passed explicitly: SAM keeps earlier values for parameters it is not given.
    $overrides = @('EnableSyntheticAi=false', 'AiInputRate=1', 'AiOutputRate=5')
    if ($SiteDomain) { $overrides = @("SiteDomain=$SiteDomain") + $overrides }
    Invoke-Step 'sam' (@('deploy', '--stack-name', $StackName, '--region', $Region, '--profile', $ProfileName,
        '--capabilities', 'CAPABILITY_IAM', '--resolve-s3', '--no-fail-on-empty-changeset', '--parameter-overrides') + $overrides) | Out-Null
}
# 1. Confirm the sandbox account before changing anything.
Invoke-Step 'aws' @('sts', 'get-caller-identity', '--profile', $ProfileName, '--region', $Region, '--query', 'Account', '--output', 'text') | Out-Null
# 2. Local checks and a test-free build.
Invoke-Step 'sam' @('validate', '--lint', '--template-file', 'template.yaml', '--region', $Region) | Out-Null
Invoke-Step 'sam' @('build', '--no-cached', '--template-file', 'template.yaml') | Out-Null
# 3. First pass. Reuse the known CloudFront domain when the stack already exists.
$siteDomain = ''
if ($Execute) {
    aws cloudformation describe-stacks --stack-name $StackName --region $Region --profile $ProfileName 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $siteDomain = (Get-Outputs)['SiteDomain'] }
}
Deploy $siteDomain
# 4. Second pass: Cognito accepts sign-in redirects only for the real CloudFront domain.
if ($Execute) {
    $outputs = Get-Outputs
    if ($outputs['SiteDomain'] -ne $siteDomain) { Deploy $outputs['SiteDomain']; $outputs = Get-Outputs }
} else {
    Write-Host '> (second sam deploy with SiteDomain=<SiteDomain output> when the first pass created the distribution)'
    $outputs = @{SiteBucketName = '<SiteBucketName>'; DistributionId = '<DistributionId>'; CognitoDomain = '<CognitoDomain>'
                 UserPoolClientId = '<UserPoolClientId>'; SiteUrl = '<SiteUrl>'; HealthUrl = '<HealthUrl>'}
}
# 5. Upload the static site, then its public sign-in settings. These values are not secrets.
$config = [ordered]@{mode = 'production'; cognitoDomain = $outputs['CognitoDomain']
                     clientId = $outputs['UserPoolClientId']; scope = 'cyberbridge/workspace'} | ConvertTo-Json -Compress
$configFile = Join-Path ([IO.Path]::GetTempPath()) "cyberbridge-config-$PID.json"
try {
    if ($Execute) { [IO.File]::WriteAllText($configFile, $config, (New-Object Text.UTF8Encoding($false))) }
    $bucket = "s3://$($outputs['SiteBucketName'])/"
    Invoke-Step 'aws' @('s3', 'sync', 'frontend/', $bucket, '--delete', '--exclude', 'config.json', '--cache-control', 'no-cache',
        '--region', $Region, '--profile', $ProfileName) | Out-Null
    Invoke-Step 'aws' @('s3', 'cp', $configFile, "${bucket}config.json", '--content-type', 'application/json',
        '--cache-control', 'no-cache', '--region', $Region, '--profile', $ProfileName) | Out-Null
} finally {
    Remove-Item -LiteralPath $configFile -Force -ErrorAction SilentlyContinue
}
Invoke-Step 'aws' @('cloudfront', 'create-invalidation', '--distribution-id', $outputs['DistributionId'], '--paths', '/*',
    '--profile', $ProfileName) | Out-Null
# 6. Smoke tests that need no sign-in. An unauthenticated API call must be refused.
if ($Execute) {
    $site = $outputs['SiteUrl']
    foreach ($check in @(@{Url = $site; Expect = 200}, @{Url = "${site}api/session"; Expect = 401}, @{Url = $outputs['HealthUrl']; Expect = 200})) {
        $status = & curl.exe -s -o NUL -w '%{http_code}' --max-time 20 $check.Url
        Write-Host ("{0} -> {1} (expected {2})" -f $check.Url, $status, $check.Expect)
    }
    Write-Host "Site: $site"
}
