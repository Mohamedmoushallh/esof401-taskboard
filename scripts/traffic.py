"""Exercise only tasks this script creates. No third-party packages required."""
import argparse
import json
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(method, path, expected, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request("http://127.0.0.1:8000" + path, method=method, data=body,
                  headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        if response.status != expected:
            raise RuntimeError(f"{method} {path} expected {expected}, got {response.status}: {raw}")
        return json.loads(raw) if raw else None


def run(rounds, delay):
    print(call("GET", "/health", 200))
    for i in range(rounds):
        created = call("POST", "/tasks", 201, {"title": f"Demo {i+1}"})
        if created not in call("GET", "/tasks", 200):
            raise RuntimeError("The new task was not returned")
        path = "/tasks/" + str(created["id"])
        call("DELETE", path, 204)
        call("DELETE", path, 404)
        call("POST", "/tasks", 422, {"title": " "})
        print(f"Round {i+1}: 201, 200, 204, 404, 422 verified", flush=True)
        sleep(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--delay", type=float, default=2)
    args = parser.parse_args()
    run(args.rounds, args.delay)
