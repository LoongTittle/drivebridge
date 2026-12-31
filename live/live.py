"""Loopback-only DriveBridge telemetry viewer. No serial TX or flashing."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import deque
from urllib.parse import urlsplit, parse_qs
from threading import Thread, Lock
import json, os, sys, time, subprocess, webbrowser, math

ROOT = Path(__file__).resolve().parent


PORT = next((v.upper() for v in sys.argv[1:] if v.upper().startswith('COM') and v[3:].isdigit()), None)
buffer = deque(maxlen=1200)
lock = Lock()
state = dict(port=PORT or 'COM6', connected=False, error='', invalid=0, count=0, drop=0)
last_request = time.monotonic()
def read_stream(serial, comports):
    while True:
        try:
            ports = [p.device for p in comports() if p.vid==0x1a86 and p.pid in (0x7523,0x5523)]
            name = PORT or ('COM6' if 'COM6' in ports else ports[0] if len(ports)==1 else None)
            if name is None:
                raise OSError('未找到 CH340，请检查连接或指定串口')
            state.update(port=name)
            s = serial.Serial(None,115200,timeout=.25)
            s.port=name
            s.dtr=s.rts=False
            s.open()
            with s:
                s.reset_input_buffer()
                s.read_until(size=500)
                prev=None
                last=time.monotonic()
                state.update(error='等待数据')
                while True:
                    raw=s.read_until(size=500)
                    t=time.monotonic()
                    if t-last>2:
                        raise OSError('未收到有效数据，请检查串口与固件')
                    if not raw: continue
                    try:
                        row=json.loads(raw)
                        seq=row['seq']
                        if not isinstance(seq,int) or not 0<=seq<65536 or not isinstance(row['status'],int): raise ValueError
                        if row['status']==0:
                            for k in ['accel_mg','gyro_mdps']:
                                if len(row[k])!=3 or not all(math.isfinite(v) for v in row[k]):raise ValueError
                            if not math.isfinite(row['temperature_centi_c']):raise ValueError
                        json.dumps(row,allow_nan=False)
                    except (KeyError,ValueError,TypeError,OverflowError):
                        state['invalid']+=1
                        continue
                    last=t
                    with lock:
                        if prev is not None:
                            gap=(seq-prev-1)%65536
                            if gap<32768:state['drop']+=gap
                        prev=seq
                        state.update(connected=True,error='',count=state['count']+1)
                        buffer.append(dict(row,idx=state['count'],t=round(t*1000,2)))
        except Exception as e:
            state.update(connected=False,error=str(e) if type(e)==OSError else '串口忙或已断开，正在重连')
            time.sleep(1)

assets={'/':'index.html','/dashboard.js':'dashboard.js','/board.js':'board.js','/style.css':'style.css','/vendor/three.js':'vendor/three.js','/sample.json':'sample.json'}
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def do_GET(self):
        global last_request
        u=urlsplit(self.path)
        if self.headers.get('Host')!='%s:%d' % self.server.server_address or self.headers.get('Sec-Fetch-Site','none') not in ['same-origin','none']:
            self.send_error(403);return
        if u.path=='/data':
            last_request=time.monotonic()
            cursor=parse_qs(u.query).get('after',['0'])[0]
            if not cursor.isdecimal() or len(cursor)>15:self.send_error(400);return
            with lock:
                rows=list(buffer)
                result=dict(state,rows=[x for x in rows if x['idx']>int(cursor)] if int(cursor) else rows[-240:],now=time.monotonic()*1000)
            body=json.dumps(result,ensure_ascii=False).encode()
            mime='application/json'
        elif u.path in assets:
            p=ROOT/assets[u.path]
            body=p.read_bytes()
            mime={'.html':'text/html','.css':'text/css','.js':'text/javascript','.json':'application/json'}[p.suffix]
        else:self.send_error(404);return
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store' if u.path=='/data' else 'no-cache')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        try:self.wfile.write(body)
        except OSError:pass

if __name__=='__main__':
    try:
        server=ThreadingHTTPServer(('127.0.0.1',64699),Handler)
    except OSError:
        import http.client
        conn=http.client.HTTPConnection("127.0.0.1",64699,timeout=2)
        conn.request("GET","/")
        if conn.getresponse().read()!=(ROOT/"index.html").read_bytes():
            raise RuntimeError("本地端口 64699 已被其他服务使用")
        if '--no-browser' not in sys.argv:
            webbrowser.open('http://127.0.0.1:64699/' + ('?replay' if '--preview' in sys.argv else ''))
        sys.exit(0)
    address='127.0.0.1:'+str(server.server_port)
    url='http://'+address+('/?replay' if '--preview' in sys.argv else '/')
    if '--preview' not in sys.argv:
        try:
            import serial
            from serial.tools.list_ports import comports
        except ImportError:
            server.server_close()
            sys.exit('实时模式需要 pyserial。请运行 python -m pip install pyserial==3.5，或加 --preview 回放。')
        Thread(target=read_stream,args=(serial, comports),daemon=True).start()
    else:state['error']='预览模式'
    print(url,flush=True)
    if '--no-browser' not in sys.argv:
        edge=Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'
        if edge.exists():subprocess.Popen([str(edge),'--app='+url,'--start-maximized'])
        else:webbrowser.open(url)
    server.timeout=1
    try:
        while time.monotonic()-last_request<90:server.handle_request()
    except KeyboardInterrupt:pass
    finally:server.server_close()
