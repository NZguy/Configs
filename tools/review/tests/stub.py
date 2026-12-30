"""Stands in for dotnet and Godot in the review tests. Records each call, then acts by its first argument."""
import json
import os
import socket
import subprocess
import sys
import time

args = sys.argv[1:]
record = os.environ.get("STUB_RECORD")
if record:
    with open(record, "a", encoding="utf-8") as f:
        f.write(json.dumps({"args": args, "cwd": os.getcwd(), "godot": os.environ.get("GODOT_BIN", "")}) + "\n")

kind = args[0] if args else ""
if kind == "agents":
    # Claude's list, from a file the test writes. "fail" and "sleep" in it stand for a failed and a slow read, "orphan" for one left hanging.
    only = os.environ.get("STUB_ONLY_PORT")
    if only:
        held = socket.socket()
        try:
            held.bind(("127.0.0.1", int(only)))  # freed when this process ends, however it ends
        except OSError:
            with open(record, "a", encoding="utf-8") as f:
                f.write(json.dumps({"args": ["overlap"]}) + "\n")
    with open(os.environ["STUB_AGENTS"], encoding="utf-8") as f:
        text = f.read()
    if text == "sleep":
        time.sleep(60)
    if text == "orphan":  # ends at once, leaving a child that holds its output
        print("[]", flush=True)
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"], stdout=sys.stdout)
        sys.exit(0)
    print(text)
    sys.exit(1 if text == "fail" else 0)
fail_flag = os.environ.get("STUB_FAIL_FLAG")
if fail_flag and os.path.exists(fail_flag) and kind in ("build", "named", "quick"):
    print("stub failure")
    sys.exit(1)

if kind == "list":
    # Same layout as PrintList in tools/Integ/Program.cs.
    print("Commands:\n  quick  quick integ suite\n  full   every integ test, automated\n\nInteg tests:")
    print(f"  {'demo_route':<22} {'scenario':<9} {'quick full':<18} Walks the demo route")
    print(f"  {'other_test':<22} {'scenario':<9} {'full':<18} Something else")
    print(f"  {'range_manual':<22} {'scenario':<9} {'manual-only':<18} You drive it. Never ends by itself.")
elif kind == "named":
    names = args[args.index("--tests") + 1].split(",")
    for name in names:
        out = os.path.join(os.getcwd(), "TestResults", "playtests", name)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"status": "finished", "scenario": name, "passed": True, "ticks": 42, "failures": []}, f)
    print("=== Summary ===")
    for name in names:
        print(f"PASS  {name}  ok")
elif kind == "slow":
    pid_file = os.environ.get("STUB_CHILD_PID")
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    if pid_file:
        with open(pid_file, "w") as f:
            f.write(str(child.pid))
    time.sleep(60)
elif kind == "game":
    time.sleep(float(os.environ.get("STUB_GAME_SECONDS", "30")))
print("stub done", kind)
