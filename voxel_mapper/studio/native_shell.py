"""Native Qt workspace chrome; embedded map/3D content remains transitional.

No backend reimplementation, provider access, or simulated progress.
"""
import json
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QAction,QIcon,QPainter,QPixmap,QColor,QPolygonF,QKeySequence
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QVBoxLayout,QLabel,QToolButton,
    QButtonGroup,QFrame,QDockWidget,QFormLayout,QProgressBar,QStyle,QSizePolicy)

PAGES=(("dashboard","Home","SP_DirHomeIcon"),("create","New world","SP_FileDialogNewFolder"),
       ("studio","Build view","SP_ComputerIcon"),("library","My worlds","SP_DirIcon"),
       ("sources","World data","SP_DriveHDIcon"),("settings","Settings","SP_FileDialogDetailedView"))

STYLE="""
QMainWindow { background:#11171e; color:#e4eaf0; }
QMenuBar,QMenu { background:#1a222b; color:#e4eaf0; }
QMenuBar::item:selected,QMenu::item:selected { background:#344751; color:white; }
QMenu::item:disabled { color:#707d87; }
QFrame#workspaceRail { background:#17212a; border-right:1px solid #303d46; }
QLabel#brandTitle { font-size:17px; font-weight:700; color:#f2f5f7; }
QLabel#brandSub,QLabel#sectionLabel { color:#9caeb9; font-size:11px; }
QToolButton#workspacePage { color:#becbd4; background:transparent; border:1px solid transparent; text-align:left; padding:9px; border-radius:4px; font-size:13px; }
QToolButton#workspacePage:hover { background:#253541; }
QToolButton#workspacePage:checked { color:#c9fa8d; background:#293e31; border:1px solid #527c48; }
QToolButton:focus { border:1px solid #9cdb5b; }
QToolButton#jobControl { color:#e0eaf0; background:#273642; border:1px solid #40515c; border-radius:4px; padding:7px; }
QToolButton#jobControl:disabled { color:#77838c; background:#1c262e; border-color:#303b43; }
QStatusBar { background:#19232c; color:#b5c8d4; }
QDockWidget { color:#d9e6ee; background:#1b2630; }
QDockWidget::title { background:#283945; padding:8px; }
QWidget#monitorBody { background:#1b2630; color:#d9e6ee; }
QLabel#monitorStage { color:#c9fa8d; font-weight:600; }
QProgressBar { background:#263542; color:#edf4f7; border:1px solid #465561; text-align:center; }
QProgressBar::chunk { background:#86bd46; }
"""

def brand_icon():
    """Original, pixel-stepped globe mark; no Minecraft assets."""
    pix=QPixmap(64,64);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing,False)
    p.setPen(Qt.PenStyle.NoPen)
    def poly(points,color):
        p.setBrush(QColor(color));p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in points]))
    poly([(32,3),(58,18),(58,46),(32,61),(6,46),(6,18)],"#173e63")
    poly([(32,3),(58,18),(32,33),(6,18)],"#62b7e9")
    poly([(6,18),(32,33),(32,61),(6,46)],"#297baa")
    poly([(32,33),(58,18),(58,46),(32,61)],"#1f5c8b")
    poly([(32,8),(44,15),(37,19),(28,14),(19,19),(12,15)],"#a5df58")
    poly([(10,22),(20,28),(20,37),(29,42),(29,51),(10,40)],"#82c54b")
    poly([(36,35),(47,29),(47,36),(54,32),(54,42),(45,47),(45,54),(36,59)],"#9bd956")
    p.end()
    return QIcon(pix)

