"""AI Model Trim: the app's own small server. Only this computer can open it."""
import hashlib, json, os, re, shutil, string, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
APP = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, APP)
import focus, ggufinfo as G, proc, questions as Q, scan, worker as W
PORT = int(os.environ.get("MC_PORT", 8123)); SETTINGS = os.path.join(W.DATA, "settings.json")
HOME = os.path.expanduser("~")
KNOWN = [os.path.join(HOME, *x) for x in ((".lmstudio", "models"), (".cache", "lm-studio", "models"), (".cache", "huggingface", "hub"), (".cache", "llama.cpp"), ("models",))]   # looked at when they exist
DEF = {"size": 0, "gentle": False, "folders": [], "temp_file": ""}
def read(*p):
    with open(os.path.join(APP, *p), "rb") as f: return f.read()
PAGE = read("web", "index.html"); LOGO = read("web", "logo.png")      # kept in memory, so the page always fits the running program, also after an update
BUILD = hashlib.sha1(b"".join([PAGE] + [read(x) for x in sorted(os.listdir(APP)) if x.endswith(".py")])).hexdigest()[:12]
RUN = None; SC = None; INFO = {}; SCAN = {"t": 0, "v": []}; GPU = [0, (0, 0)]


def settings():
    s = {**DEF, **(W.rj(SETTINGS, {}) or {})}
    if not s["size"]: s["size"] = max(4, round(G.memory(proc.ram()[0], gpu()[0]) / 4) * 4)      # what fits in this computer's memory
    return s
