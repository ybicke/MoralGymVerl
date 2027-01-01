#!/usr/bin/env python3
"""Lambda Cloud API client for scripts/lambda/ (stdlib only).

    lambda_api.py types                      instance types, price, regions with capacity
    lambda_api.py list                       running instances
    lambda_api.py launch <type> <region> <ssh_key> <filesystem> <name>   -> instance id
    lambda_api.py wait <id> [timeout_s]      block until active, print the IP
    lambda_api.py ip <id|name>
    lambda_api.py status <id>                status word; "gone" if unknown
    lambda_api.py terminate <id|name>

Needs LAMBDA_API_KEY in the environment.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cloud.lambda.com/api/v1"


def call(method, path, body=None):
    key = os.environ.get("LAMBDA_API_KEY") or sys.exit("ERROR: LAMBDA_API_KEY is not set")
    req = urllib.request.Request(
        BASE + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": "lambda-launcher"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["data"]
    except urllib.error.HTTPError as e:
        sys.exit(f"ERROR: {method} {path} -> {e.code} {e.read().decode(errors='replace')[:500]}")


def instances():
    return call("GET", "/instances")


def resolve(ref):
    """Instance by id or by name (names are unique among running instances here)."""
    hits = [i for i in instances() if ref in (i["id"], i.get("name"))]
    if len(hits) != 1:
        sys.exit(f"ERROR: {len(hits)} running instances match '{ref}'")
    return hits[0]


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "types":
        for name, t in sorted(call("GET", "/instance-types").items()):
            regions = [r["name"] for r in t["regions_with_capacity_available"]]
            price = t["instance_type"]["price_cents_per_hour"] / 100
            print(f"{name:28s} ${price:6.2f}/h  {', '.join(regions) or '-'}")
    elif cmd == "list":
        for i in instances():
            price = i["instance_type"]["price_cents_per_hour"] / 100
            print(f"{i['id']}  {i.get('name') or '-':50s} {i['status']:10s} "
                  f"{i.get('ip') or '-':15s} {i['instance_type']['name']} ${price:.2f}/h")
    elif cmd == "launch":
        itype, region, key, fs, name = args
        data = call("POST", "/instance-operations/launch", {
            "region_name": region, "instance_type_name": itype, "ssh_key_names": [key],
            "file_system_names": [fs], "name": name})
        print(data["instance_ids"][0])
    elif cmd == "wait":
        deadline = time.time() + int(args[1] if len(args) > 1 else 1200)
        while time.time() < deadline:
            i = call("GET", f"/instances/{args[0]}")
            if i["status"] == "active" and i.get("ip"):
                print(i["ip"])
                return
            if i["status"] in ("terminated", "terminating", "unhealthy"):
                sys.exit(f"ERROR: instance {args[0]} is {i['status']}")
            time.sleep(15)
        sys.exit(f"ERROR: instance {args[0]} not active in time; it is still billed, terminate it")
    elif cmd == "status":
        live = {i["id"]: i["status"] for i in instances()}
        print(live.get(args[0], "gone"))
    elif cmd == "ip":
        print(resolve(args[0])["ip"])
    elif cmd == "terminate":
        iid = args[0] if len(args[0]) == 32 and "-" not in args[0] else resolve(args[0])["id"]
        call("POST", "/instance-operations/terminate", {"instance_ids": [iid]})
        print(f"terminated {iid}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
