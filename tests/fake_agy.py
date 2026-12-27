#!/usr/bin/env python3
import json
import os
import sys
import time

if "--version" in sys.argv:
    print("agy 1.1.19-fake")
elif "--help" in sys.argv:
    print("--add-dir --input-format --output-format --model")
elif "/usage" in sys.argv:
    print(json.dumps({
        "command": {"data": {"groups": [
            {"name": "Gemini 3.7", "buckets": [
                {"id": "five-hour", "window": "5h", "remaining_fraction": 0.625,
                 "reset_time": "2026-08-23T12:00:00Z"},
                {"id": "weekly", "window": "7d", "remaining_fraction": 0.07125,
                 "reset_time": "2026-08-25T12:00:00Z"}
            ]},
            {"name": "Disabled model", "buckets": [
                {"id": "weekly", "window": "7d", "remaining_fraction": None, "disabled": True}
            ]}
        ]}}
    }))
elif "models" in sys.argv:
    if os.environ.get("FAKE_AGY_MODELS_ERROR"):
        print(json.dumps({"status": "ERROR", "error": "not authenticated"}), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps({"command": {"data": {"models": [{"id": "gemini-3.7-flash-high"}]}}}))
elif "mcp" in sys.argv:
    print("NAME                 TYPE   STATUS   COMMAND/URL")
    if not os.environ.get("FAKE_AGY_MCP_NONE"):
        print("fake-mcp             stdio  enabled  /bin/fake-mcp")
elif "stream-json" in sys.argv:
    request = sys.stdin.readline()
    if "--conversation" in sys.argv and "FAKE_AGY_RESUME_RESPONSE" in os.environ:
        # A recovery turn: answer cleanly whatever the first turn did.
        for key in ("FAKE_AGY_STDERR", "FAKE_AGY_EXIT", "FAKE_AGY_STATUS", "FAKE_AGY_WARNING"):
            os.environ.pop(key, None)
        os.environ["FAKE_AGY_RESPONSE"] = os.environ["FAKE_AGY_RESUME_RESPONSE"] or request
    time.sleep(float(os.environ.get("FAKE_AGY_SLEEP", "0")))
    if os.environ.get("FAKE_AGY_EDIT"):
        from pathlib import Path
        Path("user.txt").write_text("worker change\n")
        Path("worker-new.txt").write_text("new output\n")
    if os.environ.get("FAKE_AGY_SHELL"):
        import subprocess
        subprocess.run(os.environ["FAKE_AGY_SHELL"], shell=True, check=True)
    if os.environ.get("FAKE_AGY_LOG"):
        with open(sys.argv[sys.argv.index("--log-file") + 1], "w") as log:
            log.write(os.environ["FAKE_AGY_LOG"])
    if os.environ.get("FAKE_AGY_STDERR"):
        print(os.environ["FAKE_AGY_STDERR"], file=sys.stderr)
    print(json.dumps({"event": "init", "conversation_id": "fake-conversation"}))
    status = os.environ.get("FAKE_AGY_STATUS", "ERROR" if os.environ.get("FAKE_AGY_WARNING") else "SUCCESS")
    # Same shape as real AGY 1.2: the outcome is nested under "result".
    print(json.dumps({"event": "result", "result": {"status": status, "conversation_id": "fake-conversation",
                                                    "response": os.environ.get("FAKE_AGY_RESPONSE", request)}}))
    raise SystemExit(int(os.environ.get("FAKE_AGY_EXIT", "0")))
else:
    print(json.dumps({"status": "SUCCESS", "response": "fake"}))
