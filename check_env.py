import os
import sys

required = ["9004896138:AAHyymJrQa43CisWOP2PKDbpPz7ClT5cNtg"]
missing = [k for k in required if not os.environ.get(k, "").strip()]

if missing:
    print(f"ERROR: Missing env vars -> {', '.join(missing)}")
    sys.exit(1)

owner = os.environ.get("OWNER_HANDLE", "@RAHU_LKING89").strip()
print(f"ENV OK | Owner: {owner}")
