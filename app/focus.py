"""Example texts for each job. The model reads them while the app measures which experts it uses.

They are built once from public datasets (Hugging Face's rows service, no account needed) and kept in data/focus.
To use your own text instead, save about 300 KB or more of typical work as data/focus/my-<job>.txt, for example my-coder.txt."""
import hashlib, json, os, random, re, time, urllib.parse, urllib.request

PARTS = ("brain", "coder", "researcher", "installer", "hand")
JOBS = ("general",) + PARTS
TARGET = 420_000                         # characters, about 100k tokens
API = os.environ.get("MC_ROWS_API", "https://datasets-server.huggingface.co/rows")
CODE = ("theblackcat102/evol-codealpaca-v1", "default", "train"); CHAT = ("HuggingFaceH4/ultrachat_200k", "default", "test_sft")


def find(folder, job):
    for n in ("my-%s.txt" % job, "%s.txt" % job):
        p = os.path.join(folder, n)
        if os.path.isfile(p): return p


def own_id(folder, job):
    """Changes when the user's own text changes, so the app then makes a new map."""
    p = os.path.join(folder, "my-%s.txt" % job)
    if not os.path.isfile(p): return ""
    with open(p, "rb") as f: return hashlib.sha1(f.read()).hexdigest()


class NoTexts(Exception): pass


def rows(source, start, count, check):
    ds, cfg, split = source; got = 0
    while got < count:
        check(); n = min(100, count - got); url = API + "?" + urllib.parse.urlencode(dict(dataset=ds, config=cfg, split=split, offset=start + got, length=n))
        for k in range(5):
            try:
                with urllib.request.urlopen(url, timeout=60) as r: page = json.load(r)["rows"]
                break
            except Exception as e:
                last = e
                for _ in range(20 * (k + 1)): check(); time.sleep(.25)
        else: raise NoTexts("The example texts could not be downloaded from huggingface.co (%s). Check the internet connection and press Resume, or add your own text (see docs/how-it-works.md)." % last)
        if not page: return
        for p in page: yield p["row"]
        got += len(page)


def talk(ms): return "\n".join("%s: %s" % (m.get("role") or m.get("from") or "user", m.get("content") or m.get("value") or "") for m in ms)
def task(r): return "Task: %s\n\n%s" % (r["instruction"], r["output"])


def sources(job, check):
    code = lambda a, n, pat: (task(r) for r in rows(CODE, a, n, check) if re.search(pat, r["instruction"], re.I))
    if job == "coder": yield from code(20000, 4000, r"javascript|html|css|game|3d|blender|godot|shader|\bui\b|canvas|python|c\+\+|debug|fix")
    elif job == "installer": yield from code(0, 12000, r"\b(install|pip|npm|conda|docker|powershell|bash|shell|path|environment variable|dependency|version|cuda|driver|setup)\b")
    elif job == "brain":      # half conversation, half step-by-step thinking
        a = (talk(r["messages"][:4]) for r in rows(CHAT, 0, 1500, check)); b = ("Question: %s\nThinking step by step: %s" % (r["question"], r["answer"]) for r in rows(("openai/gsm8k", "main", "train"), 0, 4000, check))
        for x in a:
            yield x
            for _ in range(4): yield next(b, "")
    elif job == "researcher":
        for r in rows(("abisee/cnn_dailymail", "3.0.0", "validation"), 0, 1000, check): yield "Source text:\n%s\n\nShort summary of the key facts:\n%s" % (r["article"][:3500], r["highlights"])
    elif job == "hand":
        for cfg in ("func_calling_singleturn", "json_mode_agentic"):
            for r in rows(("NousResearch/hermes-function-calling-v1", cfg, "train"), 0, 700, check): yield talk(r["conversations"])[:4000]


def build(folder, job, check=lambda: None, progress=lambda pct: None):
    if job not in JOBS: raise NoTexts("Unknown job: " + job)
    if job == "general":      # everyday use: short pieces of all the other texts, taken in turns
        texts = []
        for k, j in enumerate(PARTS):
            f = os.path.join(folder, j + ".txt")
            if not os.path.isfile(f): build(folder, j, check, lambda x, k=k: progress((k * 100 + x) // len(PARTS)))
            with open(f, encoding="utf-8") as h: texts.append(h.read(TARGET // len(PARTS)))
        return save(folder, job, "\n\n".join(t[a:a + 4000] for a in range(0, TARGET // len(PARTS), 4000) for t in texts if t[a:a + 4000]))
    out, seen, size = [], set(), 0
    for t in sources(job, check):
        if not t or t in seen: continue
        seen.add(t); out.append(t); size += len(t) + 2; progress(min(99, size * 100 // TARGET))
        if size > TARGET: break
    if size < TARGET // 2: raise NoTexts("Too little example text was found for this job. Please open an issue on GitHub.")
    random.Random(7).shuffle(out); return save(folder, job, "\n\n".join(out))


def save(folder, job, text):
    p = os.path.join(folder, job + ".txt"); os.makedirs(folder, exist_ok=True)
    with open(p + ".new", "w", encoding="utf-8") as f: f.write(text)
    os.replace(p + ".new", p); return p


if __name__ == "__main__":
    import sys
    for j in sys.argv[1:] or JOBS: print(j, build(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "focus"), j))
