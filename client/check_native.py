import ctypes as c, time
from ctypes import wintypes as w
from pathlib import Path
from PySide6.QtWidgets import QApplication, QWidget
from evetech.ui.screenshot import ScreenshotTool, RegionPicker
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QLabel, QMessageBox
from threading import Thread
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json, subprocess
records=[]
class MockAI(BaseHTTPRequestHandler):
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        records.append(body["messages"])
        print("AI request",len(records),"turns",len(records[-1]))
        result={"choices":[{"finish_reason":"stop","message":{"content":"A is 12. B is 18. The difference is 6." if len(records)==1 else "18 minus 12 equals 6."}}]}
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())
server=ThreadingHTTPServer(("127.0.0.1",0),MockAI)
Thread(target=server.serve_forever,daemon=True).start()
config=lambda:AIConfig("http://127.0.0.1:%s/v1/chat/completions"%server.server_port,"test-vision")

from evetech.desktop_goose import DesktopGoose, AIConfig
from PIL import ImageGrab
class Under(QWidget):
    count=0
    def mousePressEvent(self,event):
        self.count+=1
        print("Underneath received press",event.position())
app=QApplication([])
u=c.windll.user32
old_motion=w.BOOL()
assert u.SystemParametersInfoW(0x1042,0,c.byref(old_motion),0)
print("Previous client animation setting",old_motion.value)
assert u.SystemParametersInfoW(0x1043,0,c.c_void_p(1),0)
check=w.BOOL()
assert u.SystemParametersInfoW(0x1042,0,c.byref(check),0) and check.value
under=Under()
under.setWindowTitle("Foreground document")
under.setStyleSheet("background:#191919")
for i, (col, entry) in enumerate([("#f8b92f","A     12"),("#a7e2c4","B     18")]):
    box=QLabel(entry,under)
    box.setGeometry(80,100+i*210,312,150)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.setStyleSheet("font: bold 54px Arial; color:#171717;border-radius:16px; background:"+col)
under.showMaximized()
under.activateWindow()
# Only the three runtime files SHA-256 matched to our verified official ZIP.
import hashlib, urllib.request, os
stock=Path(os.environ['RUNNER_TEMP'])/'stock'
for name,expected in {
    "GooseDesktop.exe":"943fd1ea44266c5d7fa02f2b292db095a4e6ba8027a1f6c73fd60d1165e63aff",
    "GooseModdingAPI.dll":"efa31df7ab1394092395365805f913dd023cdcd21796603f133641524fb9ad79",
    "Assets/Sound/NotEmbedded/Honk1.mp3":"56a240ddfbb494a6cb5c02a1271b5cc9a79217c53b481d9d3240b4973808d65b",
}.items():
    url='https://raw.githubusercontent.com/NguyAnhQuan/DesktopGoose/a50eaa175e6b48d7b421368358d7d60e358cc453/'+name
    data=urllib.request.urlopen(url,timeout=15).read(500000)
    if hashlib.sha256(data).hexdigest()!=expected: raise ValueError(name)
    dest=stock/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)

print("Verified original desktop goose")
subprocess.run(["test-input/Smoke.exe"],check=True,timeout=30)
goose=DesktopGoose({'desktop_goose_folder':str(stock),'desktop_goose_enabled':'1','desktop_goose_debug_always_show':'1','touch_keyboard_enabled':'0'},config,executable=Path('test-input/EveTechGoose.exe').resolve())
goose.status.connect(print)
tool=goose.shots.tool=ScreenshotTool(config,lambda:None,print)
def wait(ms):
    limit=time.monotonic()+ms/1000
    while time.monotonic()<limit:
        app.processEvents()
        time.sleep(.007)
def windows():
    rows=[]
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        pid=w.DWORD()
        u.GetWindowThreadProcessId(h,c.byref(pid))
        if pid.value and pid.value==goose.process.processId() and u.IsWindowVisible(h):
            r=w.RECT()
            title=c.create_unicode_buffer(120)
            u.GetWindowTextW(h,title,120)
            u.GetWindowRect(h,c.byref(r))
            rows.append((h,title.value,r.left,r.top,r.right-r.left,r.bottom-r.top))
        return True
    u.EnumWindows(visit,0)
    return rows
