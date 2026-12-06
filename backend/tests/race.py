"""Race 20 authenticated requests for one idle pile and cancel the winner."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pile", type=int)
    parser.add_argument("username")
    parser.add_argument("password")
    parser.add_argument("--url", default="http://localhost:8080/api")
    args = parser.parse_args()

    def post(path, payload, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        request = Request(args.url + path, json.dumps(payload).encode(), headers)
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    _, login = post("/auth/login", dict(username=args.username, password=args.password))
    token = login["data"]["access_token"]
    gate = Barrier(20)

    def reserve(_):
        gate.wait(timeout=10)
        return post("/reservations", {"pile_id": args.pile}, token)

    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(reserve, range(20)))
    winners = [r for status, r in results if status < 300 and r["code"] == 0]
    conflicts = sum(status == 409 and r["code"] != 0 for status, r in results)
    for result in winners:
        rid = result["data"]["id"]
        _, cancelled = post(f"/reservations/{rid}/cancel", {}, token)
        if cancelled["code"] != 0:
            raise RuntimeError(cancelled)
    print(f"成功 {len(winners)}，占用冲突 {conflicts}")
    if len(winners) != 1 or conflicts != 19:
        raise SystemExit(results)


if __name__ == "__main__":
    main()
