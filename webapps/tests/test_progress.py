"""How far an installation is, read from the real output of flatpak."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from polaris_launch import manage  # noqa: E402

# as flatpak writes it to a terminal
LINE = ("\rInstalling 2/2\u2026 \x1b[2m\u2588\u2588 \x1b[22m        45%  3 MB/s"
        "\x1b]9;4;1;45\x1b\\\x1b[6n")


class ProgressTest(unittest.TestCase):
    def test_overall_percent_of_several_steps(self):
        self.assertEqual(manage.parse_progress(LINE), 72)
        self.assertEqual(manage.parse_progress("Installing\u2026  \u2588 7%"), 7)

    def test_other_lines_say_nothing(self):
        self.assertIsNone(manage.parse_progress("Looking for matches\u2026"))
        self.assertIsNone(manage.parse_progress(" 1. [ ] org.test.App 1 i local < 60 MB"))

    def test_whole_error_is_kept(self):
        output = "Looking\r\n\x1b[31merror: \x1b[0mFailed to install x:\r\nNo space left on device\r\n"
        self.assertEqual(manage._reason(output, 1), "Failed to install x: No space left on device")

    @unittest.skipUnless(sys.platform == "linux", "needs a pseudo terminal")
    def test_reports_while_the_program_runs(self):
        seen = []
        script = r"printf 'Installing 1/2\342\200\246 10%%\rInstalling 2/2 80%%\n'"
        code, _ = manage._watched(["sh", "-c", script], seen.append)
        self.assertEqual(code, 0)
        self.assertEqual(seen[-1], 90)


if __name__ == "__main__":
    unittest.main()
