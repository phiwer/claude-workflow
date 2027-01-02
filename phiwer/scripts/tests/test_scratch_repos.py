"""The git repositories that the tests make run no background maintenance: it changes files in `.git` while a test
compares them. `fixtures/gitconfig` turns it off, as the global git config of every such repository."""
import glob
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GITCONFIG = os.path.join(HERE, "fixtures", "gitconfig")


class ScratchRepoTests(unittest.TestCase):

    def trace_of_commit(self, config):
        """What git starts for a commit in a new repository with this global config."""
        with tempfile.TemporaryDirectory(prefix="scratch-repo-test-") as repo:
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update({"GIT_CONFIG_GLOBAL": config, "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
            subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
            return subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "x"], cwd=repo,
                                  env=dict(env, GIT_TRACE="1"), check=True, stderr=subprocess.PIPE).stderr.decode()

    def test_a_commit_starts_no_maintenance(self):
        background = re.compile(r"\b(maintenance run|gc --auto)\b")
        # Without the config it does. If this fails, git has changed, and the next line proves nothing.
        self.assertRegex(self.trace_of_commit(os.devnull), background)
        self.assertNotRegex(self.trace_of_commit(GITCONFIG), background)

    def test_every_test_file_with_a_repository_uses_the_config(self):
        users = []
        for path in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            if path == os.path.abspath(__file__) or '"init"' not in text:
                continue
            users.append(path)
            with self.subTest(os.path.basename(path)):
                self.assertRegex(text, r'GIT_CONFIG_GLOBAL(": |=)GITCONFIG\b')
                self.assertNotRegex(text, r'GIT_CONFIG_GLOBAL(": |=)os\.devnull')
        self.assertTrue(users)


if __name__ == "__main__":
    unittest.main()
