"""Prepare an immutable, reviewable GitOps patch using read-only Git credentials."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "orderly-infra/helm/orderly"
DIST = ROOT / "dist"


def git(directory, *args):
    return subprocess.check_output(["git", *args], cwd=directory, text=True).strip()


def render(work):
    content = subprocess.check_output([
        "helm", "template", "orderly", ".", "-n", "orderly",
        "-f", "values-deploy.yaml", "-f", "values-ci.yaml",
    ], cwd=work)
    resources = {(doc["kind"], doc["metadata"]["name"]): doc
                 for doc in yaml.safe_load_all(content) if doc}
    return content, resources


def prepare(work, target):
    source = git(ROOT, "rev-parse", "HEAD")
    origin = git(ROOT, "remote", "get-url", "origin")
    refs = {ref: sha for sha, ref in (line.split() for line in git(
        ROOT, "ls-remote", origin, "refs/heads/master", "refs/heads/gitops"
    ).splitlines())}
    if source != refs.get("refs/heads/master") or source != os.environ["SOURCE_SHA"]:
        sys.exit("Release source must be current master")
    base = refs.get("refs/heads/gitops", "NEW")
    git(work, "init", "-q")
    if base != "NEW":
        git(work, "fetch", "-q", "--depth=2", origin, "refs/heads/gitops")
        git(work, "checkout", "-q", "--detach", "FETCH_HEAD")
        if git(work, "rev-parse", "HEAD") != base:
            sys.exit("GitOps changed during preparation")
        if not all((work / name).is_file() for name in ("values-ci.yaml", "Chart.yaml")):
            sys.exit("Unmanaged GitOps branch")
    elif target != "all":
        sys.exit("Initialize gitops with TARGET=all")

    apps = set(yaml.safe_load((CHART / "values.yaml").read_text())["apps"])
    if target not in apps | {"all", "chart", "rollback"}:
        sys.exit("Unknown release target")
    single = target in apps
    if single:
        _, before = render(work)
    if target == "rollback":
        # Restore the previous tree as a new commit. Never rewrite branch history.
        git(work, "read-tree", "--reset", "-u", "HEAD^")
    elif target in {"chart", "all"}:
        for name in ("templates", "Chart.yaml", "values.yaml", "values-deploy.yaml"):
            dst = work / name
            if name == "templates":
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(CHART / name, dst)
            else:
                shutil.copyfile(CHART / name, dst)

    path = work / "values-ci.yaml"
    repo = os.environ["IMAGE_REPOSITORY"]
    values = (yaml.safe_load(path.read_text()) if path.exists()
              else {"image": {"repository": repo, "onlyTagged": True}})
    image = values["image"]
    deploy = yaml.safe_load((work / "values-deploy.yaml").read_text())
    if image["repository"] != repo or deploy["image"]["repository"] != repo:
        sys.exit("Migrate existing images and registry before releasing")
    changed = apps if target == "all" else {target} if single else set()
    for name in sorted(changed):
        pin = (DIST / f"{name}.pin").read_text().strip()
        if not re.fullmatch(re.escape(source) + r"-[0-9]+@sha256:[0-9a-f]{64}", pin):
            sys.exit(f"Invalid candidate digest for {name}")
        image.setdefault("tags", {})[name] = pin
    if changed:
        path.write_text(yaml.safe_dump(values, sort_keys=True))

    manifest, after = render(work)
    if ("StatefulSet", "redis") in after or ("Service", "redis") in after:
        sys.exit("Refusing to reintroduce Redis inside Kubernetes")
    for name in apps:
        deployment = after.get(("Deployment", name))
        if not deployment:
            sys.exit(f"Missing Deployment/{name}. Use TARGET=all for a complete release.")
        pod = deployment["spec"]["template"]["spec"]
        if name in changed:
            expected = f"{repo}/{name}:{image['tags'][name]}"
            if any(c["image"] != expected for c in pod["containers"] + pod.get("initContainers", [])):
                sys.exit(f"Unexpected image for {name}")
        if name in {"cart", "inventory", "products", "orders", "worker"}:
            env = {v["name"]: v for v in pod["containers"][0]["env"]}
            if (env.get("REDIS_HOST", {}).get("value") != "192.168.1.110"
                    or env.get("REDIS_PASSWORD", {}).get("valueFrom", {}).get("secretKeyRef")
                    != {"name": "orderly-redis", "key": "REDIS_PASSWORD"}):
                sys.exit(f"Invalid external Redis configuration for {name}")
    if single:
        before.pop(("Deployment", target), None)
        after.pop(("Deployment", target))
        if before != after:
            sys.exit(f"Refusing changes outside Deployment/{target}")
    git(work, "add", "-A")
    patch = subprocess.check_output(["git", "diff", "--cached", "--binary"], cwd=work)
    if not patch:
        sys.exit("No changes to deploy")
    tree = git(work, "write-tree")
    (DIST / "tree").write_text(tree + "\n")
    (DIST / "base").write_text(base + "\n")
    (DIST / "changes.patch").write_bytes(patch)
    (DIST / "orderly.yaml").write_bytes(manifest)
    print(f"Review {target}: master={source} gitops={base} tree={tree}")


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        prepare(Path(tmp), sys.argv[1])
