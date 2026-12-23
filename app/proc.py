"""Starts the helper programs, and can freeze, unfreeze and end them. If the app closes, Windows ends its helpers too."""
import os, re, signal, subprocess, sys, threading, time
WIN = sys.platform == "win32"
_job = None
if WIN:
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True); nt = ctypes.WinDLL("ntdll")
    k32.CreateJobObjectW.restype = wintypes.HANDLE; k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    nt.NtSuspendProcess.argtypes = [wintypes.HANDLE]; nt.NtResumeProcess.argtypes = [wintypes.HANDLE]
    class _B(ctypes.Structure): _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]
    class _E(ctypes.Structure): _fields_ = [("Basic", _B), ("Io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]
    class _M(ctypes.Structure): _fields_ = [("n", wintypes.DWORD), ("load", wintypes.DWORD)] + [(x, ctypes.c_uint64) for x in ("total", "avail", "ct", "ca", "vt", "va", "ve")]
    _job = k32.CreateJobObjectW(None, None); _i = _E(); _i.Basic.LimitFlags = 0x2000   # end the helpers when the app ends
    k32.SetInformationJobObject(_job, 9, ctypes.byref(_i), ctypes.sizeof(_i))

def start(args, log, env=None, cwd=None):
    kw = dict(creationflags=0x08000000 | 0x4000) if WIN else dict(preexec_fn=lambda: os.nice(5))   # no window, below-normal priority
    p = subprocess.Popen([str(a) for a in args], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=cwd, **kw)
    if WIN: k32.AssignProcessToJobObject(_job, int(p._handle))
    return p

def freeze(p):
    if p and p.poll() is None: nt.NtSuspendProcess(int(p._handle)) if WIN else os.kill(p.pid, signal.SIGSTOP)
def unfreeze(p):
    if p and p.poll() is None: nt.NtResumeProcess(int(p._handle)) if WIN else os.kill(p.pid, signal.SIGCONT)
def end(p):
    if not p or p.poll() is not None: return
    p.kill()
    try: p.wait(60)
    except subprocess.TimeoutExpired: pass

def awake(on):
    if WIN: k32.SetThreadExecutionState(0x80000001 if on else 0x80000000)

def ram():
    """(total, free) in GB"""
    if WIN:
        m = _M(); m.n = ctypes.sizeof(m); k32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.total / 2**30, m.avail / 2**30
    v = dict(l.split(":") for l in open("/proc/meminfo").read().splitlines()); g = lambda k: int(v[k].split()[0]) / 2**20
    return g("MemTotal"), g("MemAvailable")

def gpu():
    """(total, free) graphics memory in GB, (0, 0) without an NVIDIA card"""
    try:
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=0x08000000 if WIN else 0).stdout
        a, b = o.strip().splitlines()[0].split(","); return float(a) / 1024, float(b) / 1024
    except Exception: return 0.0, 0.0

def other_models(mine=()):
    """Is another llama-server running? They would fight for the same memory."""
    if not WIN: return False
    try:
        o = subprocess.run(["tasklist", "/FI", "IMAGENAME eq llama-server.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15, creationflags=0x08000000).stdout
        return any(l.startswith('"llama-server.exe"') and int(l.split('","')[1]) not in mine for l in o.splitlines())
    except Exception: return False

def cpu_temp(path=None):
    """CPU temperature in Celsius, or None when nothing on this PC reports it.
    Linux: read from the kernel. Windows has no standard way, so a monitoring tool can write it to a file:
    set "temp_file" in data/settings.json. The last line must be the number, or a CSV line with the number in column 2."""
    try:
        if path:
            if time.time() - os.path.getmtime(path) > 60: return None
            with open(path, "rb") as f:
                f.seek(max(0, os.path.getsize(path) - 400)); l = f.read().decode("utf-8", "replace").strip().splitlines()[-1].split(",")
            return float(l[1] if len(l) > 1 else l[0])
        if WIN: return None
        base = "/sys/class/hwmon"; out = []
        for h in os.listdir(base):
            if open(f"{base}/{h}/name").read().strip() in ("k10temp", "coretemp", "zenpower"):
                out += [int(open(f"{base}/{h}/{x}").read()) / 1000 for x in os.listdir(f"{base}/{h}") if re.fullmatch(r"temp\d+_input", x)]
        return max(out) if out else None
    except (OSError, ValueError, IndexError): return None


def show(folder, file=""):
    """Windows: open the folder with this file marked, and bring that window to the front. An older folder window may be lying on top of it."""
    if file and os.path.isfile(file): subprocess.Popen('explorer.exe /select,"%s"' % file)
    else: os.startfile(folder)
    def front():
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32"); name = os.path.basename(folder.rstrip("\\/")).lower(); hit = []; kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.GetClassNameW.argtypes = u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]; u.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]; u.SwitchToThisWindow.restype = None
        def look(h, _):
            c = ctypes.create_unicode_buffer(64); t = ctypes.create_unicode_buffer(300); u.GetClassNameW(h, c, 64); u.GetWindowTextW(h, t, 300); t = t.value.lower()
            if c.value == "CabinetWClass" and (t == name or t.startswith(name + " ")): hit.append(h); return False
            return True
        cb = kind(look)
        for _ in range(12):
            time.sleep(.25); u.EnumWindows(cb, 0)
            if hit: u.SwitchToThisWindow(hit[0], True); return
    def safe():
        try: front()
        except Exception: pass      # the folder is open anyway
    threading.Thread(target=safe, daemon=True).start()


def places():
    """The folders people know: Downloads, Documents, Desktop and their own folder. -> [(name, path)]"""
    home = os.path.expanduser("~"); real = {}
    if WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:      # people can move these folders
                for n, v in (("Downloads", "{374DE290-123F-4565-9164-39C4925E467B}"), ("Documents", "Personal"), ("Desktop", "Desktop")):
                    try: real[n] = os.path.expandvars(winreg.QueryValueEx(k, v)[0])
                    except OSError: pass
        except OSError: pass
    out = [(n, real.get(n) or os.path.join(home, n)) for n in ("Downloads", "Documents", "Desktop")] + [("My folder", home)]
    return [(n, p) for n, p in out if os.path.isdir(p)]


PICK = """$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding $false
$f=New-Object System.Windows.Forms.Form
$f.TopMost=$true; $f.ShowInTaskbar=$false; $f.Opacity=0; $f.StartPosition='CenterScreen'
$f.Show(); $f.Activate()
$d=New-Object System.Windows.Forms.OpenFileDialog
$d.Title='Pick an AI model (.gguf file)'
$d.Filter='AI models (*.gguf)|*.gguf'
$d.InitialDirectory=$env:MC_START
if($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK){[Console]::Out.Write($d.FileName)}
$f.Close()"""
picking = threading.Lock()
def pick_file(start):
    """Windows: the normal window to open a file. -> path, "" when cancelled, None when it can't be shown"""
    if not WIN: return None
    if not picking.acquire(blocking=False): raise RuntimeError("The window to pick a file is still open. Look behind the other windows.")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", PICK], capture_output=True, stdin=subprocess.DEVNULL, env={**os.environ, "MC_START": start}, creationflags=0x08000000)
        return r.stdout.decode("utf-8", "replace").strip("\ufeff\r\n ") if r.returncode == 0 else None
    except OSError: return None
    finally: picking.release()


def trash(path):
    """Windows: move one file to the Recycle Bin. Elsewhere: delete it. -> True when it is gone"""
    if not WIN:
        try: os.remove(path)
        except OSError: pass
        return not os.path.exists(path)
    import ctypes
    from ctypes import wintypes as w
    class Op(ctypes.Structure): _fields_ = [("hwnd", w.HWND), ("wFunc", w.UINT), ("pFrom", w.LPCWSTR), ("pTo", w.LPCWSTR), ("fFlags", w.WORD), ("fAnyOperationsAborted", w.BOOL), ("hNameMappings", w.LPVOID), ("lpszProgressTitle", w.LPCWSTR)]
    names = ctypes.create_unicode_buffer(os.path.abspath(path) + "\0"); o = Op(None, 3, ctypes.cast(names, w.LPCWSTR), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)      # delete, to the bin, no questions; Windows still warns if the file is too big for the bin
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(o)); return not os.path.exists(path)
