"""Process-local transport bridge for the unchanged reconstruction sources."""
from contextlib import contextmanager
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from unittest.mock import patch
import requests
from .acquisition import BudgetExceeded

@contextmanager
def guard(acquisition,job,key,checkpoint=lambda:None):
    prepare=requests.Session.prepare_request;send=requests.adapters.HTTPAdapter.send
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
        checkpoint()
        if adapter.max_retries.total not in (0,False):raise BudgetExceeded('Unmetered transport retries are not permitted')
        host=(urlsplit(request.url).hostname or '').lower()
        if key and key in request.url:raise ValueError('Credential URL was blocked before transmission')
        if host!='api.os.uk' and request.headers.get('key'):raise ValueError('Credential redirect was blocked')
        provider='os-features-ngd' if host=='api.os.uk' else 'ea' if host.endswith('.data.gov.uk') else 'proj' if host=='cdn.proj.org' else host
        acquisition.reserve(provider,job)
        return send(adapter,request,*args,**kwargs)
    with patch.object(requests.Session,'prepare_request',prepared),patch.object(requests.adapters.HTTPAdapter,'send',sending):yield
