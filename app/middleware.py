"""Bound admin request bodies before parsing, including chunked requests."""
from starlette.responses import JSONResponse

class BodyLimitMiddleware:
    def __init__(self,app,limit=262144,upload_limit=10485760):
        self.app=app;self.limit=limit;self.upload_limit=upload_limit
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope['method'] not in ('POST','PUT'):
            return await self.app(scope,receive,send)
        max_size=self.upload_limit if scope.get('path')=='/api/admin/blog/upload' else self.limit
        chunks=[];size=0
        while True:
            event=await receive()
            if event['type']=='http.disconnect':return
            chunk=event.get('body',b'');size+=len(chunk)
            if size>max_size:
                return await JSONResponse({'detail':'Request too large'},status_code=413)(scope,receive,send)
            chunks.append(chunk)
            if not event.get('more_body',False):break
        delivered=False
        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered=True
                return {'type':'http.request','body':b''.join(chunks),'more_body':False}
            return await receive()
        await self.app(scope,bounded_receive,send)
