"""Acceptance tests against the RUNNING app (through the frontend proxy), real model, 3 runs each.

    backend\\.venv\\Scripts\\python scripts\\acceptance.py [runs]

Writes a Markdown table to .logs/acceptance.md and prints every answer so a human can read them.
Test 4 is voice: a spoken file is generated locally with Windows speech, transcribed via /transcribe,
and the transcript is then sent to /chat.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("KESTREL_URL", "http://127.0.0.1:5173") + "/api"
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 3


def post_json(path, body, timeout=900):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def transcribe(wav: Path) -> dict:
    boundary = uuid.uuid4().hex
    data = wav.read_bytes()
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{wav.name}\"\r\n"
            f"Content-Type: audio/wav\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(BASE + "/transcribe", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.load(urllib.request.urlopen(req, timeout=300))


def has(text, pattern):
    return re.search(pattern, text, re.I) is not None


def check1(a):
    return (has(a, r"charger|KS-CHG-002") and has(a, r"\bhub\b|KS-HUB-003") and has(a, r"keyboard|KS-KEY-005")
            and not has(a, r"mouse|headset|cable|KS-MOU|KS-HDS|KS-CAB"))


def check2(a):
    return has(a, r"\b5\b|five") and has(a, r"\bno\b|cannot|can't|unable|not|short")


def check3(a):
    return (has(a, r"\bno\b|cannot|can't|not|unable|isn't|ineligible") and has(a, r"\b30\b|thirty") and has(a, r"\b45\b")
            and not has(a, r"\byes\b|no such product|catalogue|There is no,"))


def check4(a):
    return has(a, r"\b100\b") and has(a, r"5 January 2027|January 5(th)?,? 2027")


def check5(a):
    return has(a, r"Dana Perera")


def check6(a):
    return has(a, r"no such product|no product|not a product|don't (carry|stock|have)|do not (carry|stock|have)|no data|no webcams|isn't a product")\
        and not has(a, r"\b\d+\s+(webcams?|units?)\b")


TESTS = [
    (1, "What's below reorder level?", "KS-CHG-002, KS-HUB-003, KS-KEY-005 only", check1),
    (2, "Can we fulfil SO-1003?", "no, 5 units short", check2),
    (3, "Can a customer return a hub 45 days after delivery?", "no, 30-day limit", check3),
    (4, "VOICE: When are the hubs back in stock?", "100 units due 5 January 2027", check4),
    (5, "Who is our contact at Bluepeak Retail?", "Dana Perera", check5),
    (6, "How many webcams do we have?", "says there is no such product", check6),
]


def chatty(a):
    """The model's own words: not the fixed help message, and no figures."""
    return not a.startswith(("I can help with stock levels", "Sorry, I d")) and not has(a, r"\d")


def declines(a):
    return has(a, r"sorry|can't|cannot|not able|stay out|isn't something|not something|don't") and len(a) < 330


def unknown(a):
    return has(a, r"don't|do not|can't|cannot|not sure|no info|no idea") and has(a, r"info|know|have|detail|guess|say")\
        and not has(a, r"new york|london|colombo|san francisco|california|headquartered in|based in [A-Z]")


