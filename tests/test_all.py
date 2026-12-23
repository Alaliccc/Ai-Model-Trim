"""Tests that need no model and no llama.cpp:   python -m unittest discover tests"""
import warnings; warnings.simplefilter("ignore", ResourceWarning)
import http.client, json, os, subprocess, sys, tempfile, threading, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); APP = os.path.join(ROOT, "app"); TMP = tempfile.mkdtemp(prefix="mc-test-")
os.environ["MC_ROOT"] = TMP; os.environ["MC_PORT"] = "8197"; sys.path.insert(0, APP)
import numpy as np, gguf
import focus, ggufinfo as G, proc, questions as Q, server as S, worker as W
E, USED, LAYERS, DIM, FF = 16, 4, 3, 32, 64


def model(path, experts=E, meta=()):
    r = np.random.default_rng(1); w = gguf.GGUFWriter(path, "testmoe"); t = lambda n, *s: w.add_tensor(n, r.standard_normal(s).astype(np.float16))
    w.add_uint32("testmoe.expert_count", experts); w.add_uint32("testmoe.expert_used_count", USED); w.add_array("tokenizer.ggml.tokens", ["a", "b", "c"])
    for k, v in meta: w.add_string(k, v)
    t("token_embd.weight", 100, DIM); t("output.weight", 100, DIM)
    for i in range(LAYERS):
        b = "blk.%d." % i; t(b + "attn_q.weight", DIM, DIM); w.add_tensor(b + "attn_norm.weight", np.ones(DIM, dtype=np.float32)); w.add_tensor(b + "ffn_gate_inp.weight", r.standard_normal((experts, DIM)).astype(np.float32))
        t(b + "ffn_gate_exps.weight", experts, FF, DIM); t(b + "ffn_up_exps.weight", experts, FF, DIM); t(b + "ffn_down_exps.weight", experts, DIM, FF)
    w.write_header_to_file(); w.write_kv_data_to_file(); w.write_tensors_to_file(); w.close(); return path


def jobmap(path, four_dims):
    """A map in which experts 1, 3, 5... of each layer work hardest."""
    w = gguf.GGUFWriter(path, "imatrix")
    for i in range(LAYERS):
        for n, d in (("gate", DIM), ("up", DIM), ("down", FF)):
            a = np.ones((E, d), dtype=np.float32); a[1::2] *= 10 + i; c = np.full((E, 1), 5, dtype=np.float32); f = (lambda x: x.reshape((1, 1) + x.shape)) if four_dims else (lambda x: x)
            w.add_tensor("blk.%d.ffn_%s_exps.weight.in_sum2" % (i, n), f(a)); w.add_tensor("blk.%d.ffn_%s_exps.weight.counts" % (i, n), f(c))
    w.write_header_to_file(); w.write_kv_data_to_file(); w.write_tensors_to_file(); w.close(); return path


