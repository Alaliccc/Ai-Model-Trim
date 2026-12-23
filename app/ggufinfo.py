"""Reads only the header of a GGUF model file (fast, even for 800 GB files) and works out what a chosen size means."""
import glob, math, os, re, struct
from gguf.constants import GGML_QUANT_SIZES, GGMLQuantizationType as QT

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
# every tensor that has one row per expert
EXP = re.compile(r"^blk\.(\d+)\.(ffn_(gate|up|down|gate_up)_exps|ffn_gate_inp|exp_probs_b|ffn_post_exp_norm)\.")
BIG = re.compile(r"^blk\.\d+\.ffn_(gate|up|down|gate_up)_exps\.weight$")
TWO_BIT = {"Q2_K", "IQ2_XXS", "IQ2_XS", "IQ2_S", "IQ1_S", "IQ1_M", "TQ1_0", "TQ2_0"}


class Bad(Exception):
    """A problem that is explained to the user in plain words."""


def _s(f):
    n = struct.unpack("<Q", f.read(8))[0]
    if n > 50_000_000: raise Bad("This file is damaged or not finished downloading.")
    return f.read(n)


def header(path):
    """-> (kv, tensors[name, ne, type, offset, nbytes], data_start, expected file size)"""
    with open(path, "rb", buffering=1 << 20) as f:
        if f.read(4) != b"GGUF": raise Bad("This is not a GGUF model file.")
        ver, nt, nk = struct.unpack("<IQQ", f.read(20))
        if ver not in (2, 3) or nt > 5_000_000 or nk > 100_000: raise Bad("This GGUF file can't be read.")
        kv = {}
        for _ in range(nk):
            k = _s(f).decode("utf-8", "replace"); t = struct.unpack("<I", f.read(4))[0]
            if t == 8: kv[k] = _s(f).decode("utf-8", "replace")
            elif t == 9:
                et, n = struct.unpack("<IQ", f.read(12))
                if et == 8 and n <= 64 and k.startswith("general."): kv[k] = [_s(f).decode("utf-8", "replace") for _ in range(n)]
                elif et == 8:
                    for _ in range(n): f.seek(struct.unpack("<Q", f.read(8))[0], 1)
                elif n <= 4096: kv[k] = list(struct.unpack("<%d%s" % (n, FMT[et]), f.read(n * SIZES[et])))
                else: f.seek(n * SIZES[et], 1)
            else: kv[k] = struct.unpack("<" + FMT[t], f.read(SIZES[t]))[0]
        ts = []
        for _ in range(nt):
            name = _s(f).decode("utf-8", "replace"); nd = struct.unpack("<I", f.read(4))[0]
            ne = struct.unpack("<%dQ" % nd, f.read(8 * nd)); ty, off = struct.unpack("<IQ", f.read(12))
            try: q = QT(ty); bs, by = GGML_QUANT_SIZES[q]
            except (ValueError, KeyError): raise Bad("This model uses a storage type (%d) this app doesn't know yet." % ty)
            while len(ne) > 1 and ne[-1] == 1: ne = ne[:-1]      # some tools store (width, height, experts, 1)
            n = 1
            for d in ne: n *= d
            ts.append((name, ne, q.name, off, n // bs * by))
        al = kv.get("general.alignment", 32); start = (f.tell() + al - 1) // al * al
        end = start + max([(o + b) for _, _, _, o, b in ts] or [0])
        return kv, ts, start, end


def shards(path):
    m = re.match(r"(.*)-(\d{5})-of-(\d{5})\.gguf$", path, re.I)
    if not m: return [path]
    want = [f"{m.group(1)}-{i:05d}-of-{m.group(3)}.gguf" for i in range(1, int(m.group(3)) + 1)]
    miss = [p for p in want if not os.path.isfile(p)]
    if miss: raise Bad("Some parts of this model are missing, for example " + os.path.basename(miss[0]) + ".")
    return want


def nice_name(path, kv):
    n = os.path.basename(path)[:-5]
    n = re.sub(r"-\d{5}-of-\d{5}$", "", n)
    return n


def good_for(path, kv, arch):
    """What the model's name and labels say it was made for. Nothing found = a model for everyday use. -> [[job, why]], best first"""
    tags = kv.get("general.tags") or []; name = " ".join([os.path.basename(path), str(kv.get("general.name", "")), str(kv.get("general.basename", ""))] + [str(x) for x in tags]).lower(); out = []
    if re.search(r"cod(e|er|ing)\b|coder|codestral|devstral|starcoder|swe\b", name): out.append(["coder", "its name says it was made for code"])
    if re.search(r"brain|think|reason|\bmath|\bqwq|-r1\b|planner", name): out.append(["brain", "its name says it was made for thinking"])
    if re.search(r"research|\brag\b|summar", name): out.append(["researcher", "its name says it was made for reading"])
    if "tools" in kv.get("tokenizer.chat_template", ""): out.append(["hand", "its chat format can use tools"])
    return out


def inspect(path):
    if not os.path.isfile(path): raise Bad("I can't find that file any more.")
    if not path.lower().endswith(".gguf"): raise Bad("Pick a .gguf file. Other model types must be converted to GGUF first.")
    parts = shards(path); kv = None; ts = []
    for p in parts:
        k, t, _, end = header(p)
        if os.path.getsize(p) < end: raise Bad(os.path.basename(p) + " is not complete. The download may have stopped early.")
        kv = kv or k; ts += t
    arch = kv.get("general.architecture", "?")
    if arch == "imatrix" or kv.get("general.type") == "imatrix": raise Bad("This is a job map, not a model.")
    if kv.get("general.type") == "mmproj" or arch == "clip": raise Bad("This is only the picture part of a model. Pick the main model file.")
    n_exp = kv.get(arch + ".expert_count", 0); n_used = kv.get(arch + ".expert_used_count", 0)
    if isinstance(n_exp, list): n_exp = max(n_exp)
    if isinstance(n_used, list): n_used = max(n_used)
    tot = sum(t[4] for t in ts); why = ""
    exp_b = exp_e = router = embed_b = embed_e = other_b = other_e = fixed = out_e = 0; layers = set(); cls = {}
    def kind(k, ne, b, e): x = cls.setdefault((k, ne[0] % 256 != 0, round(b * 8 / e, 2)), [0]); x[0] += e
    for name, ne, ty, off, b in ts:
        e = 1
        for d in ne: e *= d
        if BIG.match(name) and n_exp and ne[-1] == n_exp:
            exp_b += b; exp_e += e; kind("exp", ne, b, e); layers.add(int(name.split(".")[1]))
        elif EXP.match(name): router += b
        elif name in ("token_embd.weight", "per_layer_token_embd.weight"): embed_b += b; embed_e += e
        elif name.endswith("attn_qkv.weight") and b * 8 / e <= 8.6: fixed += b      # the job map can't measure these, so they stay as they are
        elif len(ne) >= 2 and name.endswith("weight") and "_norm.weight" not in name:
            other_b += b; other_e += e; kind("out" if name == "output.weight" else "other", ne, b, e)
            if name == "output.weight": out_e = e
        else: fixed += b
        if n_exp > 1 and not why:
            if EXP.match(name) and ne[-1] != n_exp: why = "its experts are stored in a way this app doesn't know"
            elif not EXP.match(name) and "exp" in name and "shexp" not in name and ne[-1] == n_exp: why = "it has extra expert parts this app doesn't know"
    moe = n_exp > 1 and exp_b > 0
    if moe and kv.get(arch + ".expert_group_count", 1) > 1: why = "its experts work in fixed groups"
    return {"path": path, "name": nice_name(path, kv), "title": kv.get("general.name", ""), "arch": arch, "parts": len(parts), "bytes": sum(os.path.getsize(p) for p in parts),
            "tensor_bytes": tot, "moe": moe, "experts": n_exp if moe else 0, "used": n_used if moe else 0, "layers": len(layers),
            "can_cut": moe and not why, "why_not_cut": why if moe else "", "cut_before": kv.get("general.job_cut", ""),
            "exp_b": exp_b, "exp_e": exp_e, "router": router, "embed_b": embed_b, "embed_e": embed_e, "other_b": other_b, "other_e": other_e, "out_e": out_e, "fixed": fixed, "cls": [[*k, v[0]] for k, v in cls.items()], "blocks": kv.get(arch + ".block_count", 0),
            "bits": round((exp_b + other_b) * 8 / max(1, exp_e + other_e), 2), "mtime": int(os.path.getmtime(path)),
            "good": good_for(path, kv, arch), "template": kv.get("tokenizer.chat_template", "")[:200000]}


# name, average bits per weight, how much quality that detail keeps (rough, from tests on two large expert models)
QUANTS = [("IQ3_XXS", 3.08, .93), ("Q3_K_M", 3.95, .955), ("IQ4_XS", 4.3, .97), ("Q4_K_M", 4.9, .98), ("Q5_K_M", 5.75, .99), ("Q6_K", 6.6, .995), ("Q8_0", 8.5, .999)]
# How much quality is left when only a part of the experts stays. Measured: a 64-expert model with 48 kept had 16 of 27 answers right, uncut 25 of 27.
# Models with 256 experts lose less, because more experts can do the same work (two of them with half kept: about 5 of 7 and 3 of 4 right).
KEEP64 = [(0, .05), (.25, .15), (.5, .35), (.75, .68), (.875, .87), (1, 1)]
KEEP256 = [(0, .05), (.17, .2), (.25, .4), (.35, .58), (.5, .77), (.625, .87), (.75, .93), (1, 1)]


def _line(t, r):
    for (a, x), (b, y) in zip(t, t[1:]):
        if r <= b: return x + (y - x) * (r - a) / (b - a)
    return 1.0


def _keepq(r, n):
    w = min(1, max(0, math.log2(max(n, 1)) - 6) / 2); return _line(KEEP64, r) * (1 - w) + _line(KEEP256, r) * w



# The strongest details work in groups of 256 numbers. Parts whose width doesn't fit get the nearest simpler type, which is bigger (llama-quantize decides this)
ODD = {"IQ3_XXS": 4.5, "Q3_K_M": 4.5, "IQ4_XS": 4.5, "Q4_K_M": 5.5, "Q5_K_M": 6.0, "Q6_K": 8.5, "Q8_0": 8.5}


def _bits(kind, odd, src, q, bpw):
    """Bits per number a part gets. A part that would not get smaller stays as it is."""
    if kind == "out": b = 8.5 if odd else max(bpw, 5.5 if q == "IQ3_XXS" else 6.56)      # llama-quantize keeps the output part finer
    else: b = ODD[q] if odd else bpw
    return min(b, src)


def _keeps(b, src):
    """How much quality b bits per number keep."""
    if b >= src - .01: return 1.0
    p = [(x[1], x[2]) for x in QUANTS]
    for (a, x), (c, y) in zip(p, p[1:]):
        if b <= c: return x + (y - x) * max(0, b - a) / (c - a)
    return p[-1][1]


def memory(ram, vram):
    """GB a model can use: some memory stays free for the system."""
    return max(2.0, ram - min(14, max(3, ram * .22)) + max(0, vram - 2))


def seconds(act, core, out, vram, size):
    """Rough time per word piece. Fitted to one PC (Ryzen 9950X3D, RTX 5080, 64 GB DDR5, NVMe): a 63 GB model 16 pieces/s, a 154 GB model 1.3 pieces/s."""
    if size < vram - 2: return (act + core) / 400
    onc = min(1, max(0, vram - 3) / max(core, .01)); miss = out ** 3       # the common parts sit on the card, experts in RAM or on the SSD
    return core * onc / 400 + core * (1 - onc) / 43 + act * (1 - miss) / 43 + act * miss / 3.5


def plan(i, gb, mode="auto", ram_gb=64, vram_gb=16):
    """Which experts/detail reach this size. mode: auto | detail (4-bit or better, fewer experts)"""
    want = gb * 1e9; old = re.search(r"kept \d+ of (\d+)", i["cut_before"]); first = max(i["experts"], int(old.group(1))) if old else i["experts"] or 1     # experts before any earlier cut
    if want >= i["bytes"] * .97: raise Bad("This model is only %s GB already. Pick a smaller size." % ("%.1f" if i["bytes"] < 2e10 else "%.0f") % (i["bytes"] / 1e9))
    n = i["experts"] or 1; lo = max(i["used"], 1); best = None
    emb = min(i["embed_b"], i["embed_e"] * 8.5 / 8)
    opts = [(q, b, s) for q, b, s in QUANTS if b < i["bits"] - .25 and (mode != "detail" or b > 4.1)] + [("KEEP", i["bits"], 1.0)]
    for q, bpw, s in opts:
        k = q == "KEEP"
        if q == "Q3_K_M" and not i["moe"]: bpw = 3.7      # measured on a 9B model
        base = i["fixed"] + (i["embed_b"] if k else emb) + (i["other_b"] if k else i["other_e"] * bpw / 8 + i.get("out_e", 0) * max(0, (5.5 if q == "IQ3_XXS" else 6.56) - bpw) / 8)      # llama-quantize keeps the output part finer
        exp = i["exp_e"] * bpw / 8
        if i.get("cls") and not k and any(c[1] for c in i["cls"]):      # this model has parts that don't fit the strongest details
            got = [(c[0], c[3], _bits(*c[:3], q, bpw), c[2]) for c in i["cls"]]; size = lambda *ks: sum(e * b / 8 for x, e, b, _ in got if x in ks)
            exp = size("exp"); base = i["fixed"] + emb + size("other", "out"); s = sum(e * _keeps(b, z) for _, e, b, z in got) / max(1, sum(e for _, e, _, _ in got))
        per = ((i["exp_b"] if k else exp) + i["router"]) / n
        if i["can_cut"]:
            c = min(n, int((want - base) / per)) if want > base else 0
            if c < lo: continue
        else:
            c = n
            if base + per * n > want * 1.02: continue
        r = c / n; qual = s * (_keepq(c / first, first) if i["moe"] else 1) * (.96 if not k and i["bits"] < 5 else 1)
        if best is None or qual > best["quality"] + 1e-6:
            core = base - (emb if not k else i["embed_b"]) if i["moe"] else base + per
            best = {"quant": q, "keep": c, "ratio": r, "bytes": int(base + per * c), "quality": qual, "active": per * i["used"] if i["moe"] else 0, "core": core}
    if not best:
        if i["can_cut"]: raise Bad("%g GB is too small for this model, even with the fewest experts. Pick a bigger size." % gb)
        if mode == "detail": raise Bad("%g GB is too small with \"Keep more detail\" on. Turn it off, or pick a bigger size." % gb)
        raise Bad("%g GB is too small. The smallest this app makes is 3 bit, and this model can't be cut because %s. Pick a bigger size." % (gb, i["why_not_cut"] or "it has no experts"))
    q = best["quality"]
    best["risk"] = "low" if q >= .93 else "medium" if q >= .8 else "high" if q >= .6 else "very high"
    mem = memory(ram_gb, vram_gb); size = best["bytes"] / 1e9
    out = max(0.0, 1 - mem / size); sec = seconds(best["active"] / 1e9, best["core"] / 1e9, out, vram_gb, size)
    best["speed"] = round(min(150, 1 / max(sec, .002)), 1); best["fits"] = out <= 0; best["mem"] = round(mem)
    best["cut"] = best["keep"] < n; best["squeeze"] = best["quant"] != "KEEP"
    best["tmp"] = int(i["bytes"] * .02 + i["fixed"] + i["embed_b"] + i["other_b"] + (i["exp_b"] + i["router"]) * best["ratio"]) if best["cut"] and best["squeeze"] else 0
    return best


def nearest(i, gb, mode="auto"):
    """The possible size closest to a size that can't be made, or 0."""
    top = i["bytes"] / 1e9 * .96; best = 0
    for k in range(161):
        g = top * (.01 ** (1 - k / 160)); g = round(g, 2) if g < 20 else round(g, 1)
        try: plan(i, g, mode)
        except Bad: continue
        if not best or abs(g - gb) < abs(best - gb): best = g
    return best


def suggest(i, usual=0):
    """A few sensible sizes for this model, always with the user's usual size when it fits."""
    g = i["bytes"] / 1e9; s = [x for x in (4, 8, 12, 16, 24, 32, 48, 60, 100, 150, 200, 300, 450) if g * .07 <= x < g * .95][-5:]
    if len(s) < 3: s = sorted(set(s) | {max(1, round(g * f)) for f in (.8, .65, .5)})
    if usual and g * .03 <= usual < g * .95 and usual not in s: s = sorted(s[:-1] + [usual]) if len(s) >= 5 else sorted(s + [usual])
    return [x for x in s if x < g * .97]


def limits(i, sizes, usual):
    """-> (smallest possible size, the size to start with). Starts with the smallest size, from the usual one up, that should still answer well."""
    top = i["bytes"] / 1e9 * .96; low = None
    def quality(g):
        try: return plan(i, g)["quality"]
        except Bad: return 0
    for k in range(80):
        g = top * (.01 ** (1 - k / 79))
        if quality(g): low = g; break
    if low is None: return round(top, 1), round(top, 1)
    low = round(low + .06, 1) if low < 20 else int(low) + 1
    if usual > top * .8:      # it already fits: start with a size that is really smaller and should still answer well
        fine = [g for g in sorted(sizes) if g >= low and quality(g) >= .92]
        return low, fine[0] if fine else max([g for g in sizes if g >= low], default=round(top * .85, 1))
    ok = [g for g in sorted(set(sizes) | {usual}) if max(low, min(usual, top)) <= g <= top]
    return low, next((g for g in ok if quality(g) >= .8), ok[-1] if ok else round(top, 1))


def steps(i):
    """A model without experts to cut can only have a few sizes, one for each detail level. -> [[GB, quality]], smallest first"""
    out = []; g = i["bytes"] / 1e9; w = g * .969
    while w > g * .05:
        try: p = plan(i, w)
        except Bad: break
        if p["quant"] != "KEEP": x = math.ceil(p["bytes"] / 1e8) / 10 if p["bytes"] > 1e9 else round(p["bytes"] / 1e9 + .005, 2); out.append([x, p["quality"]])
        w = p["bytes"] / 1e9 / 1.021
    return [x for n, x in enumerate(out[::-1]) if x[0] < g * .97 and x[0] not in [y[0] for y in out[::-1][:n]]]
