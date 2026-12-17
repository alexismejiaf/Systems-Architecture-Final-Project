"""Prueba el hook real sin contactar con GitHub. Ejecutar con Python y Bash."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
import unittest


class PrePushTest(unittest.TestCase):
    def test_push(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()

            def git(*args, success=True):
                result = subprocess.run(["git", *args], cwd=work, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(result.returncode == 0, success, result.stdout)
                return result.stdout

            def commit(text):
                (work / "example.txt").write_text(text + "\n", encoding="utf8")
                git("add", "example.txt")
                git("commit", "-m", "test")

            git("init", "--bare", "../remote.git")
            git("init", "-b", "main")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.org")
            git("config", "commit.gpgsign", "false")
            git("remote", "add", "origin", "../remote.git")
            commit("base")
            git("push", "origin", "main")
            shutil.copytree(Path(__file__).parent, work / ".github/scripts")
            for _ in range(2):
                subprocess.run(["bash", ".github/scripts/install-pre-push.sh"],
                               cwd=work, check=True)
            shutil.rmtree(work / ".github")

            git("switch", "-c", "feature")
            commit("feature")
            git("push", "origin", "feature")
            git("switch", "-c", "markers", "main")
            commit("<<<<<<< HEAD")
            self.assertIn("example.txt", git("push", "origin", "markers", success=False))
            git("switch", "main")
            commit("main")
            git("push", "origin", "main")
            git("switch", "feature")
            commit("second change")
            self.assertIn("Conflictos de merge", git("push", "origin", "feature", success=False))
            git("push", "origin", "--delete", "feature")
            self.assertEqual(git("ls-remote", "origin", "refs/heads/feature", "refs/heads/markers"), "")


if __name__ == "__main__":
    unittest.main()
