#!/usr/bin/env python3
"""A stand-in for the GitHub CLI, for testing the install scripts.

It answers `gh api` and `gh auth status` from a JSON file named by
FAKE_GH_STATE and records every call, as one JSON line, in FAKE_GH_LOG.

The state file holds:
  auth_status  the text `gh auth status` prints
  routes       "METHOD path" -> {"status": 200, "body": ...}. Any "{n}" in a
               string body is replaced by how many times that route was called.
A route that isn't listed answers 404.
"""

import json
import os
import subprocess
import sys


def set_field(payload, key, value):
    """Set one `gh api` field: key, key[sub], key[] or key[][sub]."""
    if "[" not in key:
        payload[key] = value
        return
    head, rest = key.split("[", 1)
    parts = [head] + [p.rstrip("]") for p in rest.split("[")]
    if parts[1] == "":
        items = payload.setdefault(head, [])
        if len(parts) == 2:
            items.append(value)
            return
        sub = parts[2]
        if not items or sub in items[-1]:
            items.append({})
        items[-1][sub] = value
        return
    node = payload
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def read_value(value, typed):
    if value.startswith("@"):
        with open(value[1:]) as f:
            return f.read()
    if typed and value in ("true", "false"):
        return value == "true"
    if typed and value.isdigit():
        return int(value)
    return value


def main(argv):
    with open(os.environ["FAKE_GH_STATE"]) as f:
        state = json.load(f)
    log_path = os.environ["FAKE_GH_LOG"]

    if argv[:2] == ["auth", "status"]:
        print(state.get("auth_status", "Logged in to github.com"))
        return 0
    if not argv or argv[0] != "api":
        print(f"fake gh: unsupported command {argv}", file=sys.stderr)
        return 2

    method, path, jq, body_in, silent = None, None, None, None, False
    fields = {}
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--method", "-X"):
            method = args[i + 1]
            i += 2
        elif arg in ("--jq", "-q"):
            jq = args[i + 1]
            i += 2
        elif arg == "--input":
            src = args[i + 1]
            body_in = json.loads(sys.stdin.read() if src == "-" else open(src).read())
            i += 2
        elif arg in ("--raw-field", "-f", "--field", "-F"):
            key, value = args[i + 1].split("=", 1)
            set_field(fields, key, read_value(value, arg in ("--field", "-F")))
            i += 2
        elif arg == "--silent":
            silent = True
            i += 1
        elif arg == "--paginate":
            i += 1
        elif arg.startswith("-"):
            print(f"fake gh: unsupported flag {arg}", file=sys.stderr)
            return 2
        else:
            path = arg.lstrip("/")
            i += 1
    if method is None:
        method = "POST" if fields or body_in is not None else "GET"

    key = f"{method} {path}"
    counts = state.setdefault("_counts", {})
    counts[key] = counts.get(key, 0) + 1
    with open(os.environ["FAKE_GH_STATE"], "w") as f:
        json.dump(state, f)
    with open(log_path, "a") as f:
        entry = {"method": method, "path": path, "fields": fields}
        if body_in is not None:
            entry["input"] = body_in
        f.write(json.dumps(entry) + "\n")

    route = state["routes"].get(key, {"status": 404, "body": {"message": "Not Found"}})
    status = route.get("status", 200)
    body = route.get("body", {})
    text = json.dumps(body).replace("{n}", str(counts[key]))

    if status >= 400:
        print(text)
        message = body.get("message", "error") if isinstance(body, dict) else "error"
        print(f"gh: {message} (HTTP {status})", file=sys.stderr)
        return 1
    if silent or status == 204:
        return 0
    if jq:
        result = subprocess.run(
            ["jq", "--raw-output", jq], input=text, capture_output=True, text=True
        )
        sys.stdout.write(result.stdout)
        return result.returncode
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
