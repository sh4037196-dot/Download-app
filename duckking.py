import atexit, base64, json, os, socket, subprocess, sys, tempfile, threading, time, urllib.request
import tkinter as tk
from tkinter import messagebox
from urllib.parse import urlsplit, parse_qs, unquote

WIN = os.name == 'nt'
BASE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
XRAY = os.path.join(BASE, 'xray.exe' if WIN else 'xray')
SAVE = os.path.join(os.path.expanduser('~'), '.duckking.json')
NOWIN = 0x08000000 if WIN else 0
T = lambda km, en: km if WIN else en

def config(link, port):
    u = urlsplit(link)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    host, net, sec = q.get('host') or u.hostname, q.get('type', 'tcp'), q.get('security', 'none')
    st = {'network': net, 'security': sec}
    if net == 'ws': st['wsSettings'] = {'path': q.get('path', '/'), 'host': host}
    if net == 'grpc': st['grpcSettings'] = {'serviceName': q.get('serviceName', '')}
    if sec == 'tls': st['tlsSettings'] = {'serverName': q.get('sni', host)}
    if sec == 'reality': st['realitySettings'] = {'serverName': q.get('sni', host), 'publicKey': q.get('pbk', ''), 'shortId': q.get('sid', ''), 'fingerprint': q.get('fp', 'chrome')}
    user = {'id': unquote(u.username), 'encryption': q.get('encryption', 'none'), 'flow': q.get('flow', '')}
    return {'inbounds': [{'listen': '127.0.0.1', 'port': port, 'protocol': 'http'}],
            'outbounds': [{'protocol': 'vless', 'settings': {'vnext': [{'address': u.hostname, 'port': u.port, 'users': [user]}]}, 'streamSettings': st}]}

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]

def start(link):
    port = free_port()
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(config(link, port), f); f.close()
    log = tempfile.TemporaryFile('w+')
    p = subprocess.Popen([XRAY, 'run', '-c', f.name], stdout=log, stderr=log, creationflags=NOWIN)
    time.sleep(0.8)
    os.unlink(f.name)
    if p.poll() is not None:
        log.seek(0); raise RuntimeError(log.read()[-600:])
    return p, port

def delay(port):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({'https': f'http://127.0.0.1:{port}'}))
    t = time.time()
    opener.open('https://www.gstatic.com/generate_204', timeout=10).close()
    return int((time.time() - t) * 1000)

old = None
def proxy(port):
    """port=None restores the previous system proxy."""
    global old
    if WIN:
        import winreg, ctypes
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Internet Settings', 0, winreg.KEY_ALL_ACCESS) as k:
            def get(n, d):
                try: return winreg.QueryValueEx(k, n)[0]
                except OSError: return d
            if port:
                old = old or (get('ProxyEnable', 0), get('ProxyServer', ''))
                new = (1, f'127.0.0.1:{port}')
            elif old: new, old = old, None
            else: return
            winreg.SetValueEx(k, 'ProxyEnable', 0, winreg.REG_DWORD, new[0])
            winreg.SetValueEx(k, 'ProxyServer', 0, winreg.REG_SZ, new[1])
        for opt in (39, 37): ctypes.windll.wininet.InternetSetOptionW(0, opt, 0, 0)
    else:
        def gs(*a): return subprocess.check_output(['gsettings', *a], text=True).strip()
        s = 'org.gnome.system.proxy'
        try:
            if port:
                old = old or gs('get', s, 'mode').strip("'")
                for kind in ('http', 'https'):
                    gs('set', f'{s}.{kind}', 'host', '127.0.0.1'); gs('set', f'{s}.{kind}', 'port', str(port))
                gs('set', s, 'mode', 'manual')
            elif old:
                gs('set', s, 'mode', old); old = None
        except Exception:
            if port: messagebox.showinfo('Proxy', f'Set HTTP/HTTPS proxy to 127.0.0.1:{port}')