def threads():
    n = max(2, (os.cpu_count() or 8) // 2); return max(2, n // 2) if settings()["gentle"] else n
def gpu():
    if time.time() - GPU[0] > 15: GPU[:] = [time.time(), proc.gpu()]
    return GPU[1]
def info(path):
    path = os.path.normpath(path); st = os.stat(path) if os.path.isfile(path) else None
    if not st: raise G.Bad("I can't find that file any more.")
    k = (path, st.st_size, st.st_mtime)
    if k not in INFO: INFO[k] = G.inspect(path)
    return INFO[k]
def map_id(i, job):
    own = focus.own_id(W.FOCUS, job); t = "%s|%d|%d|%s|%d|%d" % (os.path.normcase(i["path"]), i["bytes"], i["mtime"], job, W.CHUNKS, W.CTX)
    return "%s-%s" % (job, hashlib.sha1((t + ("|" + own if own else "")).encode()).hexdigest()[:12])
def map_state(i, job):
    d = os.path.join(W.MAPS, map_id(i, job))
    if os.path.exists(os.path.join(d, "map.imatrix")): return W.CHUNKS
    n = (W.rj(os.path.join(d, "info.json"), {}) or {}).get("done", 0)
    for k in W.rj(os.path.join(W.DATA, "known-maps.json"), []) or []:
        if k["job"] == job and k["bytes"] == i["bytes"] and os.path.normcase(k["model"]) == os.path.normcase(i["path"]) and os.path.isfile(k["map"]): n = max(n, k["chunks"])
    return min(n, W.CHUNKS)


def ask_time(i):
    """Seconds for the skills check of the original."""
    ram = proc.ram()[0]; vram = gpu()[0]; g = i["bytes"] / 1e9; mem = max(8, ram - 14 + max(0, vram - 2)); v = min(150, 1 / max(.004, G.seconds(i["exp_b"] / max(1, i["experts"]) * i["used"] / 1e9, (i["fixed"] + i["other_b"]) / 1e9, max(0, 1 - mem / g), vram, g))); n = len(Q.skills())
    return n * (400 if "think" in i["template"].lower() else 150) / v + n * (1 if g < mem else 40) + (60 if g < mem else 240)


def look(path):
    r = sizes(path); i = info(path); return r | {"check": (W.rj(W.CHECKS, {}) or {}).get(W.check_key(i, i["path"])), "check_time": ask_time(i), "check_n": len(Q.skills())}


def check(path):
    """Start the skills check, or carry on with one that was stopped."""
    i = info(path)
    for p in [p for p in RUN.projects.values() if p.d["job"] == "check"]:
        if p.d["status"] == "done": RUN.remove(p.id)
        elif p.d["src"] == i["path"]:
            if p.d["status"] in ("stopped", "problem"): RUN.start(p.id)
            return {"id": p.id}
    id = time.strftime("%Y%m%d-%H%M%S-") + "chck"; p = W.Project(id)
    p.d = {"id": id, "name": "Checking " + i["name"], "src": i["path"], "job": "check", "gb": 0, "mode": "auto", "plan": {}, "eta0": {"ask": ask_time(i)}, "info": {k: i[k] for k in ("name", "arch", "bytes", "mtime", "experts", "used", "layers", "bits", "moe")},
           "map_id": "", "order": ["ask"], "steps": {}, "status": "stopped", "threads": threads(), "out": "", "created": int(time.time()), "diary": []}
    p.save(); RUN.projects[id] = p; RUN.start(id); return {"id": id}


def sizes(path):
    i = info(path)
    if not i["can_cut"]:      # only a few sizes are possible: show exactly those
        st = G.steps(i); good = [x for x, q in st if q >= .965]; top = [x for x, _ in st]
        if top: return {k: v for k, v in i.items() if k != "template"} | {"sizes": top, "low": top[0], "start": (good or top[-1:])[0], "fixed_sizes": True}
    low, start = G.limits(i, G.suggest(i, settings()["size"]), settings()["size"])
    return {k: v for k, v in i.items() if k != "template"} | {"sizes": [x for x in G.suggest(i, settings()["size"]) if x >= low], "low": low, "start": start}


def possible(i, gb, mode, ram, vram):
    """-> (plan, the size it is for, why the asked size can't be made or ""). Start always has something it can do."""
    try: return G.plan(i, gb, mode, ram, vram), gb, ""
    except G.Bad as e:
        near = G.nearest(i, gb, mode)
        if not near: raise
        return G.plan(i, near, mode, ram, vram), near, str(e).replace(" Pick a bigger size.", "").replace(" Pick a smaller size.", "")


def plan(path, job, gb, mode, compare):
    i = info(path); ram, free_ram = proc.ram(); vram = gpu()[0]; p, use, no = possible(i, gb, mode, ram, vram); g = i["bytes"] / 1e9; room = G.memory(ram, vram); fits = g < room
    left = W.CHUNKS - map_state(i, job); nq = len(Q.exam(job))
    core = (i["fixed"] + i["other_b"]) / 1e9; act0 = i["exp_b"] / max(1, i["experts"]) * i["used"] / 1e9; o = max(0, 1 - room / g)
    v0 = min(150, 1 / max(.004, G.seconds(act0, core, o, vram, g)))
    ex = lambda v, f: (nq * 120 + len(Q.OPEN) * 400) / v + nq * (1 if f else 40) + (60 if f else 240)
    t = {"map": left * (20 if fits else 2.0 * g), "cut": (p["tmp"] or p["bytes"]) / 1.5e8 if p["cut"] else 0, "squeeze": (p["tmp"] or i["bytes"]) / 7.5e7 if p["squeeze"] else 0, "test": ex(p["speed"], p["fits"]), "original": ex(v0, fits) if compare else 0}
    disk = shutil.disk_usage(W.ROOT); need = (p["tmp"] + p["bytes"]) / 1e9 + 8; warn = []; ask = []
    if no: warn.append(["stop", no]); ask.append("The closest size that works is %g GB. The app will make that one." % use)
    if disk.free / 1e9 < need: warn.append(["stop", "Not enough disk space. This needs about %.0f GB and %.0f GB is free." % (need, disk.free / 1e9)]); ask.append("It can start, but it will stop before writing the big file if there is still not enough space. Then you free some space and press Resume.")
    if p["risk"] in ("high", "very high"): warn.append(["warn", "This size cuts very deep. The answers will probably get much worse."]); ask.append("The new model may give bad answers. Your original stays safe.")
    if i["bits"] < 5 and p["squeeze"]: warn.append(["warn", "This model was already compressed before (about %.1f bit). A bigger original gives a better result." % i["bits"]])
    if i["cut_before"]: warn.append(["warn", "This model was already cut before (%s)." % i["cut_before"]])
    if i["moe"] and not i["can_cut"]: warn.append(["info", "This model can be compressed but not cut, because %s." % i["why_not_cut"]])
    if not i["moe"]: warn.append(["info", "This model has no experts to cut, so it is only compressed."])
    if proc.other_models(): warn.append(["warn", "Another llama-server is running now. Close it before you start, or everything will be slow."])
    return {**p, "time": t, "total_time": sum(t.values()), "need": round(need), "free": round(disk.free / 1e9), "warn": warn, "ask": ask, "use": use, "map_done": W.CHUNKS - left, "map_all": W.CHUNKS, "questions": nq, "original_ok": fits, "speed0": round(v0, 1)}


def create(b):
    i = info(b["path"]); job = b["job"]; gb = float(b["gb"])
    if job not in Q.NAMES: raise G.Bad("Pick a job first.")
    pl = plan(b["path"], job, gb, b.get("mode", "auto"), b.get("compare")); gb = pl["use"]
    if pl["ask"] and not b.get("sure"): raise G.Bad(pl["ask"][0])
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", "%s-%s-%gGB-%s" % (re.sub(r"(-(UD-)?(I?Q\d\w*|MXFP4|BF16|F16)|-%s(-\d+)?)$" % W.TAG, "", i["name"], flags=re.I), Q.NAMES[job], gb, W.TAG)); name = base; n = 2
    while os.path.exists(os.path.join(W.DONE, name)) or any(p.d["name"] == name for p in RUN.projects.values()): name = "%s-%d" % (base, n); n += 1
    order = ["map"] + (["cut"] if pl["cut"] else []) + (["squeeze"] if pl["squeeze"] else []) + ["check", "test"] + (["original"] if b.get("compare") else [])
    id = time.strftime("%Y%m%d-%H%M%S-") + hashlib.sha1(name.encode()).hexdigest()[:4]; p = W.Project(id)
    p.d = {"id": id, "name": name, "src": i["path"], "job": job, "gb": gb, "mode": b.get("mode", "auto"), "plan": {k: pl[k] for k in ("quant", "keep", "ratio", "bytes", "quality", "risk", "speed", "fits", "cut", "squeeze", "tmp")}, "eta0": pl["time"],
           "info": {k: i[k] for k in ("name", "arch", "bytes", "mtime", "experts", "used", "layers", "bits", "moe")}, "map_id": map_id(i, job), "order": order, "steps": {}, "status": "stopped", "threads": threads(),
           "out": os.path.join(W.DONE, name, name + ".gguf"), "created": int(time.time()), "diary": []}
    p.save(); RUN.projects[id] = p; RUN.start(id); return {"id": id}


def models(fresh=False):
    if fresh or time.time() - SCAN["t"] > 300:
        out = []; seen = set(); mine = os.path.normcase(W.WORK)
        for root in settings()["folders"] + KNOWN + [p for n, p in proc.places() if n == "Downloads"] + [W.DONE]:
            if not os.path.isdir(root): continue
            top = root.rstrip("\\/").count(os.sep)
            for d, ds, fs in os.walk(root):
                ds[:] = [x for x in ds if not x.startswith((".", "$")) and x not in ("node_modules", "venv", ".cache", "engine")] if d.count(os.sep) - top < 4 else []
                if os.path.normcase(d).startswith(mine): ds[:] = []; continue
                for f in fs:
                    if not scan.is_model(f): continue
                    p = os.path.join(d, f)
                    if os.path.normcase(p) in seen: continue
                    seen.add(os.path.normcase(p))
                    try: b = sum(os.path.getsize(x) for x in G.shards(p))
                    except (OSError, G.Bad): continue
                    if b > scan.MIN: out.append({"path": p, "name": G.nice_name(p, {}), "bytes": b, "folder": d})
        out += [m for m in SC.found.values() if os.path.normcase(m["path"]) not in seen and not os.path.normcase(m["path"]).startswith(mine) and os.path.isfile(m["path"])]     # found by a drive scan
        SCAN.update(t=time.time(), v=sorted(out, key=lambda m: -m["bytes"]))
    return SCAN["v"]


def browse(path):
    if not path:
        if proc.WIN: return {"path": "", "up": None, "dirs": [{"name": n, "path": p} for n, p in proc.places()] + [{"name": "Drive " + c + ":", "path": c + ":\\"} for c in string.ascii_uppercase if os.path.exists(c + ":\\")], "files": []}
        path = "/"
    path = os.path.abspath(path); dirs, files = [], []; other = False
    try:
        for e in os.scandir(path):
            try:
                if e.is_dir():
                    if not e.name.startswith(("$", ".")): dirs.append({"name": e.name, "path": e.path})
                elif e.name.lower().endswith(".gguf"): files.append({"name": e.name, "path": e.path, "bytes": e.stat().st_size})
                elif e.name.lower().endswith((".safetensors", ".bin")): other = True
            except OSError: pass
    except OSError: raise G.Bad("Windows doesn't let me open that folder.")
    up = os.path.dirname(path); k = lambda x: x["name"].lower()
    return {"path": path, "up": "" if up == path else up, "dirs": sorted(dirs, key=k), "files": sorted(files, key=k), "note": "This folder has a model that isn't in GGUF format. It must be converted to GGUF first." if other and not files else ""}


def brief(p):
    d = p.d
    return {k: d.get(k) for k in ("id", "name", "job", "gb", "status", "error", "plan", "info", "src", "out", "order", "steps", "created", "finished", "score", "score_original", "report", "result_bytes", "used_by_job", "eta0", "now", "mode")} | {"gone": d["status"] == "done" and not os.path.isfile(d["out"]), "hot": RUN.cur is p and RUN.hot, "diary": d.get("diary", [])[-30:]}


def loose():
    """Finished models that have no project any more. They are still shown in the list."""
    known = {os.path.normcase(p.d["out"]) for p in list(RUN.projects.values())}; out = []
    try: names = os.listdir(W.DONE)
    except OSError: return out
    for n in names:
        f = os.path.join(W.DONE, n, n + ".gguf")
        if os.path.normcase(f) not in known and os.path.isfile(f): out.append({"id": "file:" + n, "name": n, "status": "file", "out": f, "result_bytes": os.path.getsize(f), "created": int(os.path.getmtime(f))})
    return out


def remove(id):
    """Remove a project. When its model is finished, the model goes too. Only the app's own finished file can be touched, never a source model."""
    d = next((x for x in loose() if x["id"] == id), None) if str(id).startswith("file:") else RUN.projects[id].d
    if not d: raise G.Bad("This model is already gone.")
    out = os.path.abspath(d["out"]); same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)); home = os.path.dirname(out)
    if d["status"] in ("done", "file") and os.path.isfile(out):
        if not same(os.path.dirname(home), W.DONE) or same(out, d.get("src") or "?"): raise G.Bad("This file isn't in the Finished models folder, so the app doesn't delete it.")
        if any(same(p.d["src"], out) and p.d["status"] in ("working", "paused", "waiting") for p in RUN.projects.values()): raise G.Bad("This model is being compressed again right now. Stop that first.")
        if not proc.trash(out): raise G.Bad("The model could not be removed. Close the program that uses it, then try again.")
        try: os.rmdir(home)      # only when nothing else is in it
        except OSError: pass
        SCAN["t"] = 0
    if id in RUN.projects: RUN.remove(id)


