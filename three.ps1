$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if($env:DATABASE_URL){throw 'Preview requires isolated database'}
$env:AUTO_DB='autopreview'
$ports=[System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port
if(55471 -notin $ports){& "$PSScriptRoot/db.ps1"}
if(11439 -notin $ports -and (Test-Path 'D:\Ollama')){
 $env:OLLAMA_HOST='127.0.0.1:11439'
 $env:OLLAMA_MODELS='D:\Ollama'
 $env:OLLAMA_NO_CLOUD='1'
 $env:OLLAMA_NOPRUNE='1'
 Start-Process ollama -ArgumentList serve -WindowStyle Hidden
}
if(!(Test-Path .private/owner.key)){.venv/Scripts/python.exe -c "import secrets;print(secrets.token_urlsafe(36))" | Set-Content -Encoding ascii .private/owner.key}
$profiles=@(@('manager',18717,'admin'),@('technician',18718,'repair'),@('service',18716,'owner'))
foreach($entry in $profiles){
 $name,$port,$role=$entry
 $env:AUTO_PORTAL=$name
 $module=if($name -eq "service"){"owner:api"}else{"portals:api"}
 if($name -ne "service" -and !(Test-Path ".private/$name.key")){
 .venv/Scripts/python.exe core.py $role "preview-$name" | Set-Content -Encoding ascii ".private/$name.key"
 if($LASTEXITCODE -ne 0){throw 'Role setup failed'}
 }
 if($port -notin $ports){
 Start-Process .venv/Scripts/python.exe -ArgumentList "-m uvicorn $module --host 127.0.0.1 --port $port --no-access-log" -WorkingDirectory $PWD -WindowStyle Hidden -RedirectStandardError "$PWD/.private/$name.log"
 }
}
Start-Sleep 4
foreach($entry in $profiles){
 $name,$port,$role=$entry
 $url="http://127.0.0.1:$port/"
 $info=Invoke-RestMethod ($url+'portal-info')
 if(!$info.preview -or $info.name -ne $name){throw 'Incorrect workspace'}
 if($name -eq 'service'){
   if($info.scope -ne 'owner'){throw 'Wrong service'}
   $name='owner'
 }
 if($args -notcontains '-NoBrowser'){Start-Process ($url+'#'+(Get-Content ".private/$name.key" -Raw).Trim())}
}
