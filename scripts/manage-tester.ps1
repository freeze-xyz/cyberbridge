<#
.SYNOPSIS
Invite or revoke one beta tester. Testers use fictional business data only.
.DESCRIPTION
Invite: creates an email-verified Cognito user. Cognito emails a temporary password. The tester creates a
business workspace at first sign-in, which creates the DynamoDB membership transactionally for that identity only.
Revoke: disables the user, revokes refresh tokens and sets the DynamoDB membership inactive. The membership check
runs on every request, so access ends immediately even while a one-hour access token is still valid.
Without -Execute the script prints the commands only.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[^@\s]+@[^@\s]+\.[^@\s]+$')][string]$Email,
    [switch]$Revoke,
    [string]$StackName = 'cyberbridge-beta',
    [string]$Region = 'ap-southeast-5',
    [string]$ProfileName = 'sandbox',
    [switch]$Execute
)
$ErrorActionPreference = 'Stop'
if ($Region -ne 'ap-southeast-5') { throw 'This beta uses only ap-southeast-5.' }
$common = @('--region', $Region, '--profile', $ProfileName)
function Invoke-Aws([string[]]$Arguments, [switch]$Capture) {
    Write-Host "> aws $($Arguments -join ' ')"
    if (-not $Execute) { return $null }
    $output = & aws @Arguments @common
    if ($LASTEXITCODE -ne 0) { throw "aws failed with exit code $LASTEXITCODE" }
    if ($Capture) { return $output }
}
function Get-Output([string]$Key) {
    $value = Invoke-Aws @('cloudformation', 'describe-stacks', '--stack-name', $StackName, '--query',
        "Stacks[0].Outputs[?OutputKey=='$Key'].OutputValue | [0]", '--output', 'text') -Capture
    return $(if ($Execute) { $value } else { "<$Key>" })
}
$pool = Get-Output 'UserPoolId'
if (-not $Revoke) {
    Invoke-Aws @('cognito-idp', 'admin-create-user', '--user-pool-id', $pool, '--username', $Email,
        '--user-attributes', "Name=email,Value=$Email", 'Name=email_verified,Value=true',
        '--desired-delivery-mediums', 'EMAIL') | Out-Null
    return
}
$table = Get-Output 'BusinessDataTableName'
$sub = Invoke-Aws @('cognito-idp', 'admin-get-user', '--user-pool-id', $pool, '--username', $Email, '--query',
    "UserAttributes[?Name=='sub'].Value | [0]", '--output', 'text') -Capture
$issuer = "https://cognito-idp.$Region.amazonaws.com/$pool"
# The same derivation as cyberbridge.platform.lambda_api.identity: sha256(issuer NUL subject), first 56 hex characters.
$hash = [Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes("$issuer`0$sub"))
$actor = 'actor-' + ([BitConverter]::ToString($hash).Replace('-', '').ToLowerInvariant().Substring(0, 56))
$temp = New-TemporaryFile
$values = New-TemporaryFile
try {
    '{":off":{"BOOL":false}}' | Set-Content -LiteralPath $values -Encoding ascii
    @{pk = @{S = "ACTOR#$actor"}; sk = @{S = 'MEMBERSHIP'}} | ConvertTo-Json -Compress | Set-Content -LiteralPath $temp -Encoding ascii
    Invoke-Aws @('dynamodb', 'update-item', '--table-name', $table, '--key', "file://$temp", '--update-expression', 'SET active = :off',
        '--condition-expression', 'attribute_exists(pk)', '--expression-attribute-values', "file://$values") | Out-Null
} finally {
    Remove-Item -LiteralPath $temp, $values -Force -ErrorAction SilentlyContinue
}
Invoke-Aws @('cognito-idp', 'admin-user-global-sign-out', '--user-pool-id', $pool, '--username', $Email) | Out-Null
Invoke-Aws @('cognito-idp', 'admin-disable-user', '--user-pool-id', $pool, '--username', $Email) | Out-Null
