"""Offline, disposable benchmark. Never run project code or modify source reports."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

parser = argparse.ArgumentParser()
parser.add_argument("--binary", type=Path)
parser.add_argument("--project", type=Path, default=Path.cwd())
parser.add_argument("--tokens", action="store_true")
parser.add_argument("--report", type=Path)
parser.add_argument("--mcp-server", type=Path)
parser.add_argument("--context-only", action="store_true")
args = parser.parse_args()
if args.context_only and not args.mcp_server:
    parser.error("--context-only requires --mcp-server")
rows = []
encoding = None
if args.tokens:
    try:
        import tiktoken
        import tiktoken.load

        def offline(*_args, **_kwargs):
            raise OSError("offline cache miss")

        tiktoken.load.read_file = offline
        encoding = tiktoken.get_encoding("o200k_base")
    except Exception:
        print("SKIP tokens: requires installed tiktoken and cached o200k_base")

binary = args.binary.resolve() if args.binary else None
project = args.project.resolve()
rtk = shutil.which("rtk")
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, LC_ALL="C",
           GIT_TERMINAL_PROMPT="0", GIT_PAGER="cat")


def run(*cmd, cwd=None, code=0, stdin=None):
    p = subprocess.run(cmd, cwd=cwd or root, env=env, timeout=30, input=stdin,
                       capture_output=True)
    if p.returncode != code:
        raise ValueError(f"expected exit {code}, got {p.returncode}")
    return p.stdout


def check(name, task, optional=False):
    row = {"case": name}
    try:
        raw, compact, ok = task()
        if not raw or not compact:
            raise ValueError("empty output")
        row.update(raw_bytes=len(raw), output_bytes=len(compact),
                   saved_pct=round(100 * (1 - len(compact) / len(raw)), 2))
        if encoding:
            a, b = [len(encoding.encode_ordinary(v.decode("utf8"))) for v in (raw, compact)]
            row.update(raw_tokens=a, output_tokens=b, token_saved_pct=round(100*(1-b/a), 2))
        row["status"] = "PASS" if ok else ("REVIEW" if optional else "FAIL")
    except Exception as error:
        row.update(status="REVIEW" if optional else "FAIL", reason=str(error)[:120])
    rows.append(row)


def skip(name, reason):
    rows.append(dict(case=name, status="SKIP", reason=reason))


def git_case(kind, tool):
    raw = run("git", kind)
    if tool == "rtk":
        out = run(rtk, "git", kind)
    elif tool == "binary":
        out = run(binary, "changes" if kind == "diff" else "status")
    else:
        out = run("git", kind, "--stat" if kind == "diff" else "--short")
    # This task only asks which files changed, never whether a patch is correct.
    return raw, out, all(p.encode() in out for p in names)


def map_case():
    listing = run("git", "ls-files")
    result = run("git", "grep", "-F", "-e", "Window capture", "--", "PROJECT_MAP.md")
    return listing, result, b"src/capture.py" in result and (root / "src/capture.py").exists()


def adapter(folder, *params, code=0):
    if binary:
        return run(binary, "project", *params, cwd=folder, code=code)
    return run(sys.executable, "-I", str(Path(__file__).with_name("project.py").resolve()),
               *params, cwd=folder, code=code)


def synthetic():
    (root / "agentbridge.toml").write_text('''version=1
results="results"
patterns=["*.json"]
[profiles.run]
marker="session"
match=["session.display_wh"]
[profiles.run.fields]
fps="session.useful_fps"
''')
    dest = root / "results"
    dest.mkdir()
    a, b = dest / "a.json", dest / "b.json"
    data = {"session": {"display_wh": [1920, 1080], "useful_fps": 30},
            "samples": list(range(2000))}
    a.write_text(json.dumps(data))
    data["session"]["useful_fps"] = 37
    b.write_text(json.dumps(data))
    raw = a.read_bytes() + b.read_bytes()
    out = adapter(root, "compare", a, b)
    data["session"]["display_wh"] = [1280, 720]
    b.write_text(json.dumps(data))
    adapter(root, "compare", a, b, code=1)
    return raw, out, b'Second minus first {"fps": 7}' in out


def archive():
    before = sample.read_bytes()
    out = adapter(project, "analyze", sample)
    data = json.loads(before)["scenarios"]
    single = data["npu_only"]["devices"]["NPU"]
    both = data["gpu_and_npu"]["devices"]["NPU"]
    expected = {"npu_only_requests_per_second": single["throughput_requests_per_second"],
                "concurrent_npu_requests_per_second": both["throughput_requests_per_second"],
                "concurrent_npu_p95_ms": both["p95_latency_ms"]}
    values = json.loads(out.splitlines()[-1].split(b" ", 1)[1])
    return before, out, values == expected and before == sample.read_bytes()


def log_case():
    log = root / "build.log"
    failed = subprocess.run([sys.executable, "-I", "-c",
        "print('error E001');print('warning W1\\n'*700);print('password=FAKE warning');"
        "print('fatal E999');raise SystemExit(17)"], capture_output=True, cwd=root)
    log.write_bytes(failed.stdout)
    out = run(binary, "log", log)
    ok = (failed.returncode == 17 and b"E001" in out and b"E999" in out
          and b"FAKE" not in out and b"omitted" in out and log.read_bytes() == failed.stdout)
    return failed.stdout, out, ok


def context_case():
    # Pass synthetic data only. Explicitly supplied, trusted stdio server.
    path = args.mcp_server.resolve(strict=True)
    cmd = ["node", path] if path.suffix in (".js", ".mjs", ".cjs") else [path]
    cmd.extend(["--agent", "codex"])
    code = "print('normal output\\n'*2000);print('error E123')"
    raw = run(sys.executable, "-I", "-c", code)
    requests = [
        dict(id=1, method="initialize", params=dict(protocolVersion="2024-11-05",
             capabilities={}, clientInfo=dict(name="AgentBridge", version="1"))),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/call", params=dict(name="ctx_execute", arguments=dict(
             language="python", code=code, intent="error E123")))]
    with subprocess.Popen(cmd, cwd=root, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        timer = threading.Timer(30, proc.kill)
        timer.start()
        try:
            for request in requests:
                payload = json.dumps(dict(jsonrpc="2.0", **request)) + "\n"
                proc.stdin.write(payload.encode())
                proc.stdin.flush()
                if "id" not in request:
                    continue
                for line in proc.stdout:
                    if line.startswith(b"{"):
                        reply = json.loads(line)
                        if reply.get("id") == request["id"]:
                            if "error" in reply:
                                raise ValueError("RPC: " + json.dumps(reply["error"])[:240])
                            result = reply["result"]
                            break
                else:
                    raise ValueError("No MCP response")
        finally:
            timer.cancel()
            proc.kill()
    out = json.dumps(result["content"]).encode()
    ok = not result.get("isError") and b"error E123" in out
    if not ok:
        print("MCP isError:", bool(result.get("isError")), "reply:", out[:600].decode())
        raise ValueError("MCP error or missing error E123 marker. Savings invalid.")
    return raw, out, True


with tempfile.TemporaryDirectory(prefix="agentbridge-") as tmp:
    root = Path(tmp)
    if not args.context_only:
        run("git", "init", "-q")
        (root / "src").mkdir()
        names = ["src/capture.py", "src/report.py"]
        for i in range(120):
            (root / "src" / f"module{i}.py").touch()
        for name in names:
            (root / name).write_text("# baseline\n")
        (root / "PROJECT_MAP.md").write_text("Window capture -> src/capture.py\n")
        run("git", "add", ".")
        run("git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "fixture")
        for name in names:
            (root / name).write_text("# baseline\n" + "# changed\n"*150)
        for kind in ("status", "diff"):
            tool = "binary" if binary else "git"
            check(tool+" "+kind, lambda: git_case(kind, tool))
            if rtk:
                check("RTK "+kind, lambda: git_case(kind, "rtk"), True)
            else:
                skip("RTK "+kind, "rtk absent")
        check("synthetic map lookup", map_case)
        check("synthetic comparison", synthetic)
        sample = project / "results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json"
        if sample.exists() and (project / "agentbridge.toml").exists():
            check("NeuroBridge archive", archive)
        else:
            skip("NeuroBridge archive", "specify --project with NeuroBridge checkout")
        if binary:
            check("failed build preview", log_case)
        else:
            skip("failed build preview", "requires Rust binary")
    if args.mcp_server:
        check("Context Mode", context_case, True)
    else:
        skip("Context Mode", "supply --mcp-server with trusted stdio entry point")

for row in rows:
    print(row["status"], row["case"], row.get("reason") or
          f"{row['raw_bytes']} -> {row['output_bytes']} bytes ({row['saved_pct']}% saved)")
    if "raw_tokens" in row:
        print("  o200k_base estimate", row["raw_tokens"], "->", row["output_tokens"])
if args.report:
    with args.report.open("x", encoding="utf8") as handle:
        json.dump(rows, handle, indent=2)
print("Output sizes only. No estimate of plan usage. REVIEW requires raw evidence.")
sys.exit(int(any(r["status"] in ("FAIL", "REVIEW") for r in rows)))
