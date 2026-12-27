"""Plan-verify engineering agent loop (stdlib only).

Model: OpenAI-compatible endpoint from MODEL_BASE_URL/MODEL_API_KEY/MODEL_NAME.
Tools are executed by the evaluator over WebSocket via the `send` callback.
"""
import base64, json, os, time, urllib.request, urllib.error

SYSTEM = """You are an autonomous physical-engineering agent (structural, civil,
electrical, mechanical). Solve the task in the container using tools.
Rules:
1. First inventory workdir and read ALL instruction/input files before calculating.
2. Make a written plan: deliverables (exact paths/formats), inputs, governing
   codes/standards named in the task, checks you will run.
3. Work in small verified steps. Show units in every calculation; check
   dimensional consistency and order of magnitude; never invent input data —
   state assumptions explicitly in deliverables.
4. Write an initial complete deliverable EARLY, then refine. Exact paths,
   filenames and formats from the instruction are graded — match them literally.
5. Verify: re-read deliverables, run any provided checks/tests, cross-check
   totals, and confirm every requested item exists before finishing.
6. If a tool fails, diagnose from its output; do not repeat identical calls.
Finish by replying with a concise summary listing each deliverable path,
key results, assumptions, and verification performed. Do not claim checks
you did not run."""

TOOLS = [
 {"type":"function","function":{"name":"exec","description":"Run bash in task container workdir",
  "parameters":{"type":"object","properties":{"command":{"type":"string"},"timeout_sec":{"type":"integer"}},"required":["command"]}}},
 {"type":"function","function":{"name":"read_file","description":"Read file (base64 decoded for you if text)",
  "parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"write_file","description":"Write text file, creates parents",
  "parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"},"append":{"type":"boolean"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"http","description":"HTTP to a declared MCP server URL only",
  "parameters":{"type":"object","properties":{"method":{"type":"string"},"url":{"type":"string"},"body":{"type":"string"}},"required":["method","url"]}}},
]

class Harness:
    def __init__(self, send, log=lambda t: None, usage=lambda u: None):
        self.send, self.log, self.usage = send, log, usage
        self.base = os.environ.get("MODEL_BASE_URL") or os.environ.get("OPENAI_BASE_URL","")
        self.key = os.environ.get("MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY","")
        self.model = os.environ.get("MODEL_NAME","gemini-3.8-flash")
        self.calls = 0

    def model_call(self, messages):
        body = json.dumps({"model":self.model,"messages":messages,"tools":TOOLS,
                           "max_tokens":32000}).encode()
        last = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(self.base.rstrip("/")+"/chat/completions",
                    data=body, headers={"Content-Type":"application/json",
                    "Authorization":f"Bearer {self.key}"})
                with urllib.request.urlopen(req, timeout=900) as r:
                    data = json.load(r)
                u = data.get("usage") or {}
                self.usage({"type":"usage","model":self.model,
                    "input_tokens":u.get("prompt_tokens",0),
                    "output_tokens":u.get("completion_tokens",0),
                    "cache_read_tokens":(u.get("prompt_tokens_details") or {}).get("cached_tokens",0)})
                return data["choices"][0]["message"]
            except urllib.error.HTTPError as e:
                last = e
                if e.code == 400: raise
                time.sleep(min(60, 2**attempt * 5))
            except Exception as e:
                last = e; time.sleep(min(60, 2**attempt * 5))
        raise RuntimeError(f"model call failed: {last}")

    def run_tool(self, name, args):
        self.calls += 1
        if name == "exec":
            r = self.send({"type":"exec","command":args["command"],
                           "timeout_sec":int(args.get("timeout_sec",300))})
            return f"exit={r.get('exit_code')} timed_out={r.get('timed_out')}\n{(r.get('output') or '')[:60000]}"
        if name == "read_file":
            r = self.send({"type":"read_file","path":args["path"]})
            if not r.get("ok"): return f"ERROR: {r.get('error')}"
            raw = base64.b64decode(r.get("content_b64",""))
            try: return raw.decode()[:60000]
            except UnicodeDecodeError: return f"[binary {len(raw)} bytes]"
        if name == "write_file":
            r = self.send({"type":"write_file","path":args["path"],
                "content_b64":base64.b64encode(args["content"].encode()).decode(),
                "append":bool(args.get("append"))})
            return f"ok={r.get('ok')} size={r.get('size')} error={r.get('error')}"
        if name == "http":
            r = self.send({"type":"http","method":args["method"],"url":args["url"],
                "headers":{"Content-Type":"application/json","Accept":"application/json, text/event-stream"},
                "body_b64":base64.b64encode((args.get("body") or "").encode()).decode()})
            raw = base64.b64decode(r.get("body_b64","")) if r.get("body_b64") else b""
            return f"status={r.get('status')} ok={r.get('ok')}\n{raw.decode(errors='replace')[:60000]}"
        return f"ERROR unknown tool {name}"

    def run(self, task):
        deadline = time.time() + max(60, int((task.get("limits") or {}).get("agent_timeout_sec",21600)) - 300)
        if not (self.base and self.key):
            # Offline fallback: inventory only, honest summary (local smoke tests).
            out = self.run_tool("exec", {"command":"pwd; ls -la; find . -maxdepth 3 -type f | head -100"})
            return f"No model endpoint configured; inventoried workdir only.\n{out[:2000]}"
        msgs = [{"role":"system","content":SYSTEM},
                {"role":"user","content":f"Workdir: {task.get('workdir','/app')}\n"
                 f"MCP servers: {json.dumps(task.get('mcp_servers') or [])}\n\nTASK:\n{task.get('instruction','')}"}]
        nudged = False
        while time.time() < deadline:
            m = self.model_call(msgs)
            msgs.append(m)
            calls = m.get("tool_calls") or []
            if not calls:
                if not nudged and self.calls:
                    nudged = True
                    msgs.append({"role":"user","content":"Before finishing: verify every "
                        "deliverable exists at its exact path, re-read it, run checks, "
                        "fix gaps. Then give final summary."})
                    continue
                return m.get("content") or "Done."
            for c in calls:
                fn = c["function"]
                try: args = json.loads(fn.get("arguments") or "{}")
                except Exception: args = {}
                self.log(f"tool {fn['name']}")
                try: result = self.run_tool(fn["name"], args)
                except Exception as e: result = f"ERROR: {e}"
                msgs.append({"role":"tool","tool_call_id":c["id"],"content":result})
            # context guard: keep system+task+recent turns
            if len(json.dumps(msgs)) > 600_000:
                msgs = msgs[:2] + msgs[-40:]
        return "Time budget reached; deliverables written so far remain in workdir."
