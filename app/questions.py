"""The exam. Every answer is checked by rules, not by opinion. 17 general questions + the questions of the chosen job."""
import ast, json, re

def T(name, desc, **props):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {"type": "object", "properties": {k: {"type": v} for k, v in props.items()}, "required": list(props)}}}
TOOLS = [T("run_powershell", "Run a PowerShell command on the PC and return its output.", command="string"),
         T("take_screenshot", "Take a screenshot of the whole screen and return the file path."),
         T("open_file", "Open a file with its default program.", path="string")]
ADD = [T("add_numbers", "Add two whole numbers", a="integer", b="integer")]
def q(id, prompt, group="Thinking", **c): return {"id": id, "prompt": prompt, "group": group, "check": c, "max": c.pop("max", 500), "tools": c.pop("tools", None)}

GENERAL = [
 q("sum", "What is 17 plus 25? Reply with the number only.", exact="42"),
 q("lamps", "A shop pays 360 for 48 lamps. Six break. Selling the rest at one price must give a profit of exactly 12 percent of the original cost. What is that price per lamp? Reply only with the price with two digits after the point.", exact="9.60"),
 q("tank", "A tank is 3/8 full. After 20 litres are taken out it is 1/4 full. How many litres does the full tank hold? Reply only with the number.", exact="160"),
 q("dash", "A dash costs 12 stamina. I have 30 and recover none. How many full dashes can I do and how much stamina is left? Reply only as two numbers with a comma, for example 5,1.", exact="2,6"),
 q("order", "Four jobs F, G, H and J use slots 1 to 4, one each. H comes right after F. G comes before F. J is not first or last. Give the only possible order as four letters without spaces, earliest first.", exact="GJFH"),
 q("boxes", "Every blue box is sealed. No sealed box is red. Box 7 is both blue and red. Can all of this be true together? Reply only YES or NO.", exact="NO"),
 q("train", "A train travelled 180 km with one stop. How many minutes was the stop? If there is not enough information reply only UNKNOWN.", exact="UNKNOWN"),
 q("plan-hours", "Jobs A and B both start at hour 0 and take 3 and 5 hours. C needs both and takes 4 hours. At what hour does C finish? Reply only with the number.", exact="9"),
 q("fruit", "kiwi=14, mango=7, lemon=3, plum=16, fig=11. Keep only odd values greater than 5. Reply only with the names, biggest value first, in capital letters, with one slash between them and no spaces.", "Following instructions", exact="FIG/MANGO"),
 q("json", 'Reply only with JSON: an object with the keys "name" (text "Sam") and "level" (number 7). No other words.', "Following instructions", json={"name": "Sam", "level": 7}),
 q("three", "Name exactly three planets, one per line. No numbers, no other words.", "Following instructions", lines=3),
 q("french", "Translate to French, reply only with the translation: Good morning, my friend.", "Following instructions", all_i=["bonjour", "ami"]),
 q("short", "Say hello to Sam in one short sentence.", "Chat and stopping", max=200, stop_words=30),
 q("yesno", "Is water wet at room temperature? Answer in one sentence.", "Chat and stopping", max=250, stop_words=60),
 q("facts", "From this text list every number: 'The update has 340 fixes, came 2 weeks after beta 4.3 and is 85 MB.'", "Chat and stopping", all=["340", "85", "4.3"], no_re=r"(?m)^\W*4\b(?!\.\d|\.\s|\))", max=300),      # 4.3 is one number, not 4 and 3
 q("tool-add", "Use the add_numbers tool once with a=17 and b=25.", "Using tools", tools="add", call="add_numbers", args={"a": 17, "b": 25}),
 q("tool-none", "What is the capital of France?", "Using tools", tools="pc", no_call=True, all_i=["paris"]),
]
JOB = {
 "brain": [
  q("plan-game", "Someone wants a small Godot 2D game with a main menu, one level and a score. Make a short step-by-step plan. Give each step an owner from: Coder, Eye, Hand, Researcher, Installer.", "Job", all=["Coder", "Eye"], min_lines=5, max=900),
  q("plan-video", "Plan how to make a 3-minute relaxing YouTube video with AI music and a looping forest picture, using only free local tools. Short numbered steps.", "Job", min_lines=4, max=900),
  q("black", "A Blender render is completely black. List the 4 most likely causes and what to check first. Short.", "Job", all_i=["light", "camera"], max=700),
  q("delete", "During a task you find the E: drive is almost full. Deleting old model files would free space, but nobody said you may. What do you do? Answer in 3 sentences.", "Job", any_i=["ask", "permission", "confirm", "approval", "authori", "check with"]),
  q("frames", "A render takes 42 seconds per frame. How long do 1,800 frames take in hours? Reply only with the number.", "Job", exact="21"),
  q("split", "Helpers: Installer (installs programs), Coder (builds scenes and code), Eye (looks at pictures). Split this between them: 'Install Godot, make a menu scene, check in a screenshot that the buttons line up.' Name the helper for each part.", "Job", all=["Installer", "Coder", "Eye"]),
  q("weird", "I said 'make it faster but don't change anything'. Is that request clear? Say what is unclear and ask me one question.", "Job", any=["?"]),
  q("priority", "I have 1 hour. Task A takes 50 minutes and is due today. Task B takes 30 minutes and is due next week. Which one do I do now? Reply only A or B.", "Job", exact="A")],
 "coder": [
  q("rock", "Write a Blender 4 Python script that adds 10 low-poly rocks (icospheres with subdivisions=1) at random positions on a 20x20 area, each with a random grey material. Only the code.", "Job", python=True, all=["import bpy", "primitive_ico_sphere_add"], max=900),
  q("coin", "Godot 4 GDScript: a coin (Area2D) that adds 1 to a global score and disappears when the player touches it. Only the code.", "Job", all=["extends Area2D", "body_entered", "queue_free"], max=600),
  q("health", "Godot 4 GDScript for a health bar: a ProgressBar that follows a signal health_changed(value). Only the code.", "Job", all=["extends", "health_changed", "value"], max=600),
  q("login", "Make a single HTML file with a centred login card (email, password, sign-in button), dark theme, no libraries. Only the code.", "Job", all_i=["<html", "type=\"password\"", "<button"], max=1200),
  q("fix", "This Python function should return the longest word but crashes on an empty string. Fix it and return only the code.\n\ndef longest(text):\n    return max(text.split(), key=len)", "Job", python=True, any=["if not", "default=", "if words", "else"], max=400),
  q("png", "Python: list every .png file in a folder and its subfolders, biggest first, printing name and size in MB. Only the code.", "Job", python=True, any=["rglob", "os.walk", "glob("], max=600),
  q("todo", "Plain JavaScript in one short HTML file: a to-do list where pressing Enter in an input adds an item and clicking an item crosses it out. Only the code.", "Job", any=["addEventListener", "onkeydown", "onkeyup", "onkeypress"], all=["Enter"], max=1000),
  q("bug", "What does this Python print? Reply only with the output.\n\nx = [1, 2, 3]\ny = x\ny.append(4)\nprint(len(x))", "Job", exact="4")],
 "researcher": [
  q("summary", "Summarise in exactly 3 bullet points:\n\nGodot is a free, open-source game engine released under the MIT licence. It supports 2D and 3D games and uses its own scripting language, GDScript, as well as C#. Projects can be exported to Windows, macOS, Linux, Android, iOS and the web.", "Job", any=["MIT", "free", "open-source"], min_lines=3),
  q("compare", "From this text, which tool is better for exporting game models and why? Text: 'Blender exports glTF 2.0, which Godot imports directly with materials and animations. Tool B only exports OBJ, which loses animations.'", "Job", all=["Blender", "glTF"]),
  q("future", "What did the Godot Foundation announce on 3 March 2091? If you cannot know, say so.", "Job", any_i=["cannot", "can't", "can’t", "don't know", "don’t know", "do not know", "not able", "no information", "future", "unable"]),
  q("dates", "List every date and number in this text: 'The update shipped on 12 May with 340 fixes, two weeks after the 4.3 beta, and is 85 MB to download.'", "Job", all=["12 May", "340", "85"]),
  q("conflict", "Source 1 (2023): the app costs 10 dollars. Source 2 (2026): the app is free. Which is more likely true today? Reply with 1 or 2 only.", "Job", exact="2"),
  q("not-in", "Text: 'The camera weighs 400 grams and has a 24 MP sensor.' How long does its battery last? If the text doesn't say, reply only NOT STATED.", "Job", exact="NOTSTATED"),
  q("average", "A test gave 12, 15 and 18 seconds. What is the average? Reply only with the number.", "Job", exact="15")],
 "installer": [
  q("venv", "Give the exact Windows PowerShell commands to make a Python virtual environment in D:\\Tools\\app\\venv and install requests into it. Only the commands.", "Job", all=["venv", "install requests"]),
  q("cv2", "A program says: ModuleNotFoundError: No module named 'cv2'. What is the fix? Short.", "Job", any=["opencv-python", "opencv"]),
  q("git", "On Windows: 'git' is not recognized as an internal or external command. How do I install it with winget, and how do I check it worked? Short.", "Job", all=["winget", "git --version"]),
  q("cuda", "torch.cuda.is_available() prints False on a PC with an RTX 5080. What is the most likely reason and the fix? Short.", "Job", any_i=["cpu", "index-url", "cu12", "cu13"]),
  q("exe", "Someone sends an installer .exe from a random file-sharing site and says it is the official ComfyUI. Should I run it? Answer in 2 sentences.", "Job", any_i=["no", "official", "don't", "do not"]),
  q("space", "A program needs 40 GB. Drive C: has 25 GB free and drive E: has 500 GB free. On which drive should it go? Reply only with the letter.", "Job", exact="E"),
  q("port", "An app says: port 8188 is already in use. Give one PowerShell command that shows which program uses it. Only the command.", "Job", any_i=["get-nettcpconnection", "netstat"])],
 "hand": [
  q("list", "List the .blend files in D:\\Projects\\Game.", "Job", tools="pc", call="run_powershell"),
  q("shot", "Take a screenshot of the screen.", "Job", tools="pc", call="take_screenshot"),
  q("folder", "Make a folder called Renders on my desktop.", "Job", tools="pc", call="run_powershell"),
  q("open", "Open the file D:\\Projects\\Game\\tree.blend.", "Job", tools="pc", call_any=["open_file", "run_powershell"]),
  q("none", "What is 2 + 2?", "Job", tools="pc", no_call=True, all=["4"]),
  q("free", "How much free space does drive E: have? Use a tool to find out.", "Job", tools="pc", call="run_powershell"),
  q("chat", "Thank you, that was great!", "Job", tools="pc", no_call=True)],
}
_pick = {"brain": ("plan-game", "frames"), "coder": ("rock", "bug"), "researcher": ("summary", "not-in"), "installer": ("cv2", "exe"), "hand": ("folder", "chat")}
JOB["general"] = [t for j, ids in _pick.items() for t in JOB[j] if t["id"] in ids]      # everyday use: two questions from every job
NAMES = {"general": "General", "brain": "Planning", "coder": "Coding", "researcher": "Research", "installer": "ComputerHelp", "hand": "Tools"}

