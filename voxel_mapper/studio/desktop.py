"""Native shell. Run `voxel-mapper-studio` after building frontend assets."""
import json
import multiprocessing as mp
import queue
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot, QStandardPaths
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from .acquisition import Acquisition, DEFAULTS
from .bedrock_storage import available as bedrock_available
from .preview_stream import metadata as preview_metadata, read_page as read_preview_page
from .jobs import worker, new_job_id, atomic_json, validate_request
from .regional_approval import live_enabled

class Bridge(QObject):
    event = Signal(str)
    result = Signal(str)
    navigate = Signal(str)
    page_changed = Signal(str)
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        from .settings import load as load_settings
        self.settings = load_settings(self.root)
        self.pool = ThreadPoolExecutor(max_workers=1)
        # Visible raster tiles are independent, cacheable requests. Keep them
        # out of the single-job control queue so a viewport can fill promptly.
        self.tile_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="VoxelMapperOSTile")
        self.init_pool = ThreadPoolExecutor(max_workers=1)
        self.key_pool = ThreadPoolExecutor(max_workers=1)
        self.texture_pool = ThreadPoolExecutor(max_workers=1)
        self.detail_pool=ThreadPoolExecutor(max_workers=1)
        self.detail_session=None;self.detail_pending=False
        self.process = None
        self.ctx = mp.get_context("spawn")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.timer.start(40)
        prefs = self.root / "preferences.json"
        preferences = json.loads(prefs.read_text()) if prefs.exists() else {}
        self.output = Path(preferences.get("output", str(self.root / "worlds")))
        self.output.mkdir(parents=True, exist_ok=True)
        self.last_search = 0
        self.job_dir = None
        self.regional_live_active=False

    def respond(self, call, value=None, error=None):
        self.result.emit(json.dumps({"id": call, "value": value, "error": error}))

    @Slot(str)
    def invoke(self, raw):
        call = json.loads(raw)
        ident, action, data = call["id"], call["action"], call.get("data", {})
        try:
            if self.regional_live_active and self.process and self.process.is_alive() and action in ("search","test_backend_sources","os_tile","test_os","save_key","settings","choose_output"):
                raise ValueError("Live regional generation owns the local acquisition budget. Finish or cancel it first.")
            if action == "workspace_page":
                page=data.get("page")
                if page not in ("dashboard","create","studio","library","sources","settings"):raise ValueError("Unknown workspace page")
                self.page_changed.emit(page);self.respond(ident,True)
            elif action == "init":
                # Capability discovery imports optional GIS/native modules and
                # scans local job history. Keep that work off Qt's UI thread.
                def initialize():
                    try:
                        value={"capabilities": {"bedrock_export": bedrock_available(), "regional_live_experimental":live_enabled(), "full_backend": __import__("voxel_mapper.studio.phase55",fromlist=["capabilities"]).capabilities()}, "settings": self.settings, "output": str(self.output), "history": self.history(), "usage": Acquisition(self.root / "cache", self.settings).usage()}
                        self.respond(ident,value)
                    except Exception as exc:self.respond(ident,error="Workspace is still loading. Try again in a moment.")
                self.init_pool.submit(initialize)
            elif action == "large_world_plan":
                def plan_large():
                    try:
                        from .large_world import from_wgs84
                        plan=from_wgs84(data.get("bbox"),self.root/"backend-cache"/"datum")
                        from .regional_resources import inspect_resources
                        result={k:v for k,v in plan.items() if k!="regions"}
                        result["resources"]=inspect_resources(plan,self.root,self.output)
                        self.respond(ident,result)
                    except Exception as exc:self.respond(ident,error=str(exc) if isinstance(exc,ValueError) else "Accurate large-area planning unavailable.")
                self.pool.submit(plan_large)
            elif action == "save_large_plan":
                from .large_world import from_wgs84
                plan=from_wgs84(data.get("bbox"),self.root/"backend-cache"/"datum")
                path,_=QFileDialog.getSaveFileName(None,"Save regional plan","","JSON plan (*.json)")
                if not path:self.respond(ident,None)
                else:
                    dest=Path(path)
                    if dest.suffix.lower()!=".json":raise ValueError("Choose a JSON plan file.")
                    # No overwrite: a plan is an immutable identity for existing packs.
                    with dest.open("x",encoding="utf-8") as stream:json.dump(plan,stream,indent=2)
                    self.respond(ident,{"saved":True,"regions":plan["region_count"]})
            elif action == "recover_regional":
                if self.process and self.process.is_alive():raise ValueError("A generation is already running")
                from .regional_recovery import descriptor
                from .regional_desktop import worker as regional_worker
                from .bedrock_storage import require_storage
                require_storage()
                folder=self.job_folder(data.get("id"))
                private,d,plan,manifest=descriptor(self.root,folder)
                live=d["engine"]=="regional-live"
                if live:
                    from .regional_budget import month
                    if not live_enabled() or d["approval"]["account_month"]!=month():
                        raise ValueError("Original live approval expired or the pilot is disabled. No new spend authorised.")
                    detail=f"Continue with the original approved total cap of £{d['approval']['job_cap_pence']/100:.2f}, including prior attempts. Check your current dashboard and close other clients. No budget is reset or increased; incomplete regions may need further requests."
                else:detail="Reuse the original prepared packs and verified regional checkpoints. No paid acquisition."
                from .regional_resources import require_resources,describe
                resources=require_resources(plan,private,folder,live=live)
                if QMessageBox.question(None,"Recover regional generation",detail+"\n\n"+describe(resources))!=QMessageBox.StandardButton.Yes:
                    self.respond(ident,None);return
                self.job_dir=folder
                self.events=self.ctx.Queue(maxsize=128);self.cancel=self.ctx.Event();self.pause=self.ctx.Event();self.terminal=False
                self.process=self.ctx.Process(target=regional_worker,args=(str(self.root),str(folder),str(private/"plan.json"),d["packs"],d["name"],self.events,self.cancel,self.pause,d["approval"],True))
                self.process.start();self.regional_live_active=live
                self.respond(ident,{"id":folder.name})
            elif action == "start_regional_live":
                if not live_enabled():raise ValueError("Experimental live pilot is not enabled in this installation.")
                if self.process and self.process.is_alive():raise ValueError("A generation is already running")
                from .regional_desktop import worker as regional_worker,validate_plan
                from .regional_approval import LIVE_MAX_AREA
                from .regional_dialog import approval_dialog
                from .large_world import from_wgs84
                from .phase55 import capabilities
                if not capabilities()["available"]:raise ValueError("Full backend dependencies unavailable.")
                plan=validate_plan(from_wgs84(data.get("bbox"),self.root/"backend-cache"/"datum"))
                if plan["area_m2"]>LIVE_MAX_AREA:raise ValueError("Live pilot is limited to 4 km²; offline assembly supports larger plans.")
                name=data.get("name","Regional world")
                if not isinstance(name,str) or not 1<=len(name)<=100:raise ValueError("Invalid world name.")
                from .regional_resources import require_resources,describe
                resources=require_resources(plan,self.root,self.output,live=True)
                if QMessageBox.question(None,"Local resource preflight",describe(resources))!=QMessageBox.StandardButton.Yes:
                    self.respond(ident,None);return
                approval=approval_dialog(self.root/"cache",plan,self.settings,self.parent())
                if approval is None:self.respond(ident,None);return
                self.job_dir=self.output/new_job_id()
                self.events=self.ctx.Queue(maxsize=128);self.cancel=self.ctx.Event();self.pause=self.ctx.Event();self.terminal=False
                self.process=self.ctx.Process(target=regional_worker,args=(str(self.root),str(self.job_dir),plan,None,name,self.events,self.cancel,self.pause,approval))
                self.process.start();self.regional_live_active=True
                self.respond(ident,{"id":self.job_dir.name})
            elif action == "start_regional":
                if self.process and self.process.is_alive():raise ValueError("A generation is already running")
                from .regional_desktop import worker as regional_worker,validate_plan
                from .regional_world import read_plan
                from .bedrock_storage import require_storage
                require_storage()
                path,_=QFileDialog.getOpenFileName(None,"Choose the exact saved regional plan","","JSON plan (*.json)")
                if not path:self.respond(ident,None);return
                if Path(path).stat().st_size>8*1024**2:raise ValueError("Regional plan exceeds the input budget.")
                plan=validate_plan(read_plan(path))
                packs=QFileDialog.getExistingDirectory(None,"Choose authorised private prepared regional packs")
                if not packs:self.respond(ident,None);return
                name=data.get("name","Regional world")
                if not isinstance(name,str) or not 1<=len(name)<=100:raise ValueError("Invalid world name.")
                from .regional_resources import require_resources,describe
                resources=require_resources(plan,self.root,self.output)
                if QMessageBox.question(None,"Experimental offline assembly",f"Build {plan['area_m2']/1e6:.3f} km² from {plan['region_count']} existing region packs? No paid acquisition. Confirm authorised private use of the source and derived world. A sampled surface overview will be attempted during verified assembly.\n\n{describe(resources)}")!=QMessageBox.StandardButton.Yes:
                    self.respond(ident,None);return
                self.job_dir=self.output/new_job_id()
                self.events=self.ctx.Queue(maxsize=128);self.cancel=self.ctx.Event();self.pause=self.ctx.Event();self.terminal=False
                self.process=self.ctx.Process(target=regional_worker,args=(str(self.root),str(self.job_dir),path,packs,name,self.events,self.cancel,self.pause))
                self.process.start();self.respond(ident,{"id":self.job_dir.name})
            elif action == "search":
                if time.monotonic() - self.last_search < 1:
                    raise ValueError("Wait a second before searching again")
                self.last_search = time.monotonic()
                def search():
                    try:
                        self.respond(ident, Acquisition(self.root / "cache", self.settings).search(data["query"]))
                    except Exception:
                        self.respond(ident, error="Search unavailable or request budget reached. Try again or select directly on the map.")
                self.pool.submit(search)
            elif action == "test_backend_sources":
                def test_backend():
                    try:
                        import keyring
                        from .backend_connections import test
                        self.respond(ident,test(Acquisition(self.root/"cache",self.settings),keyring.get_password("VoxelMapperStudio","os-data-hub")))
                    except Exception as exc:self.respond(ident,error=str(exc) if isinstance(exc,ValueError) else "Backend product checks failed; credentials were not logged.")
                self.pool.submit(test_backend)
            elif action in ("os_tile", "test_os"):
                def load_tile():
                    try:
                        from .os_maps import tile
                        self.respond(ident,tile(Acquisition(self.root/"cache",self.settings),*( (14,8186,5448) if action=="test_os" else (data["z"],data["x"],data["y"]) )))
                    except Exception as exc:
                        self.respond(ident,error=str(exc) if isinstance(exc,ValueError) else "OS connection failed; credentials were not logged.")
                self.tile_pool.submit(load_tile)
            elif action == "import_terrain":
                from .terrain import Terrain
                path,_=QFileDialog.getOpenFileName(None,"Choose British National Grid elevation","","ASCII elevation (*.asc)")
                if path:
                    if Path(path).stat().st_size>64000000:raise ValueError("Elevation file exceeds the 64 MB import limit")
                    text=Path(path).read_text();grid=Terrain(text)
                    (self.root/"terrain.asc").write_text(text)
                    self.respond(ident,{"resolution":grid.cell})
                else:self.respond(ident,None)
            elif action == "texture_pack":
                from .texture_packs import load_pack
                path,_=QFileDialog.getOpenFileName(None,"Choose your local Java resource pack or game JAR","","Java assets (*.zip *.jar)")
                self.respond(ident, load_pack(path) if path else None)
            elif action == "default_textures":
                def preload_textures():
                    try:
                        from .texture_packs import load_default_pack
                        self.respond(ident,load_default_pack())
                    except Exception:self.respond(ident,{})
                self.texture_pool.submit(preload_textures)
            elif action == "choose_output":
                directory = QFileDialog.getExistingDirectory(None, "Choose reconstruction folder", str(self.output))
                if directory:
                    self.output = Path(directory)
                    atomic_json(self.root / "preferences.json", {"output": directory})
                self.respond(ident, str(self.output))
            elif action in ("detail_open","detail_chunk","detail_close"):
                if self.detail_pending:raise ValueError("Detail reader busy.")
                if action!="detail_close" and self.process and self.process.is_alive():raise ValueError("Detail streaming is available after generation.")
                folder=self.job_folder(data.get("id")) if action=="detail_open" else None
                self.detail_pending=True
                def detail():
                    try:
                        from .detail_stream import DetailSession
                        if self.detail_session is None:self.detail_session=DetailSession()
                        if action=="detail_open":value=self.detail_session.open(self.root,folder)
                        elif action=="detail_chunk":value=self.detail_session.read(data.get("id"),data.get("x"),data.get("z"))
                        else:self.detail_session.close();value=True
                        error=None
                    except Exception:value=None;error="Verified world detail is unavailable. Check local archive, receipt and storage."
                    finally:self.detail_pending=False
                    self.respond(ident,value,error=error)
                self.detail_pool.submit(detail)
            elif action in ("preview_manifest", "preview_records"):
                folder = self.job_folder(data.get("id"))
                if action == "preview_manifest":
                    self.respond(ident, preview_metadata(folder))
                else:
                    self.respond(ident, read_preview_page(folder, data.get("offset"), data.get("limit",4096),data.get("compressed") is True))
            elif action == "reveal_job":
                job_id = data.get("id", "")
                if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{12}", job_id):
                    raise ValueError("Invalid reconstruction ID")
                folder = (self.output / job_id).resolve()
                if folder.parent != self.output.resolve() or not folder.is_dir():
                    raise ValueError("Reconstruction folder is unavailable")
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
                self.respond(ident, True)
            elif action == "start":
                if self.process and self.process.is_alive():
                    raise ValueError("A generation is already running")
                data.setdefault("engine","phase55")
                validate_request(data)
                self.job_dir = self.output / new_job_id()
                self.events = self.ctx.Queue(maxsize=128)
                self.cancel = self.ctx.Event()
                self.pause = self.ctx.Event()
                self.terminal = False
                self.process = self.ctx.Process(target=worker, args=(str(self.root), str(self.job_dir), data, self.events, self.cancel, self.pause, self.settings))
                self.process.start()
                self.respond(ident, {"id": self.job_dir.name})
            elif action in ("pause", "resume", "cancel"):
                if not self.process or not self.process.is_alive():
                    raise ValueError("No active generation")
                if action == "pause": self.pause.set()
                if action == "resume": self.pause.clear()
                if action == "cancel": self.cancel.set()
                self.respond(ident, True)
            elif action == "settings":
                updated = {**self.settings, **{key:value for key,value in data.items() if key in DEFAULTS}}
                for key, maximum in {"generation":10000,"daily":100000,"monthly":1000000,"retries":3,"cache_days":365,"spend_per_generation_pence":1000000,"spend_daily_pence":10000000}.items():
                    value = updated[key]
                    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
                        raise ValueError(f"Invalid {key} limit")
                updated["concurrency"] = 1
                updated["stop_at_budget"] = True
                self.settings = updated
                atomic_json(self.root / "settings.json", updated)
                self.respond(ident, updated)
            elif action == "portal":
                portals = {"os": "https://osdatahub.os.uk/", "osm": "https://www.openstreetmap.org/copyright"}
                if data.get("provider") not in portals:
                    raise ValueError("Unknown official portal")
                QDesktopServices.openUrl(QUrl(portals[data["provider"]]))
                self.respond(ident, True)
            elif action == "save_key":
                key=data.get("key","").strip()
                if not 8<=len(key)<=500:raise ValueError("Enter a valid key")
                def save():
                    try:
                        import keyring
                        backend=keyring.get_keyring()
                        if backend.priority<1 or not any(name in type(backend).__module__ for name in ("Windows","macOS","SecretService","kwallet")):
                            raise ValueError("Native credential vault unavailable. No key was saved.")
                        keyring.set_password("VoxelMapperStudio","os-data-hub",key)
                        self.respond(ident,"Key saved securely. Choose a product check when ready.")
                    except Exception as exc:self.respond(ident,error=str(exc) if isinstance(exc,ValueError) else "Credential vault is busy or unavailable; the key was not logged.")
                self.key_pool.submit(save)
            else:
                raise ValueError("Unknown desktop action")
        except Exception as exc:
            self.respond(ident, error=str(exc) if isinstance(exc, ValueError) else "Desktop operation failed; no credentials were logged.")

    def job_folder(self, job_id):
        if not isinstance(job_id,str) or not re.fullmatch(r"[0-9a-f]{12}",job_id):
            raise ValueError("Invalid reconstruction ID")
        folder=(self.output/job_id).resolve()
        if folder.parent!=self.output.resolve() or not folder.is_dir():
            raise ValueError("Reconstruction folder is unavailable")
        return folder

    def history(self):
        jobs = []
        for path in sorted(self.output.glob("*/job.json"), key=lambda p:p.stat().st_mtime, reverse=True)[:50]:
            try:
                item = json.loads(path.read_text())
                if item["status"] == "running" and (not self.job_dir or path.parent != self.job_dir or not self.process or not self.process.is_alive()):
                    item["status"] = "interrupted"
                item["path"] = str(path.parent)
                item["construction_available"] = (path.parent/"preview.json").is_file() and (path.parent/"placements.bin").is_file()
                if item.get("request",{}).get("engine") in ("regional-offline","regional-live"):
                    item["construction_available"] = item["construction_available"] and item.get("status")=="completed" and item.get("regional_preview_complete") is True
                    item["detail_available"] = item["construction_available"] and (path.parent/"regional.mcworld").is_file() and (path.parent/"export-validation.json").is_file()
                    from .regional_recovery import recoverable
                    item["recovery_available"] = item.get("status") in ("failed","cancelled","interrupted") and recoverable(self.root,path.parent)
                jobs.append(item)
            except (ValueError, OSError):
                continue
        return jobs

    def drain(self):
        if not self.process:
            return
        drained_empty = False
        for _ in range(8):
            try:
                event = self.events.get_nowait()
                if event["type"] in ("complete", "error", "cancelled"):
                    self.terminal = True
                    self.regional_live_active=False
                self.event.emit(json.dumps(event))
            except queue.Empty:
                drained_empty = True
                break
        if drained_empty and not self.process.is_alive() and not self.terminal:
            # Queue feeder can lag process exit; a dead worker with no terminal event
            # is reported after the event queue has drained on a subsequent tick.
            if getattr(self, "exit_seen", None) == self.process.pid:
                self.event.emit(json.dumps({"type":"error", "message":"Worker interrupted. Restart from World Library; cached acquisition is retained."}))
                self.terminal = True
            self.exit_seen = self.process.pid

    def close(self):
        if self.process and self.process.is_alive():
            self.cancel.set()
            self.process.join(2)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(2)
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.tile_pool.shutdown(wait=False, cancel_futures=True)
        # Queue close behind any current read; no DB handle shared with UI thread.
        self.detail_pool.submit(lambda:self.detail_session.close() if self.detail_session else None)
        self.detail_pool.shutdown(wait=False)

class Window(QObject):
    def __init__(self, root, assets):
        super().__init__()
        self.bridge = Bridge(root, self)
        from .browser_host import BrowserHost
        self.host = BrowserHost(assets, self.bridge, self)
        QApplication.instance().aboutToQuit.connect(self.close)

    def close(self):
        self.host.close()
        self.bridge.close()

def main():
    mp.freeze_support()
    app = QApplication(sys.argv)
    app.setApplicationName("VoxelMapperStudio")
    assets = Path(__file__).parent / "web"
    if not (assets / "index.html").exists():
        assets = Path(__file__).resolve().parents[2] / "studio/frontend/dist"
    if not (assets / "index.html").exists():
        raise SystemExit("Build frontend first: cd studio/frontend && npm ci && npm run build")
    root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    window = Window(root, assets)
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
