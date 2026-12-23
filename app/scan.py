"""Looks through whole drives for GGUF models. Reads only names and sizes, never the files, and changes nothing."""
import os, re, shutil, string, sys, threading, time
WIN = sys.platform == "win32"
SKIP = {"windows", "$recycle.bin", "system volume information", "$windows.~bt", "$windows.~ws", "recovery", "config.msi", "windowsapps", "node_modules", "__pycache__", ".git", "proc", "sys", "dev", "run", "snap"}
MIN = float(os.environ.get("MC_MIN", 500_000_000))                       # smaller GGUF files are helpers, not models
PART = re.compile(r"-(\d{5})-of-\d{5}\.gguf$", re.I)


def is_model(name):
    """False for picture parts, maps and the second and later parts of a split model."""
    m = PART.search(name)
    return name.lower().endswith(".gguf") and not re.search(r"mmproj|imatrix|vocab|test\.gguf$|sample|header", name, re.I) and not (m and m.group(1) != "00001")


def drives():
    out = []
    if WIN:
        import ctypes; k = ctypes.windll.kernel32; k.SetErrorMode(1)      # no "insert a disk" windows
        for c in string.ascii_uppercase:
            p = c + ":\\"; t = k.GetDriveTypeW(p)
            if t not in (2, 3, 4): continue
            b = ctypes.create_unicode_buffer(261)
            if not k.GetVolumeInformationW(p, b, 261, None, None, None, None, 0): continue
            out.append({"path": p, "name": "%s:" % c, "label": b.value or {2: "Removable drive", 3: "Local disk", 4: "Network drive"}[t], "slow": t == 4})
    else:
        seen = set(); places = [("/", "This computer")]
        for base in ("/media", "/run/media", "/mnt"):
            for d, ds, _ in os.walk(base):
                if d.count("/") - base.count("/") > 2: ds[:] = []; continue
                if os.path.ismount(d): places.append((d, os.path.basename(d)))
        for p, l in places:
            if p not in seen: seen.add(p); out.append({"path": p, "name": p, "label": l, "slow": False})
    for d in out:
        try: u = shutil.disk_usage(d["path"]); d["total"], d["free"] = u.total, u.free
        except OSError: d["total"] = d["free"] = 0
    return [d for d in out if d["total"] >= 4e9]


class Scan:
    """One scan at a time, in the background. result: the models found, newest scan of each drive wins."""
    def __init__(s, old=(), save=lambda v: None, skip=()):
        s.found = {x["path"]: x for x in old}; s.save = save; s.skip = {os.path.normcase(os.path.abspath(x)) for x in skip}; s.running = False; s.quit = threading.Event(); s.info = {}
    def state(s): return {**s.info, "running": s.running, "found": len(s.found)}
    def start(s, places):
        if s.running or not places: return False
        s.running = True; s.quit.clear(); s.info = {"folders": 0, "where": places[0], "new": 0, "other": 0, "stopped": False, "seconds": 0}; threading.Thread(target=s.run, args=(list(places),), daemon=True).start(); return True
    def stop(s): s.quit.set()

    def run(s, places):
        t0 = time.time()
        try:
            for place in places:
                hits = {}; other = 0; stack = [place]
                while stack and not s.quit.is_set():
                    d = stack.pop(); s.info["folders"] += 1; s.info["seconds"] = int(time.time() - t0); tensors = 0
                    if s.info["folders"] % 200 == 1: s.info["where"] = d
                    try: it = list(os.scandir(d))
                    except OSError: continue                 # a folder Windows doesn't let us open
                    for e in it:
                        try:
                            if e.is_symlink(): continue
                            if e.is_dir(follow_symlinks=False):
                                if e.name.lower() in SKIP and (e.name.startswith(("$", ".", "_")) or e.name.lower() == "node_modules" or os.path.dirname(e.path.rstrip("\\/")) == place.rstrip("\\/") or place == d): continue
                                if WIN and getattr(e.stat(follow_symlinks=False), "st_reparse_tag", 0) == 0xA0000003: continue      # a link to another folder
                                if os.path.normcase(os.path.abspath(e.path)) not in s.skip: stack.append(e.path)
                            elif is_model(e.name):
                                b = e.stat().st_size
                                if PART.search(e.name): b = sum(x.stat().st_size for x in it if x.name.lower().startswith(PART.sub("-", e.name).lower()) and PART.search(x.name))
                                if b >= MIN: hits[e.path] = {"path": e.path, "name": re.sub(r"(-\d{5}-of-\d{5})?\.gguf$", "", e.name, flags=re.I), "bytes": b, "folder": d}; s.found[e.path] = hits[e.path]; s.info["new"] += 1
                            elif e.name.lower().endswith(".safetensors"): tensors += e.stat().st_size
                        except OSError: pass
                    if tensors >= MIN: other += 1; s.info["other"] += 1
                if s.quit.is_set(): s.info["stopped"] = True; break
                s.found = {p: x for p, x in s.found.items() if p in hits or not os.path.normcase(p).startswith(os.path.normcase(place))}     # forget models that are gone
        finally: s.running = False; s.save(list(s.found.values()))