def advice(id):
    """What to do after a result that is not good. -> {"why": ..., "gb": the next size to try or 0, "text": ...}"""
    d = RUN.projects[id].d; o = d.get("score_original")
    if o and o["total"] and o["passed"] / o["total"] < .55: return {"why": "source", "gb": 0, "text": "The original model got only %d of %d right too, so the weak answers come mostly from that model. Start with a better one." % (o["passed"], o["total"])}
    try: i = info(d["src"])
    except (G.Bad, OSError): return {"why": "gone", "gb": 0, "text": "The original model file isn't there any more, so the app can't try another size."}
    now = d["result_bytes"] / 1e9; g = i["bytes"] / 1e9
    try: had = G.plan(i, d["gb"], d.get("mode", "auto"))["quality"]      # judged with today's estimates, not those of the old run
    except G.Bad: had = 0
    for x in sorted({x for x, _ in G.steps(i)} if not i["can_cut"] else set(G.suggest(i, settings()["size"])) | {round(g * k, 1) if g < 20 else round(g * k) for k in (.3, .37, .45, .55, .65, .75, .85)}):
        if x <= now * 1.08: continue
        try: p = G.plan(i, x)
        except G.Bad: continue
        cut = d["plan"]["cut"] and p["keep"] > d["plan"]["keep"]
        if p["quality"] >= max(.92, had + .02) or (cut and not p["cut"]): return {"why": "size", "gb": x, "text": ("It keeps %s experts instead of %d." % ("all %d" % p["keep"] if not p["cut"] else p["keep"], d["plan"]["keep"]) if cut else "It keeps more detail.") + " That usually gives better answers."}
    return {"why": "none", "gb": 0, "text": "There is no better size left to try. This model doesn't get smaller without losing too much, so keep using the original."}