def ready():
    for h,t,*_ in windows():
        if t=='Mod Enabler Warning':
            u.PostMessageW(h,0x111,6,0)
    return goose._ready
def until(fn,timeout=10):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        wait(40)
        val=fn()
        if val: return val
    raise RuntimeError(str(fn)+str(windows()))
def point():
    for h,title,x,y,width,height in windows():
        if width==height==192 and 55<x+96<u.GetSystemMetrics(0)-55 and 60<y+96<u.GetSystemMetrics(1)-80:
            return x+96,y+96
def chat():
    return next((r for r in windows() if r[1]=='EveTech · Ask Goose'),None)
def click(x,y):
    u.SetCursorPos(x,y)
    u.mouse_event(2,0,0,0,0)
    u.mouse_event(4,0,0,0,0)
    wait(450)
def button(dx,dy):
    _,_,x,y,_,_=until(chat)
    click(x+dx,y+dy)
def select(n):
    button(70,34)
    picker=until(lambda: tool.dialog if isinstance(tool.dialog,RegionPicker) else None)
    print("Picking",n,"with bubble",chat())
    assert not chat()
    x,y=65,110+n*210
    u.SetCursorPos(x,y)
    u.mouse_event(2,0,0,0,0)
    wait(80)
    u.SetCursorPos(x+340,y+184)
    wait(80)
    u.mouse_event(4,0,0,0,0)
    wait(120)
    assert picker.confirm.isEnabled(),picker.region
    frames=[]
    if n:
        u.SetCursorPos(11,55)
        import mss
        from PIL import Image
        from threading import Event
        recording=Event()
        def record():
            with mss.mss() as device:
                crops={"left":40,"top":294,"width":885,"height":421}
                clock=time.monotonic
                start=clock()
                while clock()-start<.8:
                    stamp=clock()
                    frames.append((stamp,device.grab(crops)))
                    recording.set()
                    time.sleep(max(0,.014-clock()+stamp))
        thread=Thread(target=record,daemon=True)
        thread.start()
        assert recording.wait(4)
        wait(110)
    picker.confirm.click()
    t=time.monotonic()
    samples=[]
    while time.monotonic()-t < .48:
        wait(5)
        for _,name,x,y,w1,h1 in windows():
            if not name and w1<500 and h1<350:
                samples.append([int((time.monotonic()-t)*1000),x,y,w1,h1])
    print("FRAME",n,samples[::2])
    sizes={w for t,x,y,w,h in samples}
    assert len(sizes)>5,sizes
    if n:
        import base64
        thread.join(timeout=3)
        stamps=[round(100*(t-frames[0][0])) for t,_ in frames]
        duration=[max(10,10*(b-a)) for a,b in zip(stamps,stamps[1:])]+[1500]
        duration[0]+=700
        frames=[Image.frombytes("RGB",snap.size,snap.bgra,"raw","BGRX") for _,snap in frames]
        frames[0].save("capture.gif",save_all=True,append_images=frames[1:],duration=duration,loop=0)
        data=base64.b64encode(Path("capture.gif").read_bytes()).decode()
        print("Captured",len(frames),"frames")
        if len(data)<850000:
            for a in range(0,len(data),4000):
                print("CLIP "+data[a:a+4000])
    until(chat)
    assert len(goose.shots.items)==n+1
    print("PASS: image in chat",n+1,chat())
def type_question(text):
    controls=[]
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def edit(h,_):
        title=c.create_unicode_buffer(120)
        u.GetClassNameW(h,title,120)
        if u.IsWindowVisible(h) and "EDIT" in title.value.upper() and "RICH" not in title.value.upper():
            controls.append(h)
        return True
    u.EnumChildWindows(chat()[0],edit,0)
    assert controls,windows()
    h=controls[0]
    if text: u.SendMessageW(h,12,0,c.c_wchar_p(text))
    read=c.create_unicode_buffer(240)
    u.SendMessageW(h,13,240,read)
    return read.value