class NativeShell:
    def __init__(self,window,view,bridge):
        self.window=window;self.bridge=bridge;self.view=view
        self.current_page="create";self.call=-1;self.last_pid=None;self.stage="Ready"
        window.setStyleSheet(STYLE);window.setWindowIcon(brand_icon())
        window.setMinimumSize(780,560)
        central=QWidget();layout=QHBoxLayout(central);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        rail=QFrame();rail.setObjectName("workspaceRail");rail.setFixedWidth(184)
        sidebar=QVBoxLayout(rail);sidebar.setContentsMargins(12,20,12,12);sidebar.setSpacing(8)
        brand=QHBoxLayout();logo=QLabel();logo.setPixmap(brand_icon().pixmap(38,38));brand.addWidget(logo)
        words=QVBoxLayout();title=QLabel("VOXEL MAPPER");title.setObjectName("brandTitle");title.setStyleSheet("font-size:12px")
        sub=QLabel("S T U D I O");sub.setObjectName("brandSub");words.addWidget(title);words.addWidget(sub);words.setSpacing(1)
        brand.addLayout(words);sidebar.addLayout(brand);sidebar.addSpacing(24)
        header=QLabel("WORKSPACE");header.setObjectName("sectionLabel");sidebar.addWidget(header)
        self.buttons={};self.nav_actions={};self.group=QButtonGroup(rail);self.group.setExclusive(True)
        menu=window.menuBar().addMenu("&Workspace")
        for index,(page,label,standard) in enumerate(PAGES,1):
            icon=window.style().standardIcon(getattr(QStyle.StandardPixmap,standard))
            button=QToolButton(rail);button.setObjectName("workspacePage");button.setText(label);button.setIcon(icon)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setCheckable(True);button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            button.setAccessibleName(label);button.clicked.connect(lambda checked=False,p=page:self.navigate(p))
            self.group.addButton(button);sidebar.addWidget(button);self.buttons[page]=button
            action=QAction(icon,label,window);action.setShortcut(QKeySequence(f"Ctrl+{index}"))
            action.triggered.connect(lambda checked=False,p=page:self.navigate(p));menu.addAction(action);self.nav_actions[page]=action
        menu.addSeparator();quit_action=menu.addAction("Exit");quit_action.triggered.connect(window.close)
        sidebar.addStretch()
        self.connection=QLabel("Local engine · ready");self.connection.setObjectName("brandSub");self.connection.setWordWrap(True);sidebar.addWidget(self.connection)
        version=QLabel("Development preview");version.setObjectName("sectionLabel");sidebar.addWidget(version)
        layout.addWidget(rail);layout.addWidget(view,1);window.setCentralWidget(central)
        self.buttons["create"].setChecked(True)
        self.monitor=QDockWidget("Generation monitor",window);self.monitor.setObjectName("GenerationMonitor")
        self.monitor.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea|Qt.DockWidgetArea.RightDockWidgetArea)
        body=QWidget();body.setObjectName("monitorBody");body.setMinimumWidth(230)
        monitor=QVBoxLayout(body);monitor.setContentsMargins(14,14,14,14)
        self.stage_label=QLabel("Ready");self.stage_label.setObjectName("monitorStage");self.stage_label.setWordWrap(True);monitor.addWidget(self.stage_label)
        self.progress=QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);self.progress.setTextVisible(False);monitor.addWidget(self.progress)
        form=QFormLayout();self.values={}
        for key,label in (("records","Verified / written blocks"),("chunks","Chunks reported"),("elapsed","Elapsed"),("budget","Locally reserved")):
            value=QLabel("—");value.setWordWrap(True);form.addRow(label,value);self.values[key]=value
        monitor.addLayout(form)
        self.controls={};build=window.menuBar().addMenu("&Build")
        for name,label in (("pause","Request pause"),("resume","Resume"),("cancel","Cancel build")):
            action=QAction(label,window);action.setEnabled(False)
            action.triggered.connect(lambda checked=False,n=name:self.command(n));build.addAction(action)
            button=QToolButton(body);button.setText(label);button.setObjectName("jobControl");button.setEnabled(False)
            button.clicked.connect(lambda checked=False,n=name:self.command(n));monitor.addWidget(button)
            self.controls[name]=(button,action)
        monitor.addStretch();self.monitor.setWidget(body);window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,self.monitor);self.monitor.hide()
        view_menu=window.menuBar().addMenu("&View");view_menu.addAction(self.monitor.toggleViewAction())
        self.status=QLabel("Local engine ready");window.statusBar().addWidget(self.status,1)
        window.statusBar().addPermanentWidget(QLabel("1:1 metric reconstruction"))
        bridge.page_changed.connect(self.select);bridge.event.connect(self.on_event);bridge.result.connect(self.on_result)
        self.timer=QTimer(window);self.timer.timeout.connect(self.refresh);self.timer.start(200)

    def navigate(self,page):
        if page not in self.buttons:return
        self.select(page);self.bridge.navigate.emit(page)

    def select(self,page):
        if page in self.buttons:
            self.current_page=page;self.buttons[page].setChecked(True)

    def command(self,action):
        if action not in self.controls:return
        self.call-=1;self.bridge.invoke(json.dumps({"id":self.call,"action":action,"data":{}}))

    def on_result(self,raw):
        data=json.loads(raw)
        if isinstance(data.get("id"),int) and data["id"]<0:
            self.window.statusBar().showMessage(data.get("error") or "Engine control requested; awaiting acknowledgement.",5000)

    def refresh(self):
        process=self.bridge.process
        active=bool(process and process.is_alive() and not getattr(self.bridge,"terminal",False))
        if active and process.pid!=self.last_pid:
            self.last_pid=process.pid
            for label in self.values.values():label.setText("—")
            self.set_stage("Preparing local generation")
        for pair in self.controls.values():
            for control in pair:control.setEnabled(active)
        self.progress.setRange(0,0 if active else 1)
        if not active:self.progress.setValue(1 if self.stage=="World validated" else 0)
        self.connection.setText("Local engine · building" if active else "Local engine · ready")

    def set_stage(self,stage):
        self.stage=stage;self.stage_label.setText(stage);self.status.setText(stage)

    def on_event(self,raw):
        event=json.loads(raw);kind=event.get("type")
        if event.get("stage"):self.set_stage(str(event["stage"]))
        if "elapsed" in event:self.values["elapsed"].setText(f'{event["elapsed"]} s')
        if kind=="blocks":
            self.values["records"].setText(f'{event.get("records",0):,}')
            self.values["chunks"].setText(f'{event.get("chunks_touched",0):,}')
        if kind=="export":
            self.values["records"].setText(f'{event.get("blocks_written",0):,}')
            self.values["chunks"].setText(f'{event.get("chunks_written",0):,}')
        if kind=="regional_budget":
            self.values["budget"].setText(f'£{event["budget"]["job_reserved_pence"]/100:.2f} (estimate)')
        if kind=="complete":
            self.set_stage("World validated" if event.get("native_export") else "Evidence saved")
        elif kind=="error":self.set_stage("Build stopped — "+str(event.get("message","Check build details")))
        elif kind=="cancelled":self.set_stage("Build cancelled")
