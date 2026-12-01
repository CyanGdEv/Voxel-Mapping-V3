import json,tempfile,unittest
from pathlib import Path
from voxel_mapper.mapillary_acquisition import acquire,discover,download_thumbnail,bbox_check
class Response:
    def __init__(self,data=None,raw=b"",status=200):
        self.data=data;self.content=json.dumps(data).encode() if data is not None else raw
        self.status_code=status;self.headers={"Content-Type":"image/jpeg"}
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def json(self):return self.data
    def iter_content(self,n):yield self.content
class Session:
    def __init__(self,rows):self.rows=rows;self.calls=[]
    def get(self,url,**kwargs):
        self.calls.append((url,kwargs))
        if url.endswith("/images"):return Response({"data":self.rows})
        if "graph.mapillary.com" in url:return Response({"id":"1","thumb_1024_url":"https://images.fbcdn.net/sample.jpg"})
        return Response(raw=b"\xff\xd8test\xff\xd9")
def row(id,seq="a",lon=-1.89,pano=False):
    return {"id":id,"sequence":seq,"is_pano":pano,"computed_geometry":{"type":"Point","coordinates":[lon,52.99]},"creator":{"username":"contributor"}}
B=[-1.903,52.983,-1.88,52.995]
class MapillaryTests(unittest.TestCase):
    def test_bounds_filter_duplicate_and_no_token_in_report(self):
        s=Session([row("1"),row("1"),row("2",lon=-2),row("3",pano=True),row("4",seq=None)])
        r=discover(s,"secret-token",B,5)
        self.assertEqual(r["usable_count"],2)
        self.assertTrue(r["possibly_truncated"])
        self.assertFalse(r["registration_ready"])
        self.assertNotIn("secret-token",json.dumps(r))
        self.assertEqual(s.calls[0][1]["headers"]["Authorization"],"OAuth secret-token")
        with self.assertRaises(ValueError):bbox_check([0,0,1,1])
    def test_round_robin_download_cache_and_no_cdn_token(self):
        s=Session([row("1"),row("2"),row("3","b")])
        with tempfile.TemporaryDirectory() as d:
            r=acquire(s,"token",B,d,max_images=2)
            self.assertEqual(r["downloaded_images"],2)
            self.assertEqual({x["capture_group"] for x in r["images"] if "thumbnail" in x},{"mapillary:sequence:a","mapillary:sequence:b"})
            cdn=[kw for url,kw in s.calls if "fbcdn.net" in url]
            self.assertTrue(all("headers" not in kw for kw in cdn))
            calls=len(s.calls)
            m=download_thumbnail(s,"token","3",Path(d)/"photos")
            self.assertTrue(m["cached"]);self.assertEqual(len(s.calls),calls)
            self.assertNotIn("token",Path(d,"inventory.json").read_text())
    def test_missing_thumbnail_and_budget(self):
        class Missing(Session):
            def get(self,url,**kw):return Response({"id":"1"})
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(download_thumbnail(Missing([]),"t","1",d)["status"],"thumbnail_unavailable")
            with self.assertRaises(RuntimeError):download_thumbnail(Session([]),"t","1",d,max_bytes=3)
