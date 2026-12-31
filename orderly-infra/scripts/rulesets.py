"""Generate GitHub branch ruleset JSON for inspection. Never changes GitHub."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("app_id", type=int, help="GitHub App ID of the Jenkins GitOps writer")
parser.add_argument("output", type=Path)
args = parser.parse_args()
if args.app_id <= 0:
    parser.error("app_id must be positive")
args.output.mkdir(parents=True, exist_ok=True)


def write(name, branches, rules, bypass=None):
    data = {
        "name": name, "target": "branch", "enforcement": "active",
        "conditions": {"ref_name": {"include": ["refs/heads/" + b for b in branches], "exclude": []}},
        "bypass_actors": bypass or [], "rules": rules,
    }
    (args.output / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


# Separate history protection so even the GitOps writer cannot delete or force-push.
write("orderly-history", ["master", "develop", "gitops"],
      [{"type": "deletion"}, {"type": "non_fast_forward"}])
write("orderly-review", ["master", "develop"], [
    {"type": "pull_request", "parameters": {
        "required_approving_review_count": 1, "require_code_owner_review": True,
        "dismiss_stale_reviews_on_push": True, "require_last_push_approval": True,
        "required_review_thread_resolution": True,
    }},
])
write("orderly-gitops", ["gitops"], [{"type": "creation"}, {"type": "update"}],
      [{"actor_type": "Integration", "actor_id": args.app_id, "bypass_mode": "always"}])
