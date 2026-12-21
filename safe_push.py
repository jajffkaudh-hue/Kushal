import pathlib
import re
import subprocess
import sys

PATTERNS = [
    r"\b\d{8,12}:[A-Za-z0-9_-]{25,}\b",
    r"ghp_[A-Za-z0-9]{20,}",
    r"sk-[A-Za-z0-9_-]{20,}",
]
SKIP_DIRS = {".git", "__pycache__", "venv", ".venv"}


def scan_repo() -> list[tuple[str, str]]:
    leaks: list[tuple[str, str]] = []
    for path in pathlib.Path(".").rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        for pat in PATTERNS:
            if re.search(pat, content):
                leaks.append((str(path), pat))
    return leaks


def main() -> None:
    leaks = scan_repo()
    if leaks:
        print("PUSH BLOCKED - Token/Secret mila:")
        for file_path, pat in leaks:
            print(f"  - {file_path} ({pat})")
        sys.exit(1)

    msg = sys.argv[1] if len(sys.argv) > 1 else "update bot"
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-m", msg], check=False)
    subprocess.run(["git", "push"], check=True)
    print("Clean push complete.")


if __name__ == "__main__":
    main()
