"""Makes the ready-to-use Windows ZIP: the app, its own Python and the compression tools. For developers, on Linux.
Needs: python3 with pip, zip tools of Python, and mingw-w64 (x86_64-w64-mingw32-gcc).   python release/build_windows.py [--cpu]"""
import hashlib, os, re, shutil, subprocess, sys, tarfile, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.dont_write_bytecode = True
import install as I
VERSION = "0.1.0"; NAME = "AI Model Trim"; CPU = "--cpu" in sys.argv
PY = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261020/", "cpython-3.12.15+20261020-x86_64-pc-windows-msvc-install_only.tar.gz", "5e7d27ae6181fcf1f992c5a221b8fa7a320e7fd576c476434886292ccf2e20fb")
WHEELS = ["numpy==1.26.4", "gguf==0.19.0", "tqdm==4.67.1", "PyYAML==6.0.2"]
KEEP_EXE = {"llama-imatrix.exe", "llama-quantize.exe", "llama-server.exe"}
DROP_DLL = re.compile(r"^(llama-(cli|bench|perplexity|completion|batched-bench|fit-params)-impl|ggml-rpc)\.dll$")
DL = os.path.join(ROOT, "build", "download"); OUT = os.path.join(ROOT, "build", NAME); os.makedirs(DL, exist_ok=True)


def main():
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
    shutil.copytree(os.path.join(ROOT, "app"), os.path.join(OUT, "app"), ignore=shutil.ignore_patterns("__pycache__"))
    # Python
    p = os.path.join(DL, PY[1])
    if not os.path.isfile(p): urllib.request.urlretrieve(PY[0] + PY[1].replace("+", "%2B"), p)
    with open(p, "rb") as f: sha = hashlib.sha256(f.read()).hexdigest()
    if sha != PY[2]: sys.exit("The Python download is not the expected file: " + sha)
    to = os.path.join(OUT, "python"); skip = re.compile(r"^(Lib/(test|idlelib|tkinter|turtledemo|ensurepip|lib2to3|site-packages|venv)/|include/|libs/|Scripts/|tcl/|DLLs/(_tkinter|tcl|tk|_test|_ctypes_test))|__pycache__|\.pdb$", re.I)
    with tarfile.open(p) as t:
        for m in t.getmembers():
            n = m.name.split("/", 1)[1] if "/" in m.name else ""
            if not m.isfile() or not n or skip.search(n): continue
            o = os.path.join(to, *n.split("/")); os.makedirs(os.path.dirname(o), exist_ok=True)
            with t.extractfile(m) as a, open(o, "wb") as b: shutil.copyfileobj(a, b)
    with open(os.path.join(to, "python312._pth"), "w", newline="\r\n") as f: f.write("Lib\nDLLs\nLib\\site-packages\n")      # only this folder's Python is used, never another one
    site = os.path.join(to, "Lib", "site-packages")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", "--no-compile", "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12", "--target", site] + WHEELS, check=True)
    shutil.rmtree(os.path.join(site, "bin"), ignore_errors=True); shutil.rmtree(os.path.join(site, "Scripts"), ignore_errors=True)
    for d, ds, _ in os.walk(site):
        for x in [x for x in ds if x == "tests" and "numpy" in d]: shutil.rmtree(os.path.join(d, x)); ds.remove(x)
    # tools
    kind = "win-cpu" if CPU else "win-cuda-13"; eng = os.path.join(OUT, "engine"); os.makedirs(eng)
    for f in I.FILES[kind]: I.unpack(I.fetch(*f, DL), eng)
    for f in os.listdir(eng):
        if f.endswith(".exe") and f not in KEEP_EXE or DROP_DLL.match(f): os.remove(os.path.join(eng, f))
    with open(os.path.join(eng, "installed.txt"), "w") as f: f.write(I.TAG + " " + kind + "\n")
    # the gold icon
    o = os.path.join(ROOT, "build", "launcher.o"); x = "x86_64-w64-mingw32-"
    subprocess.run([x + "windres", "--codepage=65001", "launcher.rc", o], cwd=HERE, check=True)
    subprocess.run([x + "gcc", "-O2", "-Wall", "-municode", "-mwindows", "-static", "-s", "launcher.c", o, "-o", os.path.join(OUT, NAME + ".exe")], cwd=HERE, check=True)
    # papers
    lic = os.path.join(OUT, "licenses"); os.makedirs(lic)
    for f in ("LICENSE", "FOR-COMPANIES.md", "NOTICE", "THIRD_PARTY.md"): shutil.copyfile(os.path.join(ROOT, f), os.path.join(lic, re.sub(r"\.md$", "", f) + ".txt"))
    shutil.copyfile(os.path.join(to, "LICENSE.txt"), os.path.join(lic, "Python.txt")); shutil.copyfile(os.path.join(eng, "LICENSE-LLVM-OpenMP"), os.path.join(lic, "LLVM-OpenMP.txt"))
    for w in sorted(os.listdir(site)):
        if w.endswith(".dist-info"):
            for d, _, fs in os.walk(os.path.join(site, w)):
                for n in fs:
                    if n.upper().startswith(("LICEN", "COPYING")): shutil.copyfile(os.path.join(d, n), os.path.join(lic, w.split("-")[0] + ".txt"))
    for f in os.listdir(os.path.join(HERE, "licenses")): shutil.copyfile(os.path.join(HERE, "licenses", f), os.path.join(lic, f))
    shutil.copyfile(os.path.join(HERE, "README.txt"), os.path.join(OUT, "README.txt"))
    for d, _, fs in os.walk(OUT):      # Notepad likes Windows line ends
        for f in fs:
            if d in (OUT, lic) and f.endswith(".txt"):
                q = os.path.join(d, f); s = open(q, encoding="utf-8").read(); open(q, "w", encoding="utf-8", newline="\r\n").write(s)
    z = os.path.join(ROOT, "build", "AI-Model-Trim-%s-Windows%s.zip" % (VERSION, "-CPU" if CPU else ""))
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
        for d, _, fs in os.walk(OUT):
            for n in sorted(fs): q = os.path.join(d, n); f.write(q, os.path.join(NAME, os.path.relpath(q, OUT)))
    h = hashlib.sha256()
    with open(z, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""): h.update(c)
    with open(z + ".sha256.txt", "w") as f: f.write("%s  %s\n" % (h.hexdigest(), os.path.basename(z)))
    print(z, "%.0f MB" % (os.path.getsize(z) / 1e6), h.hexdigest())


if __name__ == "__main__": main()
