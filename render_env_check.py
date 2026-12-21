name: Secret Guard

on:
  push:
    branches: [ main, master ]
  pull_request:

jobs:
  guard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Scan for leaked tokens
        run: |
          python3 - <<'EOF'
          import pathlib, re, sys

          patterns = [
              r"\b\d{8,12}:[A-Za-z0-9_-]{25,}\b",
              r"ghp_[A-Za-z0-9]{20,}",
              r"AIza[0-9A-Za-z\-_]{30,}",
          ]
          skip_dirs = {".git", ".github", "__pycache__", "venv", ".venv"}
          hits = []
          for p in pathlib.Path(".").rglob("*"):
              if not p.is_file() or any(part in skip_dirs for part in p.parts):
                  continue
              try:
                  text = p.read_text(encoding="utf-8", errors="ignore")
              except Exception:
                  continue
              for pat in patterns:
                  if re.search(pat, text):
                      hits.append((str(p), pat))
          if hits:
              for path, pat in hits:
                  print(f"LEAK FOUND: {path} matches {pat}")
              sys.exit(1)
          print("No token leaks found.")
          EOF
