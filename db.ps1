param([switch]$WithPreview)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$bin=Join-Path $PWD 'node_modules\@embedded-postgres\windows-x64\native\bin'
$state=Join-Path $PWD '.private'
if(!(Test-Path $state)){
 New-Item -ItemType Directory $state|Out-Null
 icacls $state /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().Name):(OI)(CI)F" | Out-Null
 if($LASTEXITCODE -ne 0){throw 'ACL'}
}
if(!(Test-Path .private/pgpass)){[Guid]::NewGuid().ToString('N') | Set-Content -Encoding ascii .private/pgpass}
if(!(Test-Path .private/db/PG_VERSION)){
 & "$bin\initdb.exe" -D .private/db -U workshop -A scram-sha-256 --pwfile=.private/pgpass -E UTF8 --locale=C
 if($LASTEXITCODE -ne 0){throw 'initdb'}
}
if(!(Get-NetTCPConnection -State Listen -LocalPort 55471 -ErrorAction SilentlyContinue)){
 Start-Process "$bin\postgres.exe" -ArgumentList '-D .private/db -h 127.0.0.1 -p 55471' -WindowStyle Hidden -WorkingDirectory $PWD -RedirectStandardError "$state\postgres.log"
 for($i=0;$i -lt 30;$i++){Start-Sleep -Seconds 1; if(55471 -in [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port){break}}
}
& "$bin\pg_ctl.exe" status -D .private/db
if($LASTEXITCODE -ne 0){throw 'Local cluster unavailable'}
@"
import psycopg
from pathlib import Path
with psycopg.connect(host='127.0.0.1',port=55471,user='workshop',password=Path('.private/pgpass').read_text().strip(),dbname='postgres',autocommit=True) as c:
    import secrets
    from psycopg import sql
    pw=Path('.private/runtime')
    if not pw.exists():pw.write_text(secrets.token_hex(28))
    if not c.execute("select 1 from pg_roles where rolname='auto_runtime'").fetchone():
        c.execute(sql.SQL('create role auto_runtime login nosuperuser nocreatedb nocreaterole password {}').format(sql.Literal(pw.read_text().strip())))
    for db in ['autoservice','autoaccept'] + (['autopreview'] if '$WithPreview' == 'True' else []):
        if not c.execute('select 1 from pg_database where datname=%s',(db,)).fetchone():c.execute('CREATE DATABASE '+db)
        c.execute('alter database '+db+' owner to auto_runtime')
        with psycopg.connect(host='127.0.0.1',port=55471,user='workshop',password=Path('.private/pgpass').read_text().strip(),dbname=db,autocommit=True) as w:
            for name, in w.execute("select tablename from pg_tables where schemaname='public' and tableowner='workshop'").fetchall():w.execute(sql.SQL('alter table {} owner to auto_runtime').format(sql.Identifier(name)))
"@ | .venv/Scripts/python.exe -
if($LASTEXITCODE -ne 0){throw 'Database setup failed'}


