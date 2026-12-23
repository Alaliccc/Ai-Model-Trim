"""Keeps only the experts one job uses. Can be stopped at any time and carries on where it was.
usage: cut.py CONFIG.json   {src, imatrix, keep, out, progress, map, out_imatrix}
The original model is only read. Kept experts are copied byte for byte."""
import json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gguf
from ggufinfo import EXP, shards

C = json.load(open(sys.argv[1], encoding="utf-8"))
SAVE = int(os.environ.get("MC_SAVE_BYTES", 2 << 30))        # how often the progress is saved
part = C["out"] + ".part"; prog = C["progress"]


def write_json(p, v):
    with open(p + ".new", "w", encoding="utf-8") as f: json.dump(v, f); f.flush(); os.fsync(f.fileno())
    os.replace(p + ".new", p)


readers = [gguf.GGUFReader(p) for p in shards(C["src"])]
meta = readers[0]; arch = meta.get_field("general.architecture").contents()
n_exp = int(np.max(meta.get_field(arch + ".expert_count").contents())); keep_n = int(C["keep"])
tensors = [t for r in readers for t in r.tensors]
layers = sorted({int(EXP.match(t.name).group(1)) for t in tensors if EXP.match(t.name)})
ir = gguf.GGUFReader(C["imatrix"]); it = {t.name: t for t in ir.tensors}
keep, scores = {}, {}
for L in layers:
    for b in ("ffn_down_exps", "ffn_up_exps", "ffn_gate_up_exps", "ffn_gate_exps"):
        t = it.get(f"blk.{L}.{b}.weight.in_sum2")
        if t is not None:
            scores[L] = np.nan_to_num(np.asarray(t.data, dtype=np.float64).reshape(n_exp, -1).sum(axis=1)); break
    else: sys.exit(f"the job map has nothing about layer {L}")
    keep[L] = np.sort(np.argsort(-scores[L], kind="stable")[:keep_n])
used = [float(scores[L][keep[L]].sum() / max(scores[L].sum(), 1e-30)) for L in layers]
write_json(C["map"], {"experts": n_exp, "kept": keep_n, "used_by_job": round(float(np.mean(used)) * 100, 1), "lowest_layer": round(min(used) * 100, 1),
                      "layers": {str(L): keep[L].tolist() for L in layers}})
print(f"keeping {keep_n} of {n_exp} experts in {len(layers)} layers; they do {np.mean(used)*100:.1f}% of this job's work", flush=True)


def rows(t):
    """The part with one row per expert. Some tools store an extra 1 in front."""
    a = t.data
    while a.ndim > 1 and a.shape[0] == 1 and n_exp > 1: a = a[0]
    return a


def shape(t):
    if not EXP.match(t.name): return t.data.shape, t.data.nbytes
    if rows(t).shape[0] != n_exp: sys.exit(f"unexpected shape for {t.name}: {t.data.shape}")
    s = (keep_n,) + tuple(rows(t).shape[1:]); return s, t.data.nbytes // n_exp * keep_n


state = json.load(open(prog)) if os.path.exists(prog) and os.path.exists(part) else None
if state and (state.get("n") != len(tensors) or state.get("keep") != keep_n or os.path.getsize(part) < state["pos"]): state = None
al = 32
if meta.get_field("general.alignment"): al = int(meta.get_field("general.alignment").contents())
if not state:
    w = gguf.GGUFWriter(part, arch=arch)
    for f in meta.fields.values():
        if f.name == "general.architecture" or f.name.startswith(("GGUF.", "split.")) or f.name in ("general.job_cut", "general.compressed_with"): continue
        vt = f.types[0]; st = f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None; v = f.contents()
        if f.name == arch + ".expert_count": v = [keep_n if x == n_exp else x for x in v] if isinstance(v, list) else keep_n
        w.add_key_value(f.name, v, vt, sub_type=st)
    w.add_key_value("general.compressed_with", C.get("mark", "AI Model Trim by Alaric"), gguf.GGUFValueType.STRING)
    w.add_key_value("general.job_cut", f"kept {keep_n} of {n_exp} experts per layer ({C.get('job','')})", gguf.GGUFValueType.STRING)
    w.data_alignment = al
    for t in tensors:
        s, b = shape(t); w.add_tensor_info(t.name, s, t.data.dtype, b, t.tensor_type)
    w.write_header_to_file(); w.write_kv_data_to_file(); w.write_ti_data_to_file()
    fo = w.fout[0]; pos = fo.tell(); fo.write(b"\0" * (-pos % al)); fo.flush(); os.fsync(fo.fileno()); pos = fo.tell(); w.close()
    state = {"n": len(tensors), "keep": keep_n, "i": 0, "pos": pos}; write_json(prog, state)