root = tk.Tk(); root.title('Duck King VPN'); root.geometry('420x600'); root.configure(bg='#0c1426')
style = dict(bg='#1e2d4b', fg='#eaf6ff', relief='flat', font=('Segoe UI', 11), pady=6)
try: links = json.load(open(SAVE, encoding='utf-8'))
except Exception: links = []
running = None
busy = False

def name(l): return unquote(urlsplit(l).fragment) or urlsplit(l).hostname
def show():
    box.delete(0, 'end')
    for l in links: box.insert('end', name(l))
    json.dump(links, open(SAVE, 'w', encoding='utf-8'))
def add(text):
    found = [x for x in text.split() if x.startswith('vless://')]
    if not found: return messagebox.showerror('Duck King', 'vless:// only')
    links.extend(x for x in found if x not in links); show()
def bg(work, done):
    def run():
        try: r, e = work(), None
        except Exception as x: r, e = None, x
        root.after(0, done, r, e)
    threading.Thread(target=run, daemon=True).start()
def import_():
    text = entry.get().strip()
    if not text.startswith('https://'): return add(text)
    def work():
        body = urllib.request.urlopen(text, timeout=15).read().decode().strip()
        return body if '://' in body else base64.b64decode(body + '===').decode()
    bg(work, lambda r, e: messagebox.showerror('Duck King', str(e)) if e else add(r))
def stop():
    global running
    proxy(None)
    if running: running.kill(); running = None
    go.config(text=T('ភ្ជាប់', 'CONNECT'), bg='#3a4868')
def toggle():
    global busy
    if busy: return
    if running: return stop()
    sel = box.curselection()
    if not sel: return
    busy = True; go.config(text='...')
    def work():
        p, port = start(links[sel[0]])
        try: delay(port)
        except Exception: p.kill(); raise
        return p, port
    def done(r, e):
        global busy, running
        busy = False
        if e: stop(); return messagebox.showerror('Duck King', str(e))
        running, port = r; proxy(port)
        go.config(text=T('ផ្ដាច់', 'DISCONNECT'), bg='#0a8fe0')
    bg(work, done)
def ping():
    sel = box.curselection()
    if not sel: return
    def work():
        p, port = start(links[sel[0]])
        try: return delay(port)
        finally: p.kill()
    bg(work, lambda r, e: messagebox.showinfo('Ping', str(e) if e else f'{r} ms'))
def delete():
    for i in box.curselection():
        stop(); del links[i]
    show()
def copy():
    for i in box.curselection():
        root.clipboard_clear(); root.clipboard_append(links[i])

tk.Label(root, text='♛ Duck King VPN', font=('Segoe UI', 22, 'bold'), bg='#0c1426', fg='#12d4fa').pack(pady=12)
go = tk.Button(root, command=toggle, **{**style, 'font': ('Segoe UI', 18, 'bold')}); go.pack(fill='x', padx=40, ipady=12)
entry = tk.Entry(root, bg='#141f37', fg='#eaf6ff', insertbackground='white', relief='flat', font=('Segoe UI', 11)); entry.pack(fill='x', padx=16, pady=(16, 4), ipady=8)
tk.Button(root, text=T('+ បញ្ចូលស្គ្រីប ឬ link', '+ Import script or link'), command=import_, **style).pack(fill='x', padx=16)
box = tk.Listbox(root, bg='#141f37', fg='#eaf6ff', selectbackground='#12d4fa', selectforeground='#0c1426', relief='flat', font=('Segoe UI', 12)); box.pack(fill='both', expand=True, padx=16, pady=10)
row = tk.Frame(root, bg='#0c1426'); row.pack(fill='x', padx=16, pady=(0, 12))
for label, cmd in (('Ping', ping), (T('ចម្លង', 'Copy'), copy), (T('លុប', 'Delete'), delete)):
    tk.Button(row, text=label, command=cmd, **style).pack(side='left', expand=True, fill='x', padx=3)
def close(): stop(); root.destroy()
root.protocol('WM_DELETE_WINDOW', close)
atexit.register(lambda: (proxy(None), running and running.kill()))
stop(); show()
root.mainloop()
