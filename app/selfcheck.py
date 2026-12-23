"""First start only: does everything this app needs work on this computer? Writes data\\selfcheck.txt."""
import os, sys, tempfile, time, traceback
APP = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, APP)
import subprocess
OUT = os.path.join(os.environ.get("MC_ROOT") or os.path.dirname(APP), "data", "selfcheck.txt"); os.makedirs(os.path.dirname(OUT), exist_ok=True)
STAMP = "OK 1"
if __name__ == "__main__":
    if os.path.exists(OUT) and open(OUT, encoding="utf-8").read().startswith(STAMP): sys.exit(0)
    print("First start: checking that everything works on this computer...\n"); log = []; bad = []

    def step(name, f):
        try: r = f(); log.append("ok    %s  %s" % (name, r or "")); print("  OK   ", name, r or "")
        except Exception as e: bad.append(name); log.append("ERROR %s\n%s" % (name, traceback.format_exc())); print("  ERROR", name, "-", e)

    def lib():
        import numpy, gguf, focus, ggufinfo, questions, server; return "numpy " + numpy.__version__
    def mem():
        import proc; t, f = proc.ram(); assert t > 1; g = proc.gpu(); return "%.0f GB RAM (%.0f free), %.0f GB graphics memory" % (t, f, g[0])
    def buttons():
        import proc; p = os.path.join(tempfile.gettempdir(), "mc-check.txt"); size = lambda: os.path.getsize(p)
        with open(p, "wb") as f:
            c = proc.start([sys.executable, "-u", "-c", "import time\nwhile True: print('x' * 50); time.sleep(.05)"], f)
            try:
                time.sleep(2); a = size(); assert a > 0, "the helper did not start"
                proc.freeze(c); time.sleep(.5); a = size(); time.sleep(1.5); assert size() == a, "Pause did not freeze the helper"
                proc.unfreeze(c); time.sleep(1.5); assert size() > a, "Resume did not wake the helper"
            finally: proc.end(c)
            assert c.poll() is not None, "Stop did not end the helper"
        os.remove(p); return "work"
    def tools():
        import proc, worker as W; n = []
        for x in ("llama-imatrix", "llama-quantize", "llama-server"):
            r = subprocess.run([os.path.join(W.ENGINE, x + W.EXE), "--help"], capture_output=True, stdin=subprocess.DEVNULL, timeout=90, cwd=W.ENGINE, creationflags=0x08000000 if proc.WIN else 0)
            assert len(r.stdout + r.stderr) > 300, x + " did not start (code %s)" % r.returncode; n.append(x)
        return "start"
    step("Python parts", lib); step("Memory and graphics card", mem); step("Pause, Resume and Stop", buttons); step("Compression tools", tools)
    open(OUT, "w", encoding="utf-8").write(("PROBLEM: " + ", ".join(bad) if bad else STAMP) + "\n" + time.ctime() + "\n" + "\n".join(log) + "\n")
    print("\n" + ("Something is not right. Please open an issue on GitHub and attach data/selfcheck.txt." if bad else "Everything works. Opening the app.")); time.sleep(1); sys.exit(1 if bad else 0)
