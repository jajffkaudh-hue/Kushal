import os
import sys

required = ["BOT_TOKEN"]
missing = [k for k in required if not os.environ.get(k, "").strip()]

if missing:
    print(f"ERROR: Missing env vars -> {', '.join(missing)}")
    sys.exit(1)

owner = os.environ.get("OWNER_HANDLE", "@RAHU_LKING89").strip()
print(f"ENV OK | Owner: {owner}")
