"""Print chosen claims of a signed identity token. The token itself is never printed."""
import base64
import json
import os

payload = os.environ["TOKEN"].split(".")[1]
claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
for key in ("iss", "aud", "sub", "repository", "repository_id", "repository_owner_id", "ref",
            "event_name", "runner_environment", "job_workflow_ref"):
    print(f"{key:<20} {claims.get(key, '-')}")
print(f"{'valid for':<20} {claims['exp'] - claims['iat']} seconds")