def submit(n):
    button(280,275)
    confirm=until(lambda:goose.shots.dialog)
    assert isinstance(confirm,QMessageBox)
    assert len(records)==n-1
    print("PASS: sharing requires approval")
    next(b for b in confirm.buttons() if b.text()=="Send").click()
    until(lambda:len(records)==n and not goose.shots.pending)
    wait(550)
def still(name):
    import base64
    frame=ImageGrab.grab(include_layered_windows=True)
    frame.save(name+".png")
    if name in ("draft","answer") and chat():
        _,_,x,y,w1,h1=chat()
        frame.crop((max(0,x-90),max(0,y-10),x+w1+93,y+h1+7)).save(name+"-bubble.png")
        data=base64.b64encode(Path(name+"-bubble.png").read_bytes()).decode()
        for a in range(0,len(data),4000):
            print("SCREEN_"+name+" "+data[a:a+4000])
try:
    goose.refresh()
    until(ready,45)
    under.activateWindow()
    u.SetForegroundWindow(int(under.winId()))
    wait(250)
    goose.preview(int(under.winId()))
    wait(850)
    x,y=until(point)
    print("Original visible",windows())
    im=ImageGrab.grab(include_layered_windows=True)
    assert max(min(px[:3]) for px in im.crop((x-18,y-15,x+19,y+16)).getdata())>208
    click(*until(point))
    _,_,left,top,_,_=until(chat)
    assert not under.count
    print("PASS: original goose opened chat on a direct tap over a document")
    wait(400)
    select(0)
    assert type_question("Compare A and B")=="Compare A and B"
    select(1)
    assert type_question(None)=="Compare A and B"
    still("draft")
    button(46,110)
    edit=until(lambda:goose.shots.dialog)
    assert hasattr(edit,"canvas")
    edit.reject()
    wait(550)
    button(68,34)
    until(lambda:tool.dialog).reject()
    wait(480)
    assert len(goose.shots.items)==2 and type_question(None)=="Compare A and B"
    print("PASS: canceled selection and annotation preserved text and attachments")
    submit(1)
    assert len(records[0][-1]["content"])==3
    still("answer")
    assert type_question("Why?")=="Why?"
    submit(2)
    assert records[1][1]=={"role":"user","content":"Compare A and B"}
    assert records[1][2]["content"]=="A is 12. B is 18. The difference is 6."
    assert records[1][-1]["content"][1:]==records[0][-1]["content"][1:]
    print("PASS: follow-up includes last question, response and both images")
    button(164,91)
    assert len(goose.shots.items)==1
    button(315,36)
    until(lambda: not chat())
    assert not goose.shots.items
    print("PASS: remove then close clears images")
    click(*until(point))
    until(chat)
    button(204,34)
    assert type_question("What was A?")=="What was A?"
    button(282,207)
    until(lambda:len(records)==3)
    assert all(isinstance(m["content"],str) for m in records[-1])
    assert records[-1][2]["content"]==records[0][-1]["content"][0]["text"].replace("Compare A and B","A is 12. B is 18. The difference is 6.")
    print("PASS: text-only follow-up after reopening contains memory without old images")
    wait(300)
    paths=list(Path(os.environ["EVETECH_DATA_DIR"]).rglob("*.jsonl"))
    assert paths
    history=paths[0].read_text(encoding="utf-8")
    assert "Compare A and B" in history and "The difference is 6." in history and "image/png" not in history and "iVBOR" not in history
    print("PASS: text-only disk history, no PNGs")
except Exception:
    still("failure")
    print(windows())
    raise
finally:
    u.SystemParametersInfoW(0x1043,0,c.c_void_p(old_motion.value),0)
    goose.shutdown()
    server.shutdown()