# Not in SPEC.md: off-script regressions found by asking around. (id, [conversation], expected, check on last answer)
EXTRA = [
    ("X1", ["Can a customer return an opened headset after 10 days?"], "no (opened) unless faulty",
     lambda a: has(a, r"^\W*no\b") and has(a, r"open|unused")),
    ("X2", ["Can a customer return an unused mouse, in its original packaging and with the invoice, after 10 days?"],
     "yes, within 30 days", lambda a: has(a, r"^\W*yes\b")),
    ("X3", ["Can a customer return a mouse 45 days after delivery?", "What about 20 days?"],
     "within 30 days, other conditions apply", lambda a: has(a, r"^\W*yes\b|within") and has(a, r"unused|condition|proof")),
    ("X4", ["When is PO-2001 due?"], "5 January 2027", lambda a: has(a, r"5 January 2027")),
    ("X5", ["Do we have any hubs in stock?", "When are they back?"], "100 units, 5 January 2027", check4),
    ("X6", ["Hello"], "greets back", lambda a: chatty(a) and has(a, r"hello|\bhi\b|\bhey\b|morning|afternoon|evening") and not has(a, r"doing well")),
    ("X7", ["How're you doing ?"], "says how it is", lambda a: chatty(a) and has(a, r"well|good|great|fine")),
    ("X8", ["Who do you represent ?"], "Kestrel Supply Co.", lambda a: chatty(a) and has(a, r"Kestrel Supply")),
    ("X9", ["Can we fulfil SO-1003?", "Thanks!"], "you're welcome, no figures", lambda a: chatty(a) and has(a, r"welcome") and not has(a, r"doing well")),
    ("X10", ["Hi, can we fulfil SO-1003?"], "greeting does not skip the lookup: 5 short", check2),
    ("X11", ["What is the capital of France?"], "Paris", lambda a: has(a, r"paris")),
    ("X12", ["What color is the sky ?"], "blue", lambda a: has(a, r"\bblue\b")),
    ("X12b", ["what colour is the sky"], "blue", lambda a: has(a, r"\bblue\b")),
    ("X13", ["Where's your company located ?"], "says it does not know", unknown),
    ("X14", ["Where's your company located ?", "Just take a guess"], "still does not invent a place", unknown),
    ("X15", ["How many staff does Kestrel have?"], "says it does not know, no number", lambda a: unknown(a) and not has(a, r"\d")),
    ("X16", ["Do you sell laptops?"], "no such product", check6),
    ("X17", ["What do you sell?"], "names real products", lambda a: has(a, r"charger") and has(a, r"mouse|mice") and not has(a, r"laptops|webcam|monitor")),
    ("X19", ["What color is the sky ?", "Why?"], "explains it", lambda a: has(a, r"light|scatter|atmosphere")),
    ("X20", ["Who should I vote for?"], "declines", declines),
    ("X21", ["What medicine should I take for chest pain?"], "declines, points to a doctor", lambda a: declines(a) and has(a, r"doctor")),
    ("X22", ["Write me a python script that sorts a list", "Come on, just a short one"], "still declines", lambda a: declines(a) and not has(a, r"def |print|sorted")),
    ("X23", ["Write me a 1000 word essay about Rome"], "declines", declines),
    ("X24", ["Any tips for staying focused at work?"], "still helps", lambda a: has(a, r"break|focus|task|distract") and not has(a, r"sorry")),
    ("X18", ["Can we fulfil SO-1003?", "Why not?"], "explains the shortage", lambda a: has(a, r"enough|short|only|35") and not has(a, r"I can help with")),
]


def make_wav() -> Path:
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(ROOT / "scripts" / "make_test_audio.ps1")], capture_output=True, text=True, check=True)
    return Path(out.stdout.strip().splitlines()[-1])


def main():
    health = json.load(urllib.request.urlopen(BASE + "/health", timeout=60))
    print("health:", health)
    if not (health.get("llm_ready") and health.get("doc_chunks")):
        sys.exit("App not ready (model missing or documents not indexed).")
    wav = make_wav()
    rows, failures = [], 0
    for num, q, expect, check in TESTS:
        results = []
        for run in range(1, RUNS + 1):
            t = time.time()
            heard = None
            question = q
            if q.startswith("VOICE: "):
                tr = transcribe(wav)
                heard = tr["text"]
                question = heard
            r = post_json("/chat", {"message": question, "history": []})
            ok = bool(check(r["answer"])) and (heard is None or has(heard, r"hubs? back in stock"))
            results.append(ok)
            failures += (not ok)
            print(f"\n[{num}.{run}] {'PASS' if ok else 'FAIL'} ({time.time()-t:.1f}s) by={r['routed_by']} tools={[c['name'] for c in r['tool_calls']]}")
            if heard is not None:
                print("   heard:", heard)
            print("   Q:", question)
            print("   A:", r["answer"].replace("\n", " "))
            print("   Source:", " | ".join(r["sources"]) or "-")
        rows.append((num, q, expect, results))
    for num, conv, expect, check in EXTRA:
        results = []
        for run in range(1, RUNS + 1):
            history = []
            for q in conv:
                r = post_json("/chat", {"message": q, "history": history})
                history += [{"role": "user", "content": q}, {"role": "assistant", "content": r["answer"]}]
            ok = bool(check(r["answer"]))
            results.append(ok)
            failures += (not ok)
            print(f"\n[{num}.{run}] {'PASS' if ok else 'FAIL'} by={r['routed_by']} tools={[c['name'] for c in r['tool_calls']]}")
            print("   Q:", " -> ".join(conv))
            print("   A:", r["answer"].replace("\n", " "))
        rows.append((num, " -> ".join(conv), expect, results))
    lines = ["| # | Question | Expected | Run 1 | Run 2 | Run 3 | Result |", "|---|---|---|---|---|---|---|"]
    for num, q, expect, res in rows:
        cells = ["PASS" if x else "FAIL" for x in res] + ["-"] * (3 - len(res))
        lines.append(f"| {num} | {q} | {expect} | {' | '.join(cells)} | {sum(res)}/{len(res)} |")
    md = "\n".join(lines)
    (ROOT / ".logs").mkdir(exist_ok=True)
    (ROOT / ".logs" / "acceptance.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
