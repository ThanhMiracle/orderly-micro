"""One-time PostgreSQL provisioning by a DBA, separate from the chart."""
import argparse
import base64
import json
import os
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--namespace", default="orderly")
parser.add_argument("--secret", default="orderly-secrets")
parser.add_argument("--test-container", help="Disposable Docker database used by CI only")
args = parser.parse_args()
roles = ("auth", "inventory", "notifications", "orders", "payments", "products", "shipping")

if args.test_container:
    command = ["docker", "exec", "-i", "-e", "PGPORT"]
    for role in roles:
        command.extend(["-e", "PG_" + role.upper()])
    command.extend([args.test_container, "psql", "-U", "postgres", "-d", "orderly"])
else:
    for key in ("PGHOST", "PGDATABASE", "PGUSER", "PGSSLMODE"):
        if not os.getenv(key) or os.environ[key].endswith(".invalid"):
            sys.exit(f"Set {key} for the target database before provisioning")
    command = ["psql"]

secret = json.loads(subprocess.check_output([
    "kubectl", "-n", args.namespace, "get", "secret", args.secret, "-o", "json"
]))["data"]
env = os.environ.copy()
sql = ["BEGIN;"]
for role in roles:
    key = "PG_" + role.upper()
    env[key] = base64.b64decode(secret[key]).decode()
    if not env[key]:
        sys.exit(f"Empty password for {role}")
    sql.extend([
        f"\\getenv role_password {key}",
        f"""CREATE ROLE "{role}" LOGIN PASSWORD :'role_password';""",
        f'CREATE SCHEMA "{role}" AUTHORIZATION "{role}";',
        f'ALTER ROLE "{role}" IN DATABASE :"DBNAME" SET search_path TO "{role}";',
        f'GRANT CONNECT ON DATABASE :"DBNAME" TO "{role}";',
    ])
sql.append("COMMIT;")
# psql quotes passwords as SQL literals. Stop and roll back if any object already exists.
subprocess.run(command + ["-X", "-v", "ON_ERROR_STOP=1", "-f", "-"],
               input="\n".join(sql), text=True, env=env, check=True)
