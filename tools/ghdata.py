"""Save a file to the repository's "data" branch through GitHub's API (used by the workflows)."""
import base64, json, os, sys, time, urllib.request, urllib.error

REPO, TOKEN, BRANCH = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"], "data"
API = f"https://api.github.com/repos/{REPO}"


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def ensure_branch():
    if call("GET", f"/git/ref/heads/{BRANCH}")[0] == 200:
        return
    _, repo = call("GET", "")
    _, head = call("GET", f"/git/ref/heads/{repo['default_branch']}")
    call("POST", "/git/refs", {"ref": f"refs/heads/{BRANCH}", "sha": head["object"]["sha"]})


def put(name, data: bytes, message):
    ensure_branch()
    for attempt in range(4):
        st, cur = call("GET", f"/contents/{name}?ref={BRANCH}")
        body = {"message": message, "branch": BRANCH, "content": base64.b64encode(data).decode()}
        if st == 200:
            if base64.b64decode(cur.get("content", "")) == data:
                return
            body["sha"] = cur["sha"]
        st, _ = call("PUT", f"/contents/{name}", body)
        if st in (200, 201):
            return
        time.sleep(2 * (attempt + 1))
    raise SystemExit(f"could not save {name} (HTTP {st})")


if __name__ == "__main__":
    path = sys.argv[1]
    put(os.path.basename(path), open(path, "rb").read(), sys.argv[2] if len(sys.argv) > 2 else f"Update {os.path.basename(path)}")
    print("saved", path)
