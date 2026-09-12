from server import api, principal, ROOT, os, FileResponse, HTTPException, JSONResponse
from fastapi import Request
PORTAL=os.environ['AUTO_PORTAL']
roles={'service':{'desk'},'manager':{'admin','after','review'},'technician':{'repair'}}
commands={'service':{'talk','create','reschedule','cancel'},'manager':{'claim','return_case','analyse','case','approve','reject','vehicle','capacity','tariff'},'technician':{'inspect_item','retry','inconclusive','arrive','observe','exclude','confirm','authorize','record','pass','fail','sign','escalate'}}
assert PORTAL in roles
@api.middleware('http')
async def workspace(request:Request,call_next):
    path=request.url.path
    if path.startswith(('/api/','/media/')):
        from fastapi.concurrency import run_in_threadpool
        try:u=await run_in_threadpool(principal,request)
        except HTTPException as e:return JSONResponse({'detail':e.detail},e.status_code)
        if u['role'] not in roles[PORTAL]:return JSONResponse({'detail':'凭据不属于此工作端'},403)
        if request.method=='POST':
            allowed=(PORTAL=='technician' and path.startswith('/media/')) or path in {'/api/'+x for x in commands[PORTAL]}
            if not allowed:return JSONResponse({'detail':'该操作不属于此工作端'},403)
    response=await call_next(request)
    if path=='/api/state':
        response.headers['X-Portal']=PORTAL
    return response
@api.get('/portal-info')
def info():
    return dict(name=PORTAL,preview=os.getenv('AUTO_DB')=='autopreview' and not os.getenv('DATABASE_URL'))

