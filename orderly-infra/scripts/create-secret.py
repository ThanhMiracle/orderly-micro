"""Create credentials once, before the first install. Never update a live database here."""
import getpass
import json
import os
import secrets
import subprocess
import sys

namespace = sys.argv[1] if len(sys.argv) > 1 else "orderly"
password = os.getenv("ADMIN_PASSWORD")
if password is None:
    password = getpass.getpass("ADMIN_PASSWORD (8-128): ")
    if password != getpass.getpass("Repeat ADMIN_PASSWORD: "):
        sys.exit("Passwords differ")
if not 8 <= len(password) <= 128:
    sys.exit("ADMIN_PASSWORD must have 8-128 characters")

roles = ("auth", "inventory", "notifications", "orders", "payments", "products", "shipping")
data = {"PG_" + role.upper(): secrets.token_hex(24) for role in roles}
data["RABBITMQ_PASSWORD"] = secrets.token_hex(24)
data["ADMIN_PASSWORD"] = password
secret = {
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": "orderly-secrets", "namespace": namespace},
    "type": "Opaque",
    "stringData": data,
}
subprocess.run(["kubectl", "create", "-f", "-"], input=json.dumps(secret), text=True, check=True)
