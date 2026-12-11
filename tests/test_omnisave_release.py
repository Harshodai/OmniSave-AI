import os, subprocess, sys, tempfile, unittest, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "release" / "strip_counts.py"


class StripCounts(unittest.TestCase):
    def run_in(self, d, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=d, capture_output=True, text=True)

    def test_removes_counts_and_check_passes(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / "docs").mkdir()
            (p / "README.md").write_text(
                "| Platform  | Saves | What the date means |\n|-----------|------:|---------------------|\n"
                "| LinkedIn  | 3,044 | Day the post went up |\n| **Total** | **5,869** | Collected Dec 4 to 5, 2026 |\n"
                "Passages of about 1,300 characters.\n")
            (p / "docs" / "OMNISAVE.md").write_text("Site reported no more items at 1,389. Instagram shows no total.\n")
            self.assertEqual(self.run_in(d, "--check").returncode, 1)
            self.assertEqual(self.run_in(d).returncode, 0)
            self.assertEqual(self.run_in(d, "--check").returncode, 0)
            readme = (p / "README.md").read_text()
            self.assertIn("| LinkedIn  | Day the post went up |", readme)
            self.assertNotIn("Total", readme)
            self.assertIn("1,300 characters", readme)  # ordinary numbers stay

    def test_repo_is_clean_now(self):
        self.assertEqual(self.run_in(ROOT, "--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
