$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if(!(Test-Path .private/local.key)){throw 'Local account has not been provisioned'}
$token=(Get-Content .private/local.key -Raw).Trim()
Start-Process ("http://127.0.0.1:18711/#"+$token)