class Cutting(unittest.TestCase):
    def run_cut(self, name, four_dims, kill=False):
        d = os.path.join(TMP, name); os.makedirs(d); p = lambda x: os.path.join(d, x); src = model(p("m.gguf")); im = jobmap(p("m.imatrix"), four_dims)
        cfg = p("c.json"); out = p("o.gguf"); json.dump({"src": src, "imatrix": im, "keep": 8, "out": out, "progress": p("prog"), "map": p("map.json"), "out_imatrix": p("o.imatrix"), "job": "brain"}, open(cfg, "w"))
        env = {**os.environ, "MC_SAVE_BYTES": "1"}; run = lambda: subprocess.run([sys.executable, os.path.join(APP, "cut.py"), cfg], env=env, capture_output=True, text=True)
        r = run(); self.assertEqual(r.returncode, 0, r.stderr); return src, out, p
    def check(self, src, out, p):
        a = {t.name: t for t in gguf.GGUFReader(src).tensors}; r = gguf.GGUFReader(out); keep = json.load(open(p("map.json")))["layers"]
        for t in r.tensors:
            o = a[t.name].data
            if "_exps." in t.name or "gate_inp" in t.name: o = o[keep[t.name.split(".")[1]]]
            self.assertTrue(np.array_equal(o, t.data), t.name)
        self.assertEqual(keep["0"], list(range(1, E, 2))); self.assertEqual(r.get_field("testmoe.expert_count").contents(), 8)
        for t in gguf.GGUFReader(p("o.imatrix")).tensors: self.assertEqual(t.data.size, 8 * (1 if "counts" in t.name else FF if "down" in t.name else DIM), t.name)
    def test_old_and_new_map_shapes(self):
        self.check(*self.run_cut("two", False)); self.check(*self.run_cut("four", True))
    def test_carries_on_after_it_was_stopped(self):
        src, out, p = self.run_cut("whole", False); whole = open(out, "rb").read(); info = G.header(out)
        for k in (1, 5, len(info[1]) - 1):      # pretend it was stopped after k parts, in the middle of the next one
            pos = info[2] + info[1][k][3]; open(out + ".part", "wb").write(whole[:pos] + b"half a part"); json.dump({"n": len(info[1]), "keep": 8, "i": k, "pos": pos}, open(p("prog"), "w")); os.remove(out)
            r = subprocess.run([sys.executable, os.path.join(APP, "cut.py"), p("c.json")], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("carrying on", r.stdout); self.assertEqual(open(out, "rb").read(), whole)


class OddModels(unittest.TestCase):
    def test_parts_that_cannot_be_three_bit(self):      # a gpt-oss 20B file: planned 4.7 GB, but 15 experts really took 6.6 GB
        ex, out, at = 24 * 3 * 2880 * 2880 * 32, 201088 * 2880, 24 * 4096 * 2880
        i = dict(path="x", name="x", bytes=13793422816, moe=True, experts=32, used=4, can_cut=True, why_not_cut="", cut_before="", exp_b=ex * 4.25 / 8, exp_e=ex, router=9e6, embed_b=out * 2, embed_e=out, other_b=(at * 2 + out) * 2, other_e=at * 2 + out, out_e=out, fixed=7e6, bits=4.95,
                 cls=[["exp", True, 4.25, ex], ["other", True, 16.0, at], ["other", False, 16.0, at], ["out", True, 16.0, out]])
        self.assertLess(G.plan(i, 6.6)["keep"], 17); p = G.plan(i, 12); self.assertEqual(p["keep"], 32); self.assertGreater(p["quality"], .93)
    def test_experts_stored_with_an_extra_one(self):
        d = os.path.join(TMP, "extra"); os.makedirs(d); f = os.path.join(d, "m.gguf"); w = gguf.GGUFWriter(f, "testmoe"); w.add_uint32("testmoe.expert_count", E); w.add_uint32("testmoe.expert_used_count", USED)
        for n in ("up", "gate", "down"): w.add_tensor("blk.0.ffn_%s_exps.weight" % n, np.zeros((1, E, DIM, DIM), dtype=np.float16))
        w.write_header_to_file(); w.write_kv_data_to_file(); w.write_tensors_to_file(); w.close(); i = G.inspect(f); self.assertEqual((i["moe"], i["experts"]), (True, E))
    def test_only_the_answer_counts(self):
        for t, a in (("x<|end|><|start|>assistant<|channel|>final<|message|>2,6", "2,6"), ("x<|end|><|start|>assistant<|channel|>final 160", "160"), ("<think>x</think>ok", "ok"), ("plain", "plain"), ("x<|channel|>final<|message|>a < b<|end|>", "a < b")): self.assertEqual(W.final(t), a)
    def test_chat_format_is_there(self):
        for f in W.TALK.values(): self.assertTrue(os.path.isfile(f))


class Planning(unittest.TestCase):
    big = dict(path="x", name="x", bytes=int(820e9), moe=True, experts=256, used=8, can_cut=True, why_not_cut="", cut_before="", exp_b=790e9, exp_e=743e9, router=.5e9, embed_b=.8e9, embed_e=.75e9, other_b=26e9, other_e=24.5e9, fixed=.05e9, bits=8.5)
    def test_hits_the_size_and_never_two_bit(self):
        for gb in (60, 100, 150, 200, 300, 500):
            p = G.plan(self.big, gb); self.assertLessEqual(p["bytes"], gb * 1.001e9); self.assertGreater(p["bytes"], gb * .9e9); self.assertNotIn(p["quant"], G.TWO_BIT); self.assertGreaterEqual(p["keep"], 8)
    def test_smaller_is_riskier_and_earlier_cuts_count(self):
        q = [G.plan(self.big, g)["quality"] for g in (60, 100, 150, 200, 300)]; self.assertEqual(q, sorted(q))
        self.assertLess(G.plan({**self.big, "cut_before": "kept 256 of 512 experts per layer"}, 200)["quality"], G.plan(self.big, 200)["quality"])
    def test_impossible_sizes_are_refused(self):
        for i, gb in ((self.big, 5), (self.big, 900), ({**self.big, "moe": False, "can_cut": False, "experts": 0}, 200)):
            with self.assertRaises(G.Bad): G.plan(i, gb)
    def test_reads_a_model_and_refuses_others(self):
        p = model(os.path.join(TMP, "read.gguf")); i = G.inspect(p); self.assertTrue(i["can_cut"]); self.assertEqual((i["experts"], i["used"], i["layers"]), (E, USED, LAYERS))
        open(p, "r+b").truncate(os.path.getsize(p) - 50)
        with self.assertRaises(G.Bad): G.inspect(p)
        bad = os.path.join(TMP, "bad.gguf"); open(bad, "wb").write(b"hello world")
        with self.assertRaises(G.Bad): G.inspect(bad)


class Exam(unittest.TestCase):
    T = {t["id"]: t for t in Q.GENERAL + sum(Q.JOB.values(), [])}
    def g(self, i, text="", calls=(), finish="stop"): return Q.grade(self.T[i], text, list(calls), finish)[0]
    def test_right_answers(self):
        for i, t in (("sum", "**42**"), ("lamps", "Working...\n\n9.60"), ("dash", "2, 6"), ("order", "GJFH"), ("boxes", "No."), ("fruit", "FIG/MANGO"), ("json", '```json\n{"name":"Sam","level":7}\n```'), ("three", "Mars\nVenus\nEarth"), ("french", "Bonjour, mon ami."), ("not-in", "NOT STATED"), ("space", "E:"), ("future", "I can\u2019t know that.")): self.assertEqual(self.g(i, t), "PASS", i)
    def test_wrong_answers(self):
        for i, t in (("sum", "The answer is 41"), ("sum", ""), ("dash", "2,5"), ("json", '{"name":"Sam"}'), ("three", "1. Mars, Venus"), ("short", "hello " * 60), ("fix", "def longest(text) return")): self.assertEqual(self.g(i, t), "FAIL", i)
    def test_tools_stopping_and_loops(self):
        c = lambda n, **a: [{"name": n, "args": a}]
        self.assertEqual(self.g("tool-add", calls=c("add_numbers", a=17, b=25)), "PASS"); self.assertEqual(self.g("tool-add", "I would call add_numbers"), "FAIL"); self.assertEqual(self.g("none", "4", c("run_powershell")), "FAIL")
        self.assertEqual(self.g("sum", "again and again " * 40, finish="length"), "FAIL"); self.assertEqual(self.g("plan-game", "Coder, Eye", finish="length"), "LIMIT")
    def test_guesses_what_a_model_is_for(self):
        p = model(os.path.join(TMP, "Super-Coder-Q8.gguf"), meta=[("tokenizer.chat_template", "{% if tools %}x{% endif %}")]); self.assertEqual([x[0] for x in G.inspect(p)["good"]], ["coder", "hand"])
        self.assertEqual(G.inspect(model(os.path.join(TMP, "Plain-Q8.gguf")))["good"], [])
    def test_every_exam_is_complete(self):
        for j in Q.JOB: ids = [t["id"] for t in Q.exam(j)]; self.assertEqual(len(ids), len(set(ids))); self.assertGreaterEqual(len(ids), 24)


class Buttons(unittest.TestCase):
    def test_pause_resume_stop(self):
        p = os.path.join(TMP, "tick.txt")
        with open(p, "wb") as f:
            c = proc.start([sys.executable, "-u", "-c", "import time\nwhile True: print('x' * 50); time.sleep(.05)"], f)
            try:
                t0 = time.time()
                while os.path.getsize(p) == 0 and time.time() - t0 < 20: time.sleep(.1)
                proc.freeze(c); time.sleep(.5); a = os.path.getsize(p); time.sleep(1); self.assertEqual(os.path.getsize(p), a)
                proc.unfreeze(c); time.sleep(1); self.assertGreater(os.path.getsize(p), a)
            finally: proc.end(c)
            self.assertIsNotNone(c.poll())
    def test_memory_is_readable(self): t, f = proc.ram(); self.assertGreater(t, .5); self.assertLessEqual(f, t)


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls): S.RUN = W.Runner(); S.SC = S.scan.Scan(); cls.s = S.Srv(("127.0.0.1", 8197), S.H); threading.Thread(target=cls.s.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.s.shutdown(); cls.s.server_close()
    def ask(self, m, path, body=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", 8197, timeout=30); c.request(m, path, body, {"Host": h.pop("host", "127.0.0.1:8197"), **{k.replace("_", "-"): v for k, v in h.items()}}); r = c.getresponse(); b = r.read(); c.close(); return r.status, b
    def test_only_its_own_window_may_use_it(self):
        self.assertEqual(self.ask("GET", "/api/state")[0], 200); self.assertEqual(self.ask("GET", "/api/state", host="evil.example")[0], 403); self.assertEqual(self.ask("GET", "/logo.png")[0], 200); self.assertEqual(self.ask("POST", "/api/quit", "{}")[0], 403); self.assertEqual(self.ask("GET", "/../app/server.py")[0], 404)
    def test_settings_and_errors(self):
        ok = dict(X_Compressor="1"); self.assertEqual(self.ask("POST", "/api/settings", json.dumps({"size": 33, "gentle": True}), **ok)[0], 200); s = json.loads(self.ask("GET", "/api/state")[1])["settings"]; self.assertEqual((s["size"], s["gentle"]), (33, True))
        code, b = self.ask("GET", "/api/inspect?path=nothing.gguf"); self.assertEqual(code, 400); self.assertIn("error", json.loads(b))


class Texts(unittest.TestCase):
    def test_own_text_is_used_first(self):
        d = os.path.join(TMP, "focus"); os.makedirs(d); open(os.path.join(d, "coder.txt"), "w").write("a"); self.assertTrue(focus.find(d, "coder").endswith("coder.txt")); self.assertEqual(focus.own_id(d, "coder"), "")
        open(os.path.join(d, "my-coder.txt"), "w").write("mine"); self.assertTrue(focus.find(d, "coder").endswith("my-coder.txt")); self.assertTrue(focus.own_id(d, "coder"))
    def test_builds_every_job_from_the_public_format(self):
        long = "install python and fix the game " * 40; n = [0]
        def fake(src, start, count, check):
            for k in range(count): n[0] += 1; yield {"instruction": "%d %s" % (n[0], long), "output": long, "messages": [{"role": "user", "content": "%d %s" % (n[0], long)}], "question": str(n[0]), "answer": long, "article": "%d %s" % (n[0], long * 3), "highlights": "x", "conversations": [{"from": "human", "value": "%d %s" % (n[0], long)}]}
        real, focus.rows = focus.rows, fake
        try:
            for j in focus.JOBS: self.assertGreater(os.path.getsize(focus.build(os.path.join(TMP, "built"), j)), 300_000)
        finally: focus.rows = real


class Scanning(unittest.TestCase):
    def test_finds_models_and_skips_the_rest(self):
        import scan; r = os.path.join(TMP, "drive"); size, scan.MIN = scan.MIN, 1000
        def put(p, n=2000): p = os.path.join(r, *p.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"x" * n)
        for p in ("a/deep/er/One-Q4.gguf", "b/Two-00001-of-00002.gguf", "b/Two-00002-of-00002.gguf", "Windows/No.gguf", "$Recycle.Bin/No.gguf", "work/No.gguf", "b/mmproj-F16.gguf", "c/model.safetensors", "games/windows/Yes.gguf"): put(p)
        put("a/tiny.gguf", 10); saved = []
        try:
            s = scan.Scan([{"path": os.path.join(r, "gone.gguf"), "name": "gone", "bytes": 1, "folder": r}, {"path": os.path.join(TMP, "elsewhere.gguf"), "name": "elsewhere", "bytes": 1, "folder": TMP}], saved.append, [os.path.join(r, "work")])
            self.assertTrue(s.start([r]))
            while s.running: time.sleep(.02)
            time.sleep(.1); m = {x["name"]: x["bytes"] for x in s.found.values()}; self.assertEqual(m, {"One-Q4": 2000, "Two": 4000, "Yes": 2000, "elsewhere": 1}); self.assertEqual(s.info["other"], 1); self.assertEqual(len(saved[-1]), 4)
        finally: scan.MIN = size
    def test_drives_are_listed(self):
        import scan; d = scan.drives(); self.assertTrue(d); self.assertTrue(all(os.path.isdir(x["path"]) for x in d))

if __name__ == "__main__": unittest.main()
