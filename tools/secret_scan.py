"""Scan the files Git would publish for secrets and personal details.

Prints the rule, file:line and a masked preview only, so running it never exposes what it finds.
Exits 1 if anything matches, 0 if clean.

    python3 tools/secret_scan.py .
"""
import re
import subprocess
import sys
from collections import defaultdict

RULES = {
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    "anthropic_or_openai_key": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}"),
    "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "telegram_bot_token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "discord_webhook": re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "url_api_key_param": re.compile(r"[?&](?:api[-_]?key|apikey|token|access_token|key)=([A-Za-z0-9_-]{16,})", re.I),
    "url_basic_auth": re.compile(r"https?://[^/\s:@]+:([^/\s@]{6,})@"),
    "assigned_secret": re.compile(
        r"""(?i)\b(?:api[_-]?key|api[_-]?secret|secret[_-]?key|client[_-]?secret|password|passwd|private[_-]?key"""
        r"""|auth[_-]?token|access[_-]?token|bot[_-]?token|seed[_-]?phrase|mnemonic)\b["']?\s*[:=]\s*["']([^"'\s]{8,})["']"""),
    "solana_keypair_array": re.compile(r"\[\s*(?:\d{1,3}\s*,\s*){63}\d{1,3}\s*\]"),
    "base58_88": re.compile(r"(?<![A-Za-z0-9])[1-9A-HJ-NP-Za-km-z]{87,88}(?![A-Za-z0-9])"),
    "ipv4": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
}


def mask(value: str) -> str:
    return f"{value[:3]}…(len {len(value)})"


def scan_line(line: str) -> list[tuple[str, str]]:
    """Return (rule, matched value) for every match in one line."""
    hits = []
    for rule, rx in RULES.items():
        for m in rx.finditer(line[:20000]):
            hits.append((rule, m.group(1) if m.groups() and m.group(1) else m.group(0)))
    return hits


def tracked_files(root: str) -> list[str]:
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout.decode()
    return [f for f in out.split("\0") if f]


def scan(root: str) -> dict[str, list[str]]:
    found = defaultdict(list)
    for f in tracked_files(root):
        try:
            data = open(f"{root}/{f}", "rb").read()
        except OSError:
            continue
        if b"\0" in data[:4096]:  # skip binary files
            continue
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            for rule, value in scan_line(line):
                found[rule].append(f"{f}:{n} {mask(value)}")
    return found


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 else "."
    found = scan(root)
    for rule, hits in sorted(found.items()):
        print(f"{rule}: {len(hits)}")
        for h in sorted(set(hits))[:8]:
            print("   ", h)
    print("files scanned:", len(tracked_files(root)))
    print("no matches" if not found else "REVIEW THE MATCHES ABOVE BEFORE SHARING")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
