"""Does the work, one project at a time. Every step is saved, so Stop, a restart or a power cut never means starting over."""
import json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.request
import focus, ggufinfo as G, proc, questions as Q

APP = os.path.dirname(os.path.abspath(__file__)); ROOT = os.environ.get("MC_ROOT") or os.path.dirname(APP)
JOBS, DATA, WORK, DONE = (os.path.join(ROOT, d) for d in ("projects", "data", "work", "Finished models"))
MAPS, FOCUS = os.path.join(DATA, "maps"), os.path.join(DATA, "focus")
ENGINE = os.environ.get("MC_ENGINE") or os.path.join(ROOT, "engine"); EXE = ".exe" if proc.WIN else ""
CHUNKS = int(os.environ.get("MC_CHUNKS", 32)); CTX = int(os.environ.get("MC_CTX", 2048))
STEPS = [("map", "Find what this job uses"), ("cut", "Cut the experts it doesn't need"), ("squeeze", "Compress what is left"), ("check", "Check the finished file"), ("test", "Test the new model"), ("original", "Test the original to compare")]
TAG = "AlaricTool"; MARK = "AI Model Trim by Alaric"      # the open mark on every finished model: in its file name, and inside as general.compressed_with
for d in (JOBS, MAPS, FOCUS, WORK, DONE): os.makedirs(d, exist_ok=True)
_http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Stopped(Exception): pass
class Problem(Exception): pass


def rj(p, d=None):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return d
def wj(p, v):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".new", "w", encoding="utf-8") as f: json.dump(v, f, indent=1); f.flush(); os.fsync(f.fileno())
    for n in range(20):
        try: os.replace(p + ".new", p); return
        except PermissionError: time.sleep(.1)      # Windows: somebody is reading it right now
    os.replace(p + ".new", p)
def gone(*ps):
    for p in ps:
        try: os.remove(p)
        except OSError: pass


# Files without a chat format inside: use the one that belongs to the family
TALK = {"gpt-oss": os.path.join(APP, "formats", "gpt-oss.jinja")}
def final(t):
    """Only the answer, without the thinking before it."""
    if "<|channel|>" in t:      # gpt-oss writes: <|channel|>analysis<|message|>...<|end|><|start|>assistant<|channel|>final<|message|>the answer
        a = re.split(r"<\|channel\|>\s*final", t)
        if len(a) > 1: t = re.split(r"<\|(?:end|return|start|call)\|>", re.sub(r"^[^<\n]{0,40}<\|message\|>|^\|?>", "", a[-1]))[0].strip()
    return re.sub(r"(?s)^.*?</think[^>]*>", "", t)
CHECKS = os.path.join(DATA, "checks.json")
def check_key(i, path): return "%s|%d|%d" % (os.path.normcase(path), i["bytes"], i["mtime"])


class Project:
    def __init__(s, id): s.id = id; s.dir = os.path.join(JOBS, id); s.file = os.path.join(s.dir, "project.json"); s.lock = threading.RLock(); s.d = rj(s.file)
    def save(s):
        with s.lock: wj(s.file, s.d)
    def set(s, **k):
        with s.lock: s.d.update(k); s.save()
    def step(s, name, **k):
        with s.lock: s.d["steps"].setdefault(name, {}).update(k); s.save()
    def say(s, t):
        with s.lock:
            s.d.setdefault("diary", []).append([int(time.time()), t]); s.d["diary"] = s.d["diary"][-200:]; s.save()
    @property
    def temp(s): return os.path.join(WORK, s.id)