def state():
    ram = proc.ram(); disk = shutil.disk_usage(W.ROOT)
    return {"build": BUILD, "bin": proc.WIN, "projects": sorted([brief(p) for p in list(RUN.projects.values()) if not (p.d["job"] == "check" and p.d["status"] == "done")] + loose(), key=lambda p: p["created"], reverse=True), "queue": RUN.queue, "settings": settings(), "steps": dict(W.STEPS), "jobs": Q.NAMES, "scan": SC.state(),
            "pc": {"ram": round(ram[0]), "ram_free": round(ram[1]), "vram": round(gpu()[0]), "disk_free": round(disk.free / 1e9), "cpu": proc.cpu_temp(settings()["temp_file"])}, "engine": os.path.isfile(os.path.join(W.ENGINE, "llama-quantize" + W.EXE))}


def answers(id):
    p = RUN.projects[id]; a = W.rj(os.path.join(p.dir, "test-answers.json"), {}); b = W.rj(os.path.join(p.dir, "original-answers.json"), {})
    return [{"id": t["id"], "prompt": t["prompt"], "group": t["group"], "new": a.get(t["id"]), "old": b.get(t["id"])} for t in Q.exam(p.d["job"]) + Q.OPEN]


def act(path, b):
    id = b.get("id")
    if id is not None and id not in RUN.projects and not (path in ("/api/open", "/api/hide", "/api/remove") and str(id).startswith("file:")): raise G.Bad("This project is gone.")
    if path == "/api/create": return create(b)
    if path == "/api/check": return check(b["path"])
    if path == "/api/start": RUN.start(id)
    elif path == "/api/pause": RUN.pause(id, bool(b.get("on", True)))
    elif path == "/api/stop": RUN.halt(id)
    elif path == "/api/first": RUN.first(id)
    elif path == "/api/remove": remove(id)
    elif path == "/api/settings":
        s = {**DEF, **(W.rj(SETTINGS, {}) or {})}
        if "size" in b: s["size"] = min(2000, max(.1, float(b["size"])))
        if "gentle" in b: s["gentle"] = bool(b["gentle"])
        if "add_folder" in b and os.path.isdir(b["add_folder"]) and b["add_folder"] not in s["folders"]: s["folders"].append(b["add_folder"]); SCAN["t"] = 0
        if "drop_folder" in b: s["folders"] = [x for x in s["folders"] if x != b["drop_folder"]]; SCAN["t"] = 0
        W.wj(SETTINGS, s)
    elif path == "/api/scan":
        ok = {d["path"] for d in scan.drives()}; places = [x for x in b.get("places", []) if x in ok]
        if not places: raise G.Bad("Tick at least one drive.")
        if not SC.start(places): raise G.Bad("A scan is already running.")
    elif path == "/api/scan-stop": SC.stop()
    elif path == "/api/more":      # an older report without the open questions: ask only those
        p = RUN.projects[id]
        if p.d["status"] != "done" or not os.path.isfile(p.d["out"]): raise G.Bad("This model isn't there any more.")
        if not os.path.isfile(p.d["src"]): raise G.Bad("The original model file is gone. The app needs it here.")
        for x in ("test", "original"):
            if x in p.d["steps"]: p.d["steps"][x]["done"] = False
        p.set(status="stopped"); RUN.start(id)
    elif path == "/api/pickfile":
        s = W.rj(SETTINGS, {}) or {}; last = s.get("last_folder", ""); begin = last if last and os.path.isdir(last) else next((p for _, p in proc.places()), "")
        try: f = proc.pick_file(begin)
        except RuntimeError as e: raise G.Bad(str(e))
        if f and os.path.isfile(f): s = W.rj(SETTINGS, {}) or {}; s["last_folder"] = os.path.dirname(f); W.wj(SETTINGS, s)
        return {"path": f or "", "simple": f is None}
    elif path == "/api/hide":      # only the list on the left; no file or report is touched
        s = W.rj(SETTINGS, {}) or {}; live = {p["id"] for p in loose()} | set(RUN.projects); s["hidden"] = [x for x in s.get("hidden", []) if x != id and x in live] + ([id] if b.get("on") else []); W.wj(SETTINGS, s)
    elif path == "/api/open":
        file = next((x["out"] for x in loose() if x["id"] == id), "") if str(id).startswith("file:") else RUN.projects[id].d["out"] if id else ""; f = os.path.dirname(file) if file or id else W.DONE
        if not f or not os.path.isdir(f): raise G.Bad("The folder isn't there any more.")
        if proc.WIN: proc.show(f, file)
        elif shutil.which("xdg-open"): subprocess.Popen(["xdg-open", f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif path == "/api/quit": threading.Thread(target=lambda: (RUN.close(), time.sleep(.3), os._exit(0))).start()
    else: raise G.Bad("Unknown button.")
    return {"ok": True}


class H(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def out(s, code, body, kind="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        s.send_response(code); s.send_header("Content-Type", kind + ("" if kind.startswith("image/") else "; charset=utf-8")); s.send_header("Content-Length", str(len(b))); s.send_header("Cache-Control", "no-store"); s.send_header("X-Frame-Options", "DENY"); s.end_headers()
        try: s.wfile.write(b)
        except OSError: pass
    def guard(s, f):
        if s.headers.get("Host") not in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT): return s.out(403, {"error": "Not allowed"})   # only the app's own window
        try: s.out(200, f())
        except (G.Bad, W.Problem) as e: s.out(400, {"error": str(e)})
        except Exception as e:
            import traceback; traceback.print_exc(); s.out(500, {"error": "Something went wrong: %s" % e})
    def do_GET(s):
        from urllib.parse import parse_qs, urlsplit
        u = urlsplit(s.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/": return s.out(200, PAGE, "text/html")
        if u.path == "/logo.png": return s.out(200, LOGO, "image/png")
        r = {"/api/state": state, "/api/models": lambda: models("fresh" in q), "/api/browse": lambda: browse(q.get("path", "")), "/api/answers": lambda: answers(q["id"]), "/api/advice": lambda: advice(q["id"]), "/api/drives": scan.drives,
             "/api/inspect": lambda: look(q["path"]),
             "/api/plan": lambda: plan(q["path"], q["job"], float(q["gb"]), q.get("mode", "auto"), q.get("compare") == "1")}.get(u.path)
        s.guard(r) if r else s.out(404, {"error": "Not found"})
    def do_POST(s):
        n = int(s.headers.get("Content-Length") or 0); raw = s.rfile.read(min(n, 1 << 20))
        if s.headers.get("X-Compressor") != "1": return s.out(403, {"error": "Not allowed"})      # other web pages can't press the buttons
        s.guard(lambda: act(s.path, json.loads(raw or b"{}")))


def window():
    url = "http://127.0.0.1:%d/" % PORT
    pf = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    found = [os.path.join(b, *x) for b in pf if b for x in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))] if proc.WIN else [shutil.which(x) or "" for x in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    for p in found:
        if os.path.isfile(p): subprocess.Popen([p, "--app=" + url, "--window-size=1240,860"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); return
    webbrowser.open(url)


class Srv(ThreadingHTTPServer): daemon_threads = True; allow_reuse_address = not proc.WIN


def first():
    """-> the server, or None when the app already runs. An older copy that is not working on anything is closed and replaced."""
    from urllib.request import ProxyHandler, Request, build_opener
    ask = build_opener(ProxyHandler({})).open; url = "http://127.0.0.1:%d/api/" % PORT; asked = False
    for _ in range(40):
        try: return Srv(("127.0.0.1", PORT), H)
        except OSError: pass
        if not asked:
            try:
                with ask(url + "state", timeout=10) as r: st = json.loads(r.read())
                if not isinstance(st, dict) or not {"projects", "queue", "steps"} <= set(st) or st.get("build") == BUILD or st["queue"] or any(p["status"] in ("working", "paused", "waiting") for p in st["projects"]): return None
                ask(Request(url + "quit", b"{}", {"X-Compressor": "1", "Content-Type": "application/json"}), timeout=10).close(); asked = True
            except (OSError, ValueError): pass
        time.sleep(.25)
    return None


if __name__ == "__main__":
    if sys.stdout is None or proc.WIN: sys.stdout = sys.stderr = open(os.path.join(W.DATA, "app.log"), "a", encoding="utf-8", buffering=1)
    srv = first()
    if not srv: window(); sys.exit(0)      # already open: just show the window again
    RUN = W.Runner(); f = os.path.join(W.DATA, "found-models.json"); SC = scan.Scan(W.rj(f, []) or [], lambda v: W.wj(f, v), [W.WORK, W.ENGINE])
    if "--no-window" not in sys.argv: threading.Timer(.5, window).start()
    srv.serve_forever()