else: print(f"carrying on from piece {state['i']} of {state['n']}", flush=True)

total = sum((shape(t)[1] + al - 1) // al * al for t in tensors); left0 = state["pos"]
with open(part, "r+b", buffering=0) as fo:
    fo.truncate(state["pos"]); fo.seek(state["pos"]); since = 0; done = sum((shape(t)[1] + al - 1) // al * al for t in tensors[:state["i"]]); shown = -1

    def put(a):
        global since, done, shown
        m = memoryview(np.ascontiguousarray(a)).cast("B")
        for o in range(0, len(m), 1 << 26):
            c = m[o:o + (1 << 26)]; k = 0
            while k < len(c): k += fo.write(c[k:])
            since += len(c); done += len(c)
            p = done * 1000 // max(1, total)
            if p != shown: shown = p; print(f"progress {p/10:.1f}%", flush=True)

    for i in range(state["i"], len(tensors)):
        t = tensors[i]; m = EXP.match(t.name)
        if not m: put(t.data)
        else:
            ids = keep[int(m.group(1))].tolist(); a = b = ids[0]      # neighbours are copied together
            for x in ids[1:] + [-1]:
                if x != b + 1: put(rows(t)[a:b + 1]); a = x
                b = x
        pad = -shape(t)[1] % al
        if pad: fo.write(b"\0" * pad); done += pad
        if since > SAVE or i == len(tensors) - 1:
            os.fsync(fo.fileno()); since = 0; write_json(prog, {"n": len(tensors), "keep": keep_n, "i": i + 1, "pos": fo.tell()})

if C.get("out_imatrix"):      # the job map is cut the same way, so the compress step matches the cut model
    IM = re.compile(r"^blk\.(\d+)\.ffn_(gate|up|down|gate_up)_exps\.weight\.(in_sum2|in_sum|counts)$"); tmp = C["out_imatrix"] + ".part"
    iw = gguf.GGUFWriter(tmp, arch="imatrix")
    for f in ir.fields.values():
        if f.name == "general.architecture" or f.name.startswith("GGUF."): continue
        vt = f.types[0]; st = f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None; iw.add_key_value(f.name, f.contents(), vt, sub_type=st)

    def ip(t):
        m = IM.match(t.name); d = np.asarray(t.data)
        if not m or int(m.group(1)) not in keep: return d
        if d.size % n_exp: sys.exit(f"the job map has an unexpected shape: {t.name} {d.shape}")
        lead = d.shape[:-2] if d.ndim > 2 else ()          # newer tools store (1, 1, experts, width), older ones (experts, width)
        return np.ascontiguousarray(d.reshape(n_exp, -1)[keep[int(m.group(1))]]).reshape(lead + (keep_n, d.size // n_exp))
    for t in ir.tensors: d = ip(t); iw.add_tensor_info(t.name, d.shape, d.dtype, d.nbytes, t.tensor_type)
    iw.write_header_to_file(); iw.write_kv_data_to_file(); iw.write_ti_data_to_file()
    for t in ir.tensors: iw.write_tensor_data(ip(t))
    iw.close(); os.replace(tmp, C["out_imatrix"])
os.replace(part, C["out"]); os.remove(prog)
print("done", os.path.getsize(C["out"]), flush=True)