class Runner:
    """One thread works through the queue."""
    def __init__(s):
        s.projects = {}; s.queue = []; s.cur = None; s.child = None; s.paused = False; s.hot = False; s.stop = threading.Event(); s.wake = threading.Event(); s.lock = threading.RLock(); s.closing = False
        for id in sorted(os.listdir(JOBS)):
            p = Project(id)
            if not p.d: continue
            s.projects[id] = p
            if p.d["status"] in ("working", "paused", "waiting"):
                p.d["status"] = "stopped"; p.say("The app or the PC was closed. Press Resume to carry on.")
        threading.Thread(target=s.loop, daemon=True).start(); threading.Thread(target=s.watch, daemon=True).start()

    # ---- buttons
    def start(s, id):
        with s.lock:
            p = s.projects[id]
            if s.cur is p:
                if s.paused: s.pause(id, False)
                return
            if id in s.queue or p.d["status"] == "done": return
            s.queue.append(id); p.set(status="waiting", error=""); s.wake.set()
    def pause(s, id, on=True):
        with s.lock:
            p = s.projects[id]
            if s.cur is not p or s.stop.is_set() or s.paused == on: return
            s.paused = on; (proc.freeze if on and not s.hot else proc.unfreeze if not on and not s.hot else lambda c: None)(s.child)
            p.d["status"] = "paused" if on else "working"; p.say("Paused" if on else "Carrying on")
    def halt(s, id):
        with s.lock:
            p = s.projects[id]
            if id in s.queue: s.queue.remove(id); p.set(status="stopped"); return
            if s.cur is p: s.stop.set(); proc.end(s.child)
    def first(s, id):
        with s.lock:
            if id in s.queue: s.queue.remove(id); s.queue.insert(0, id)
    def remove(s, id):
        with s.lock:
            if s.cur is s.projects[id]: raise G.Bad("Stop this project first.")
            if id in s.queue: s.queue.remove(id)
            p = s.projects.pop(id)
        shutil.rmtree(p.temp, ignore_errors=True); shutil.rmtree(p.dir, ignore_errors=True)   # its own temporary files and notes only
    def close(s):
        s.closing = True
        with s.lock:
            for id in list(s.queue): s.halt(id)
            c = s.cur
        if c: s.halt(c.id)
        for _ in range(100):
            if not s.cur: break
            time.sleep(.1)

    # ---- the background thread
    def loop(s):
        while True:
            s.wake.wait(1); s.wake.clear()
            with s.lock:
                if s.closing or not s.queue: continue
                p = s.cur = s.projects[s.queue.pop(0)]; s.stop.clear(); s.paused = s.hot = False
            p.set(status="working", error=""); proc.awake(True)
            try: s.work(p); p.set(status="done", finished=int(time.time())); p.say("Finished")
            except Stopped: p.set(status="stopped"); p.say("Stopped. Everything finished so far is saved.")
            except (Problem, G.Bad, focus.NoTexts) as e: p.set(status="problem", error=str(e)); p.say("Problem: " + str(e))
            except Exception as e:
                import traceback
                with open(os.path.join(p.dir, "crash.txt"), "a", encoding="utf-8") as f: f.write(time.ctime() + "\n" + traceback.format_exc() + "\n")
                p.set(status="problem", error="Something unexpected happened: %s" % e); p.say("Problem: %s" % e)
            finally:
                proc.end(s.child); st = p.d["steps"].get(p.d.get("now"), {})
                if st and not st.get("done"): p.step(p.d["now"], took=int(st.get("took", 0) + time.time() - st.get("started", time.time())), eta=None)
                with s.lock: s.child = None; s.cur = None; s.paused = s.hot = False
                proc.awake(False); s.wake.set()

    def watch(s):
        """Heat guard: 90 degrees or more three times in a row = freeze until it is 78 or less."""
        n = 0
        while True:
            time.sleep(5)
            if not s.cur: n = 0; continue
            t = proc.cpu_temp((rj(os.path.join(DATA, "settings.json"), {}) or {}).get("temp_file"))
            with s.lock:
                if not s.cur: continue
                if s.hot:
                    if t is None or t <= 78:
                        s.hot = False; s.cur.say("The CPU is cool again. Carrying on.")
                        if not s.paused: proc.unfreeze(s.child)
                elif t is not None and t >= 90:
                    n += 1
                    if n >= 3:
                        n = 0; s.hot = True; s.cur.say("The CPU reached %.0f °C. Resting until it cools down." % t)
                        if not s.paused: proc.freeze(s.child)
                else: n = 0

    def ok(s):
        if s.stop.is_set(): raise Stopped()
    def hold(s):
        while (s.paused or s.hot) and not s.stop.is_set(): time.sleep(.3)
        s.ok()

    def launch(s, args, log, env=None):
        s.hold()
        with s.lock:
            s.ok(); s.child = proc.start(args, log, env, ENGINE if os.path.dirname(str(args[0])) == ENGINE else APP)
            if s.paused or s.hot: proc.freeze(s.child)
        return s.child

    def run(s, p, name, args, line=None, tick=None, env=None):
        """Runs a helper to its end. line(text) gets every new line, tick() runs about once a second."""
        path = os.path.join(p.dir, name + ".log")
        with open(path, "ab") as log:
            log.write(("\n=== %s\n%s\n" % (time.ctime(), subprocess.list2cmdline([str(a) for a in args]))).encode()); log.flush(); at = log.tell()
            c = s.launch(args, log, env); rest = ""
            with open(path, "rb") as r:
                r.seek(at)
                while True:
                    end = c.poll() is not None; t = rest + r.read().decode("utf-8", "replace"); *ls, rest = re.split(r"[\r\n]", t)
                    for l in ls + ([rest] if end else []):
                        if line and l.strip(): line(l)
                    if tick and not end: tick()
                    if end: break
                    s.ok()
                    if not s.paused and shutil.disk_usage(ROOT).free < 5e9: proc.end(c); raise Problem("Drive is almost full (less than 5 GB). Free some space, then press Resume.")
                    time.sleep(.5)
        s.ok(); return c.returncode, path

    def tail(s, path, n=900):
        with open(path, "rb") as f: f.seek(max(0, os.path.getsize(path) - n)); return f.read().decode("utf-8", "replace")

    # ---- the steps
    def work(s, p):
        d = p.d; i = G.inspect(d["src"])
        if (i["bytes"], i["mtime"]) != (d["info"]["bytes"], d["info"]["mtime"]): raise Problem("The original model file changed since this project was made. Make a new project.")
        p.i = i; f = {"map": s.do_map, "cut": s.do_cut, "squeeze": s.do_squeeze, "check": s.do_check, "test": s.do_test, "original": s.do_original, "ask": s.do_ask}
        for name in d["order"]:
            if d["steps"].get(name, {}).get("done"): continue
            s.hold(); d["now"] = name; p.step(name, started=time.time(), pct=d["steps"].get(name, {}).get("pct", 0), eta=None); f[name](p)
            p.step(name, done=True, pct=100, eta=None, took=int(d["steps"][name].get("took", 0) + time.time() - d["steps"][name]["started"]))
        shutil.rmtree(p.temp, ignore_errors=True)
        if d["job"] != "check": d["report"] = s.report(p); p.save()

    def progress(s, p, name, pct, eta=None, note=None):
        st = p.d["steps"][name]
        if s.paused or s.hot: return
        if int(pct * 10) != int(st.get("pct", 0) * 10) or note != st.get("note") or time.time() - st.get("seen", 0) > 20:
            p.step(name, pct=round(min(pct, 99.9), 1), eta=eta, note=note, seen=time.time())

    def map_dir(s, d): return os.path.join(MAPS, d["map_id"])

    def do_map(s, p):
        d = p.d; md = s.map_dir(d); os.makedirs(md, exist_ok=True); final, good, live, inf = (os.path.join(md, x) for x in ("map.imatrix", "saved.imatrix", "live.imatrix", "info.json"))
        info = rj(inf, {"done": 0, "head": 0, "chunks": CHUNKS})
        if os.path.exists(final): p.say("This job map was already made, so this step is skipped."); return
        k = next((x for x in rj(os.path.join(DATA, "known-maps.json"), []) if x["job"] == d["job"] and x["bytes"] == p.i["bytes"] and os.path.normcase(x["model"]) == os.path.normcase(d["src"]) and os.path.isfile(x["map"])), None)
        if k and not info["done"]:
            p.say("Using the map made earlier for this model and job (%d of %d parts)." % (k["chunks"], CHUNKS)); s.copy(p, k["map"], final if k["chunks"] >= CHUNKS else good)
            if k["chunks"] >= CHUNKS: wj(inf, {"done": CHUNKS, "head": CHUNKS, "chunks": CHUNKS}); return
            info = {"done": k["chunks"], "head": G.header(good)[0].get("imatrix.chunk_count", k["chunks"]), "chunks": CHUNKS}; wj(inf, info)
        base, head = info["done"], info["head"]; left = CHUNKS - base; big = p.i["bytes"] > 60e9; t0 = [None, 0]
        args = [os.path.join(ENGINE, "llama-imatrix" + EXE), "-m", d["src"], "-f", s.focus(p), "-o", live, "-c", CTX, "-b", CTX, "-ub", CTX, "--chunks", left, "-ofreq", 1 if big else 4,
                "-ngl", 99 if p.i["bytes"] / 2**30 < proc.gpu()[1] - 2 else 0, "-t", d["threads"]]
        lay = p.i.get("blocks") or 0; room = int(lay * max(0, proc.gpu()[1] - 3) / max(1e-9, p.i["bytes"] / 2**30)); some = 0
        if info.get("cpu"): args[args.index("-ngl") + 1] = 0; args += ["--no-op-offload"]
        elif args[args.index("-ngl") + 1] == 0 and lay and room >= lay * .1: some = min(room, lay); args[args.index("-ngl") + 1] = some; args += ["--no-op-offload"]      # a part of the model lives on the graphics card
        if base: args += ["--in-file", good, "--from-chunk", base]; p.say("Carrying on from part %d of %d." % (base + 1, CHUNKS))
        gone(live); saved = [0]; seen = [base]

        def line(l):
            for m in re.finditer(r"\[(\d+)\]-?[\d.]+(?:nan)?,", l): seen[0] = max(seen[0], base + int(m.group(1))); t0[0] = t0[0] or time.time() - 1; t0[1] += 1
        def tick():
            n = seen[0] - base; per = (time.time() - p.d["steps"]["map"]["started"]) / n if n else None
            s.progress(p, "map", seen[0] * 100 / CHUNKS, int(per * (CHUNKS - seen[0])) if per else None, "Part %d of %d" % (min(seen[0] + 1, CHUNKS), CHUNKS))
            try:       # keep a safe copy of the newest complete save
                st = os.stat(live)
                if st.st_mtime == saved[0] or time.time() - st.st_mtime < 2: return
                kv, _, _, end = G.header(live)
                if st.st_size < end: return
                h = kv.get("imatrix.chunk_count", 0); real = base + h - head - 1       # the newest part is only half in there, so it is measured again
                if real <= info["done"] or real <= 0: saved[0] = st.st_mtime; return
                shutil.copyfile(live, good + ".new")
                if os.stat(live).st_mtime != st.st_mtime: return
                os.replace(good + ".new", good); saved[0] = st.st_mtime; info.update(done=real, head=h); wj(inf, info)
            except (OSError, G.Bad, ValueError): pass
        code, log = s.run(p, "map", args, line, tick); bad = not code and os.path.exists(live) and s.lost(p, live)
        if code or not os.path.exists(live) or bad:
            t = s.tail(log)
            if (bad or some or "inconsistent size" in t) and not info.get("cpu"):
                # some models: parts lent to the graphics card lose their names, so the helper can't tell the experts apart. Start again on the processor only
                gone(live, good, good + ".new"); wj(inf, {"done": 0, "head": 0, "chunks": CHUNKS, "cpu": True})
                p.say("The graphics card can't make the map of this model safely. Making it on the processor instead. This is slower."); return s.do_map(p)
            if bad: raise Problem("The map doesn't cover all experts of this model, so I stopped before cutting anything.")
            if "tokenized to only" in t or "not enough tokens" in t: raise Problem("The example text for this job is too short. It needs about 300 KB of text.")
            raise Problem("The map could not be made. " + s.why(t))
        os.replace(live, final); gone(good, good + ".new"); wj(inf, {"done": CHUNKS, "head": 0, "chunks": CHUNKS})

    def focus(s, p):
        """The text the model reads while the app watches its experts. Downloaded once from public datasets, or the user's own."""
        f = focus.find(FOCUS, p.d["job"])
        if not f:
            p.say("Getting the example texts for this job from public datasets on huggingface.co.")
            f = focus.build(FOCUS, p.d["job"], s.hold, lambda x: s.progress(p, "map", 0, None, "Getting example texts, %d%%" % x))
        return f

    def lost(s, p, imat):
        """Is there an expert part of the model that the map knows nothing about?"""
        if not p.i["moe"]: return False
        known = {t[0][:-8] for t in G.header(imat)[1] if t[0].endswith(".in_sum2")}
        return any(G.BIG.match(t[0]) and t[0] not in known for x in G.shards(p.d["src"]) for t in G.header(x)[1])

    def copy(s, p, a, b):
        with open(a, "rb") as i, open(b + ".new", "wb") as o:
            while True:
                s.hold(); c = i.read(1 << 26)
                if not c: break
                o.write(c)
        os.replace(b + ".new", b)

    def why(s, t):
        l = t.lower()
        if "unknown model architecture" in l: return "The engine doesn't support this kind of model yet."
        if "out of memory" in l or "failed to allocate" in l or "unable to allocate" in l: return "There was not enough free memory. Close other big apps, then press Resume."
        if "missing importance matrix" in l: return "One part of the model has no map data."
        return "The last words of the helper were: " + " ".join([x for x in t.split("\n") if x.strip()][-2:])[-300:]

    def need(s, gb, what):
        free = shutil.disk_usage(ROOT).free / 1e9
        if free < gb: raise Problem("Not enough disk space for this step (%s): it needs %.0f GB and %.0f GB is free. Nothing was deleted. Free some space, then press Resume." % (what, gb, free))

    def do_cut(s, p):
        d = p.d; os.makedirs(p.temp, exist_ok=True); tgt = os.path.join(p.temp, "cut.gguf") if d["plan"]["squeeze"] else d["out"] + ".part-cut"; prog = os.path.join(p.temp, "cut-progress.json")
        def note():
            k = rj(os.path.join(p.dir, "kept.json"), {})
            if k: p.set(used_by_job=k["used_by_job"]); p.say("Kept %d of %d experts. They do about %s%% of this job's work." % (k["kept"], k["experts"], k["used_by_job"]))
        if os.path.exists(tgt): return note()
        size = d["plan"]["tmp"] if d["plan"]["squeeze"] else d["plan"]["bytes"]; have = os.path.getsize(tgt + ".part") if os.path.exists(tgt + ".part") else 0
        s.need((size - have + (d["plan"]["bytes"] if d["plan"]["squeeze"] else 0)) / 1e9 + 8, "cutting")
        os.makedirs(os.path.dirname(d["out"]), exist_ok=True); cfg = os.path.join(p.temp, "cut.json"); t0 = [None, 0]
        wj(cfg, {"src": d["src"], "imatrix": os.path.join(s.map_dir(d), "map.imatrix"), "keep": d["plan"]["keep"], "out": tgt, "progress": prog, "map": os.path.join(p.dir, "kept.json"), "out_imatrix": os.path.join(p.temp, "cut.imatrix"), "job": d["job"]})

        def line(l):
            m = re.match(r"progress ([\d.]+)%", l)
            if m:
                x = float(m.group(1))
                if t0[0] is None: t0[0] = time.time(); t0[1] = x
                v = x - t0[1]; s.progress(p, "cut", x, int((time.time() - t0[0]) / v * (100 - x)) if v > 1 else None)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}; env["PYTHONIOENCODING"] = "utf-8"
        code, log = s.run(p, "cut", [sys.executable.replace("pythonw", "python"), os.path.join(APP, "cut.py"), cfg], line, env=env)
        if code: raise Problem("The cut did not finish. " + s.why(s.tail(log)))
        note()

    def types_file(s, p, src, imat):
        """Parts the map knows nothing about keep a safe quality. Without this the compressor stops or ruins them."""
        ts = [t for x in G.shards(src) for t in G.header(x)[1]]; known = {t[0][:-8] for t in G.header(imat)[1] if t[0].endswith(".in_sum2")}; out = []
        for name, ne, ty, _, b in ts:
            if len(ne) < 2 or not name.endswith("weight") or "_norm.weight" in name or "ffn_gate_inp.weight" in name or name in ("token_embd.weight", "output.weight", "per_layer_token_embd.weight"): continue
            if name in known and "indexer.attn_k" not in name: continue
            n = 1
            for x in ne: n *= x
            keep = (ty in ("F32", "F16", "BF16") and b < 64e6) or (ty not in ("F32", "F16", "BF16") and b * 8 / n <= 8.6)
            out.append("^%s$=%s" % (re.escape(name).replace("\\-", "-"), ty if keep else "Q8_0"))
        f = os.path.join(p.temp, "safe-parts.txt"); open(f, "w").write("\n".join(out) + "\n"); emb = next((t for t in ts if t[0] == "token_embd.weight"), None)
        return f if out else None, len(out), emb

    def do_squeeze(s, p):
        d = p.d; cut = os.path.join(p.temp, "cut.gguf"); src = cut if d["plan"]["cut"] else d["src"]; os.makedirs(p.temp, exist_ok=True); os.makedirs(os.path.dirname(d["out"]), exist_ok=True)
        imat = os.path.join(p.temp, "cut.imatrix") if d["plan"]["cut"] else os.path.join(s.map_dir(d), "map.imatrix"); part = d["out"] + ".part"
        if os.path.exists(d["out"] + ".part-cut"): gone(cut, imat if d["plan"]["cut"] else ""); return      # it was finished just before the app closed
        gone(part)
        s.need(d["plan"]["bytes"] / 1e9 + 8, "compressing"); f, n, emb = s.types_file(p, src, imat); args = [os.path.join(ENGINE, "llama-quantize" + EXE), "--allow-requantize", "--override-kv", "general.compressed_with=str:" + MARK, "--imatrix", imat]
        if emb: args += ["--token-embedding-type", "Q8_0" if emb[2] in ("F32", "F16", "BF16", "Q8_0") else emb[2]]
        # Dry run: some "3 bit" recipes put a few parts in 2 bit. Find them first and move them up. Never 2 bit.
        low = []; grow = {}; kept = set()

        def dry(l):
            m = re.match(r".*?\]\s+(\S+)\s+-\s+\[.*type =\s*(\w+), size =\s*([\d.]+) MiB ->\s*([\d.]+) MiB", l)
            if m and float(m.group(4)) >= float(m.group(3)) and m.group(1) != "token_embd.weight" and m.group(1) not in kept and m.group(2).upper() not in G.TWO_BIT: grow[m.group(1)] = m.group(2)
            m = re.match(r".*?\]\s+(\S+)\s+-\s+\[.*\((\w+)\)\s*$", l)
            if m and m.group(2).upper() in G.TWO_BIT: low.append(m.group(1))
        f = f or os.path.join(p.temp, "safe-parts.txt"); same = 0
        for n_try in range(3):
            low.clear(); grow.clear(); code, log = s.run(p, "dry-run", args[:1] + ["--dry-run"] + args[1:] + (["--tensor-type-file", f] if os.path.getsize(f) > 2 else []) + [src, part, d["plan"]["quant"], 4], dry)
            if code: raise Problem("This model can't be compressed this way. " + s.why(s.tail(log, 3000)))
            if not low and not grow: break
            with open(f, "a", encoding="utf-8") as h: h.writelines("^%s$=%s\n" % (re.escape(x).replace("\\-", "-"), "Q4_K" if p.i["moe"] else "IQ3_S") for x in low if x not in grow)
            with open(f, "a", encoding="utf-8") as h: h.writelines("^%s$=%s\n" % (re.escape(x).replace("\\-", "-"), t) for x, t in grow.items())
            n += len(low); same += len(grow); kept |= set(grow)
        if low: raise Problem("Some parts would become 2 bit, so I stopped before compressing.")
        if same: p.say("%d parts can't get smaller, so they stay as they are." % same)
        if n or same: args += ["--tensor-type-file", f]
        if n: p.say("%d small sensitive parts keep a higher quality." % n)
        args += [src, part, d["plan"]["quant"], max(4, d["threads"] * (2 if d["threads"] >= 16 else 1))]; ts = [t for x in G.shards(src) for t in G.header(x)[1]]; tot = sum(t[4] for t in ts); cum = [0]; t0 = time.time()
        for t in ts: cum.append(cum[-1] + t[4])

        def line(l):
            m = re.search(r"\[\s*(\d+)/\s*(\d+)\]", l)
            if m:
                k = min(int(m.group(1)) - 1, len(cum) - 1); x = cum[k] * 100 / tot; s.progress(p, "squeeze", x, int((time.time() - t0) / x * (100 - x)) if x > 2 else None, "Part %s of %s" % m.groups())
        code, log = s.run(p, "squeeze", args, line)
        if code or not os.path.exists(part): gone(part); raise Problem("Compressing did not finish. " + s.why(s.tail(log, 3000)))
        os.replace(part, d["out"] + ".part-cut"); p.step("squeeze", pct=100); gone(cut, imat if d["plan"]["cut"] else "")

    def do_check(s, p):
        d = p.d; f = d["out"] + ".part-cut" if os.path.exists(d["out"] + ".part-cut") else d["out"]
        if not os.path.exists(f): raise Problem("The finished file is missing.")
        kv, ts, _, end = G.header(f)
        if os.path.getsize(f) < end: raise Problem("The finished file is too short.")
        two = [t[0] for t in ts if t[2] in G.TWO_BIT]; src2 = {t[0] for x in G.shards(d["src"]) for t in G.header(x)[1] if t[2] in G.TWO_BIT}
        if set(two) - src2: raise Problem("Some parts came out as 2 bit (%s). That is never allowed, so this file was not accepted." % two[0])
        a = kv.get("general.architecture"); n = kv.get(a + ".expert_count", 0); n = max(n) if isinstance(n, list) else n
        if d["plan"]["cut"] and n != d["plan"]["keep"]: raise Problem("The finished file has the wrong number of experts.")
        if f != d["out"]: os.replace(f, d["out"])
        d["result_bytes"] = os.path.getsize(d["out"]); p.say("The file is complete: %.1f GB, no 2-bit parts." % (d["result_bytes"] / 1e9))

    # ---- the exam
    def serve(s, p, model, info, log):
        """Starts the model. Tries the fastest way first, then safer ways."""
        g = info["bytes"] / 2**30; free = proc.gpu()[1]; ways = []
        if free and g < free - 1.5: ways.append(["-ngl", 99])
        if free: ways += [["-ngl", 99, "-cmoe"], ["-ngl", 12, "-cmoe"]] if info["moe"] else [["-ngl", max(1, int(40 * (free - 2) / g))]]
        ways.append(["-ngl", 0])
        for w in ways:
            so = socket.socket(); so.bind(("127.0.0.1", 0)); port = so.getsockname()[1]; so.close()
            c = s.launch([os.path.join(ENGINE, "llama-server" + EXE), "-m", model, "--host", "127.0.0.1", "--port", port, "-c", 4096, "-np", 1, "--jinja", *(["--chat-template-file", TALK[info["arch"]]] if not info["template"] and info["arch"] in TALK else []), "--no-webui", "--no-warmup", "-fit", "off", "-t", p.d["threads"], *w], log)
            t0 = time.time()
            while c.poll() is None and time.time() - t0 < 1800:
                s.ok()
                if s.paused or s.hot: t0 = time.time()
                try:
                    with _http.open("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                        if r.status == 200: return c, port
                except OSError: time.sleep(1)
            proc.end(c); s.ok()
        raise Problem("The model could not be started for the test. " + s.why(s.tail(log.name)))

    def ask(s, port, t, think):
        body = {"messages": [{"role": "user", "content": t["prompt"]}], "temperature": 0, "seed": 42, "max_tokens": t["max"] + think[1]}
        if think[0]: body["chat_template_kwargs"] = think[0]
        if Q.tools_of(t): body["tools"] = Q.tools_of(t)
        box = {}

        def go():
            try:
                r = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, json.dumps(body).encode(), {"Content-Type": "application/json"})
                with _http.open(r, timeout=14400) as h: box["o"] = json.load(h)
            except urllib.error.HTTPError as e: box["http"] = e.read().decode("utf-8", "replace")[:300]
            except Exception as e: box["e"] = e
        th = threading.Thread(target=go, daemon=True); th.start()
        while th.is_alive(): th.join(.5); s.ok()
        s.ok()
        if "o" in box: return box["o"]
        if "http" in box: return {"refused": box["http"]}
        raise Problem("The model stopped answering during the test (%s). Press Resume to try again from this question." % box.get("e"))

    def exam(s, p, step, model, info):
        d = p.d; qs = Q.skills() if d["job"] == "check" else Q.exam(d["job"]) + Q.OPEN; f = os.path.join(p.dir, step + "-answers.json"); done = rj(f, {}); tpl = info["template"] or (open(TALK[info["arch"]], encoding="utf-8").read() if info["arch"] in TALK else ""); kw = {}
        if "no_think" in tpl and "reasoning_effort" in tpl: kw["reasoning_effort"] = "no_think"
        elif "reasoning_effort" in tpl: kw["reasoning_effort"] = "low"
        if "enable_thinking" in tpl: kw["enable_thinking"] = False
        thinks = "think" in tpl.lower() or "reasoning" in tpl.lower(); think = (kw, 0 if kw.get("reasoning_effort") == "no_think" else 1200 if thinks else 0)
        if len(done) < len(qs):
            s.progress(p, step, len(done) * 100 / len(qs), None, "Loading the model")
            with open(os.path.join(p.dir, step + ".log"), "ab") as log:
                c, port = s.serve(p, model, info, log); t0 = time.time(); n0 = len(done)
                for n, t in enumerate(qs):
                    if t["id"] in done: continue
                    s.hold(); k = len(done) - n0; s.progress(p, step, len(done) * 100 / len(qs), int((time.time() - t0) / k * (len(qs) - len(done))) if k else None, "Question %d of %d" % (len(done) + 1, len(qs)))
                    o = s.ask(port, t, think)
                    if "refused" in o: done[t["id"]] = {"result": "FAIL", "why": "the model gave a damaged answer, or could not take this question", "text": o["refused"], "group": t["group"], "prompt": t["prompt"], "speed": 0, "n": 0}
                    else:
                        ch = o["choices"][0]; m = ch["message"]; calls = []
                        for x in m.get("tool_calls") or []:
                            try: a = json.loads(x["function"].get("arguments") or "{}")
                            except ValueError: a = {}
                            calls.append({"name": x["function"]["name"], "args": a})
                        text = final(m.get("content") or ""); r, why = Q.grade(t, text, calls, ch.get("finish_reason")); tm = o.get("timings") or {}
                        done[t["id"]] = {"result": r, "why": why, "text": text[:4000], "calls": calls, "group": t["group"], "prompt": t["prompt"], "speed": tm.get("predicted_per_second") or 0, "n": tm.get("predicted_n") or 0, "first": round((tm.get("prompt_ms") or 0) / 1000, 1)}
                    wj(f, done)
                proc.end(c)
        return s.score(done)

    def score(s, done):
        g = {}; opened = [v for v in done.values() if v["group"] == "Open"]; marked = [v for v in done.values() if v["group"] != "Open"]
        for v in marked: a = g.setdefault(v["group"], [0, 0]); a[1] += 1; a[0] += v["result"] == "PASS"
        n = sum(v["n"] for v in done.values() if v["speed"]); sec = sum(v["n"] / v["speed"] for v in done.values() if v["speed"])
        return {"passed": sum(v["result"] == "PASS" for v in marked), "total": len(marked), "limit": sum(v["result"] == "LIMIT" for v in marked), "words": round(sum(len(v["text"].split()) for v in opened) / len(opened)) if opened else None, "groups": g, "speed": round(n / sec, 2) if sec else 0,
                "first": round(sum(v.get("first", 0) for v in done.values()) / max(1, len(done)), 1), "stuck": sum("stuck" in v["why"] or "did not stop" in v["why"] for v in done.values())}

    def do_ask(s, p):
        """What is this model good at? Every job question once, to the original. The result is kept for this file."""
        s.exam(p, "ask", p.d["src"], p.i); a = rj(os.path.join(p.dir, "ask-answers.json"), {}); r = {}
        for j in Q.SKILLS: r[j] = [sum(a[t["id"]]["result"] == "PASS" for t in Q.JOB[j]), len(Q.JOB[j])]
        c = rj(CHECKS, {}) or {}; c[check_key(p.d["info"], p.d["src"])] = r; wj(CHECKS, c)

    def do_test(s, p): r = s.exam(p, "test", p.d["out"], G.inspect(p.d["out"])); p.set(score=r); p.say("Test: %d of %d correct, %s word pieces per second." % (r["passed"], r["total"], r["speed"]))
    def do_original(s, p): r = s.exam(p, "original", p.d["src"], p.i); p.set(score_original=r); p.say("Original: %d of %d correct." % (r["passed"], r["total"]))

    def report(s, p):
        a, b = p.d["score"], p.d.get("score_original"); r = a["passed"] / a["total"]; rel = a["passed"] / b["passed"] if b and b["passed"] else None; why = []
        chat = a["groups"].get("Chat and stopping", [1, 1]); tool = a["groups"].get("Using tools", [1, 1])
        v = "good" if (r >= .8 or (rel and rel >= .95 and r >= .6)) else "care" if r >= .6 else "no"
        if a["stuck"]: why.append("it got stuck or didn't stop talking %d time%s" % (a["stuck"], "" if a["stuck"] == 1 else "s")); v = "no" if a["stuck"] > 2 else "care" if v == "good" else v
        if chat[0] < chat[1] and v == "good": v = "care"; why.append("it made a mistake in the chat test")
        if tool[0] < tool[1]:
            why.append("it doesn't use tools correctly, so it can only talk"); v = "care" if v == "good" else v
            if p.d["job"] == "hand": v = "no"
        if a.get("words") is not None and b and b.get("words") and a["words"] < b["words"] * .5: why.append("its open answers are much shorter than the original's"); v = "care" if v == "good" else v
        if rel is not None: why.append("it scored at least as well as the original in this small test" if rel >= 1 else "it keeps about %d%% of the original's score" % round(rel * 100))
        return {"verdict": v, "why": why, "score": round(r * 100)}