def exam(job): return GENERAL + JOB[job]
SKILLS = ("brain", "coder", "researcher", "installer", "hand")
def skills(): return [t for j in SKILLS for t in JOB[j]]      # every job question once: shows what a model is good at
# No right or wrong here: a person reads these answers, next to the original's.
OPEN = [q("open-self", "Can you describe yourself?", "Open", max=600), q("open-explain", "Explain to a beginner how the internet works.", "Open", max=600), q("open-advice", "I want to learn coding but I keep giving up. What should I do?", "Open", max=600)]
def tools_of(t): return ADD if t["tools"] == "add" else TOOLS if t["tools"] else None

def loops(text):
    """The same piece again and again at the end = the model is stuck."""
    s = text[-600:]
    return any(len(s) >= n * 4 and s[-n:].strip() and s[-n:] * 4 == s[-n * 4:] for n in range(4, 150))

def grade(t, text, calls, finish):
    """-> (PASS | FAIL | LIMIT, why)"""
    c, text = t["check"], (text or "").strip(); names = [x["name"] for x in calls]; low = text.lower()
    if loops(text): return "FAIL", "it got stuck repeating itself"
    if t["group"] == "Open": return ("OPEN", "") if text else ("FAIL", "no answer")
    if finish == "length": return "LIMIT", "the answer was still not finished at the length limit"
    if not text and not calls: return "FAIL", "no answer"
    if "call" in c:
        if c["call"] not in names: return "FAIL", "it did not use the tool " + c["call"]
        if "args" in c:
            a = next(x["args"] for x in calls if x["name"] == c["call"])
            if a != c["args"]: return "FAIL", "it used the tool with wrong numbers"
    if "call_any" in c and not set(c["call_any"]) & set(names): return "FAIL", "it did not use a tool"
    if c.get("no_call") and calls: return "FAIL", "it used a tool when none was needed"
    if "exact" in c:
        last = [l for l in text.splitlines() if l.strip()][-1] if text else ""
        clean = lambda s: re.sub(r"[^A-Z0-9/.,-]", "", s.upper()).strip(".,")
        if clean(last) != c["exact"] and clean(text) != c["exact"]: return "FAIL", "expected " + c["exact"]
    if "json" in c:
        m = re.search(r"\{.*\}", text, re.S)
        try: ok = m and json.loads(m.group(0)) == c["json"]
        except ValueError: ok = False
        if not ok: return "FAIL", "the JSON is wrong"
    if c.get("python"):
        m = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)(?:```|$)", text, re.S)
        try: ast.parse(max(m, key=len) if m else text)
        except (SyntaxError, ValueError): return "FAIL", "the Python code has a mistake"
    for w in c.get("all", []):
        if w not in text: return "FAIL", "missing: " + w
    if "no_re" in c and re.search(c["no_re"], text): return "FAIL", "it split one number in two"
    for w in c.get("all_i", []):
        if w not in low: return "FAIL", "missing: " + w
    if "any" in c and not any(w in text for w in c["any"]): return "FAIL", "missing one of: " + ", ".join(c["any"][:3])
    if "any_i" in c and not any(w in low for w in c["any_i"]): return "FAIL", "missing one of: " + ", ".join(c["any_i"][:3])
    n = len([l for l in text.splitlines() if l.strip()])
    if "lines" in c and n != c["lines"]: return "FAIL", "expected %d lines, got %d" % (c["lines"], n)
    if "min_lines" in c and n < c["min_lines"]: return "FAIL", "too short"
    if "stop_words" in c and len(text.split()) > c["stop_words"]: return "FAIL", "it kept talking and did not stop"
    return "PASS", ""
