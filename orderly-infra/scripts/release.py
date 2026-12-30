"""Pin one tag and verify the rendered change before publishing to GitOps."""
import os
import subprocess
import sys
from pathlib import Path

import yaml


def render():
    content = subprocess.check_output([
        "helm", "template", "orderly", ".", "-n", "orderly",
        "-f", "values-deploy.yaml", "-f", "values-ci.yaml",
    ])
    return {(doc["kind"], doc["metadata"]["name"]): doc
            for doc in yaml.safe_load_all(content) if doc}


directory, service = sys.argv[1:]
os.chdir(directory)
path = Path("values-ci.yaml")
repository = os.environ["IMAGE_REPOSITORY"]
if path.exists():
    values = yaml.safe_load(path.read_text())
else:
    values = {"image": {"repository": repository, "onlyTagged": True}}
    path.write_text(yaml.safe_dump(values))

if service == "chart":
    # Existing releases can retain their original image.tag as a fallback.
    render()
    sys.exit(0)

image = values["image"]
if image["repository"] != repository:
    sys.exit("Registry changed. Migrate the shared repository separately.")
chart = yaml.safe_load(Path("values.yaml").read_text())
if "tags" not in chart["image"] or service not in chart["apps"]:
    sys.exit("Run orderly-chart to update the shared chart before promoting this service.")

before = render()
tag = os.environ["IMAGE_TAG"]
image.setdefault("tags", {})[service] = tag
path.write_text(yaml.safe_dump(values, sort_keys=True))
after = render()
target = ("Deployment", service)
before.pop(target, None)
deployment = after.pop(target)
if before != after:
    sys.exit(f"Refusing changes outside Deployment/{service}")
pod = deployment["spec"]["template"]["spec"]
expected = f"{repository}/{service}:{tag}"
if any(container["image"] != expected
       for container in pod["containers"] + pod.get("initContainers", [])):
    sys.exit(f"Expected {expected} in Deployment/{service}")
print(f"Verified Deployment/{service} -> {expected}")
