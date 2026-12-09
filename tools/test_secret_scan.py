import os
import subprocess
import tempfile
import unittest

from tools.secret_scan import mask, scan, scan_line

# Fake secrets are built at runtime so this file doesn't trip the scanner itself.
FAKE_AWS = "AKIA" + "Q" * 16
FAKE_GH = "ghp_" + "a1" * 18
FAKE_IP = ".".join(["10", "20", "30", "40"])


class ScanLineTests(unittest.TestCase):
    def test_finds_common_secrets(self):
        self.assertIn(("aws_access_key", FAKE_AWS), scan_line(f"key = {FAKE_AWS}"))
        self.assertIn(("github_token", FAKE_GH), scan_line(FAKE_GH))
        self.assertIn(("ipv4", FAKE_IP), scan_line(f"ssh root@{FAKE_IP}"))

    def test_assigned_secret_returns_only_the_value(self):
        line = 'client_secret = "' + "s3cr3tvalue" + '"'
        self.assertIn(("assigned_secret", "s3cr3tvalue"), scan_line(line))

    def test_clean_line_has_no_hits(self):
        self.assertEqual(scan_line("DERIBIT_CLIENT_SECRET="), [])
        self.assertEqual(scan_line("python3 tools/secret_scan.py ."), [])

    def test_mask_hides_the_value(self):
        self.assertEqual(mask(FAKE_AWS), "AKI…(len 20)")


class ScanRepoTests(unittest.TestCase):
    def test_scans_files_git_would_publish_and_skips_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            with open(os.path.join(d, ".gitignore"), "w") as f:
                f.write(".env\n")
            with open(os.path.join(d, ".env"), "w") as f:
                f.write(f"KEY={FAKE_AWS}\n")
            with open(os.path.join(d, "notes.md"), "w") as f:
                f.write(f"server {FAKE_IP}\n")
            found = scan(d)
            self.assertEqual(set(found), {"ipv4"})
            self.assertTrue(found["ipv4"][0].startswith("notes.md:1 "))


if __name__ == "__main__":
    unittest.main()
