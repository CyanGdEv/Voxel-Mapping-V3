"""Process-local transport bridge for the unchanged reconstruction sources."""
from contextlib import contextmanager
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from unittest.mock import patch
import requests
import threading

class TransportState:
    def __init__(self):self.error=None;self.lock=threading.Lock()
    def block(self,error):
        with self.lock:
            if self.error is None:self.error=(type(error),str(error))
    def check(self):
        if self.error:raise self.error[0](self.error[1])
from .acquisition import BudgetExceeded

@contextmanager
def guard(acquisition,job,key,checkpoint=lambda:None,*,validate_paid=None):
    prepare=requests.Session.prepare_request;send=requests.adapters.HTTPAdapter.send;state=TransportState()
    def prepared(session,request):
        parts=urlsplit(request.url);query=parse_qsl(parts.query,keep_blank_values=True)
        params=list(request.params.items()) if isinstance(request.params,dict) else list(request.params or [])
        credentials=[v for k,v in query+params if k.lower() in ('key','apikey','api_key')]
        host=(parts.hostname or '').lower()
        if credentials and (host!='api.os.uk' or parts.scheme!='https' or any(v!=key for v in credentials)):
            raise ValueError('Credentialed request to an unexpected service was blocked')
        if host=='api.os.uk':
            if parts.scheme!='https' or not parts.path.startswith('/features/'):
                raise ValueError('Unexpected OS reconstruction endpoint was blocked')
            request.url=urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode([(k,v) for k,v in query if k.lower() not in ('key','apikey','api_key')]),parts.fragment))
            request.params=[(k,v) for k,v in params if k.lower() not in ('key','apikey','api_key')]
            request.headers={**(request.headers or {}),'key':key}
        return prepare(session,request)
    def sending(adapter,request,*args,**kwargs):
        state.check();checkpoint()
        if adapter.max_retries.total not in (0,False):raise BudgetExceeded('Unmetered transport retries are not permitted')
        host=(urlsplit(request.url).hostname or '').lower()
        if key and key in request.url:raise ValueError('Credential URL was blocked before transmission')
        if host!='api.os.uk' and request.headers.get('key'):raise ValueError('Credential redirect was blocked')
        provider='os-features-ngd' if host=='api.os.uk' else 'ea' if host.endswith('.data.gov.uk') else 'natural-england' if host.endswith(('.arcgis.com','.arcgisonline.com')) or 'environment.data.gov.uk' in host else 'proj' if host=='cdn.proj.org' else host
        path=urlsplit(request.url).path.lower()
        query=dict(parse_qsl(urlsplit(request.url).query,keep_blank_values=True))
        # Conservative local estimate at the published OS Premium transaction
        # rate. Metadata/capability requests are not feature transactions.
        paid_os=(host=='api.os.uk' and ('/items' in path or (path.endswith('/wfs') and query.get('request','').lower()=='getfeature')))
        try:
            if validate_paid is not None and host=='api.os.uk':validate_paid(request)
            acquisition.reserve(provider,job,cost_millipence=19000 if paid_os else 0)
        except (BudgetExceeded,ValueError) as error:state.block(error);raise
        response=send(adapter,request,*args,**kwargs)
        if host=='api.os.uk' and response.status_code in (401,403,429):
            error=ValueError('OS dataset authentication, permissions or provider quota blocked acquisition. No reduced-data output will be published.')
            state.block(error);raise error
        return response
    with patch.object(requests.Session,'prepare_request',prepared),patch.object(requests.adapters.HTTPAdapter,'send',sending):yield state
