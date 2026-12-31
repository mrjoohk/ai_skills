"""cycle_check on throwaway repositories; no network, no user git config."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cycle_check as check  # noqa: E402

# Assembled at run time so that this file does not trip the scanner itself.
TOKEN = "ghp" + "_" + "a1B2" * 10


class CycleCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, name="a.txt", text="one\n"):
        self.write(name, text)
        self.git("add", name)
        self.git("commit", "-q", "-m", "c")

    def add_upstream(self):
        subprocess.run(["git", "init", "-q", "--bare", str(self.base / "remote.git")], check=True, capture_output=True)
        self.git("remote", "add", "origin", str(self.base / "remote.git"))
        self.git("push", "-q", "-u", "origin", "main")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = check.main(["--project-root", str(self.repo), *args])
        return code, out.getvalue() + err.getvalue()

    def test_clean_repository_passes(self):
        self.commit()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARN", out)

    def test_repository_without_commits_is_scanned(self):
        self.write("a.txt", TOKEN)
        self.assertEqual(self.run_main()[0], 1)
        self.git("add", "a.txt")
        self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(self.run_main("--staged")[0], 1)

    def test_secret_is_located_but_never_printed(self):
        self.commit()
        self.write("a.txt", "one\ntwo\nkey " + TOKEN + "\n")
        self.write("한글 새파일.md", TOKEN)
        for args in ((), ("--json",)):
            code, out = self.run_main(*args)
            self.assertEqual(code, 1)
            self.assertIn("한글 새파일.md", out)
            self.assertNotIn(TOKEN, out)
        found = check.inspect(self.repo)["secrets"]
        self.assertIn({"file": "a.txt", "line": 3, "kind": "GitHub token"}, found)

    def test_removed_secret_and_placeholders_are_not_findings(self):
        self.commit("a.txt", "x " + TOKEN + "\n")
        self.write("a.txt", 'password = "<your-password-here>"\ntoken = os.environ["API_TOKEN"]\n')
        self.write(".env.example", "KEY=\n")
        self.assertEqual(check.inspect(self.repo)["secrets"], [])

    def test_added_line_that_looks_like_a_diff_header_keeps_the_path(self):
        self.commit()
        self.write("a.txt", "one\n++ b/other.txt\n" + TOKEN + "\n")
        self.assertEqual(check.inspect(self.repo)["secrets"], [{"file": "a.txt", "line": 3, "kind": "GitHub token"}])

    def test_staged_ignores_what_will_not_be_committed(self):
        self.commit()
        self.write("a.txt", "fine\n")
        self.git("add", "a.txt")
        self.write("other.txt", TOKEN)
        self.assertEqual(self.run_main("--staged")[0], 0)
        self.write("a.txt", "fine\n" + TOKEN)
        self.git("add", "a.txt")
        self.assertEqual(self.run_main("--staged")[0], 1)

    def test_paths_checks_what_a_path_commit_records(self):
        self.commit()
        self.commit("sub/b.txt", "one\n")
        self.write("a.txt", TOKEN)                      # changed, not staged
        code, out = self.run_main("--staged")
        self.assertEqual(code, 0)
        self.assertIn("UNSTAGED", out)                  # the staged check says what it did not see
        self.assertEqual(self.run_main("--paths", "a.txt")[0], 1)
        self.write("sub/b.txt", "two\n")
        self.assertEqual(self.run_main("--paths", "sub/b.txt")[0], 0)
        self.git("add", "a.txt")
        self.write("a.txt", "clean\n")                  # the folder wins over the index
        self.assertEqual(self.run_main("--paths", "a.txt")[0], 0)

    def test_paths_are_relative_to_the_given_folder(self):
        self.commit("sub/b.txt", "one\n")
        self.write("sub/b.txt", TOKEN)
        self.write("sub/new.txt", TOKEN)
        result = check.inspect(self.repo / "sub", "paths", paths=["b.txt", "new.txt"])
        self.assertEqual({x["file"] for x in result["secrets"]}, {"sub/b.txt", "sub/new.txt"})
        self.assertIn("NOT ADDED", result["warnings"][0])

    def test_paths_without_a_change_is_an_error_not_a_pass(self):
        self.commit()
        self.assertEqual(self.run_main("--paths", "a.txt")[0], 2)
        self.assertEqual(self.run_main("--paths", "typo.txt")[0], 2)

    def test_edit_after_add_is_seen_before_the_first_commit(self):
        self.write("a.txt", "fine\n")
        self.git("add", "a.txt")
        self.write("a.txt", TOKEN)
        self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(self.run_main("--paths", "a.txt")[0], 1)

    def test_unquoted_credential_in_settings_files_only(self):
        value = "abcdEFGH" + "1234567890"
        for name, text in (("a.ini", "API_KEY=" + value), ("b.yaml", "db:\n  password: " + value + "  # note"),
                           ("c.sh", "export MY_TOKEN=" + value), (".env.example", "SECRET=" + value)):
            self.assertEqual([x["kind"] for x in check.scan_text(name, text)], ["unquoted credential"], name)
        for name, text in (("a.py", "token = get_token_v2()"), ("a.py", "api_key = " + value),
                           ("b.yaml", "token: ${{ secrets.DEPLOY_TOKEN_2 }}"), ("b.yaml", "max_tokens: 123456789012"),
                           ("c.toml", "token_file = " + value), ("d.ini", "password=<your-password-1>"),
                           ("d.ini", "password=\nother1=" + value)):
            self.assertEqual(check.scan_text(name, text), [], text)

    def test_unpushed_finds_a_secret_that_a_later_commit_removed(self):
        self.commit()
        self.add_upstream()
        self.assertEqual(self.run_main("--unpushed")[0], 0)
        self.commit("a.txt", TOKEN)
        self.commit("a.txt", "clean\n")
        result = check.inspect(self.repo, "unpushed")
        self.assertEqual(result["ahead"], 2)
        self.assertEqual([x["kind"] for x in result["secrets"]], ["GitHub token"])

    def test_unpushed_without_upstream_is_an_error_not_a_pass(self):
        self.commit()
        self.assertEqual(self.run_main("--unpushed")[0], 2)

    def test_credential_file_name(self):
        self.commit()
        self.write(".env", "A=1\n")
        self.assertEqual(self.run_main()[0], 1)

    def test_behind_upstream_and_merge_in_progress_block(self):
        self.commit()
        self.commit("a.txt", "two\n")
        self.add_upstream()
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertIn("BEHIND", " ".join(check.inspect(self.repo)["blockers"]))
        (self.repo / ".git/MERGE_HEAD").write_text("x")
        self.assertIn("MERGE_HEAD", " ".join(check.inspect(self.repo)["blockers"]))

    def test_backlog_by_age_and_count_warns_without_blocking(self):
        self.commit()
        later = time.time() + 5 * 86400
        self.assertEqual(check.inspect(self.repo, now=later)["warnings"], [])
        self.write("b.txt", "x")
        self.assertEqual(check.inspect(self.repo)["warnings"], [])
        self.assertIn("BACKLOG", check.inspect(self.repo, now=later)["warnings"][0])
        for index in range(check.BACKLOG_FILES):
            self.write(f"many/{index}.txt", "x")
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("BACKLOG", out)

    def test_large_file_and_long_handoff(self):
        self.commit()
        self.write("big.bin", "x" * 2000)
        self.write("rd/HANDOFF.md", "x" * (check.HANDOFF_BYTES + 1))
        with mock.patch.object(check, "LARGE_BYTES", 1000):
            result = check.inspect(self.repo)
        self.assertIn("big.bin", [x["file"] for x in result["large"]])
        self.assertIn("HANDOFF", result["warnings"][0])

    def test_large_rule_file_warns_without_blocking(self):
        self.commit("PROJECT_RULES.md", "x" * check.RULES_BYTES)
        self.assertEqual(check.inspect(self.repo)["warnings"], [])
        self.commit("PROJECT_RULES.md", "x" * (check.RULES_BYTES + 1))
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("RULES: PROJECT_RULES.md", out)

    def test_files_staged_by_another_session_are_shown(self):
        self.commit()
        self.write("theirs.txt", "x")
        self.git("add", "theirs.txt")
        self.write("mine.txt", "y")
        for args in ((), ("--staged",)):
            out = self.run_main(*args)[1]
            self.assertIn("staged theirs.txt", out)
            self.assertNotIn("mine.txt", out)
        # The commit form the skill recommends leaves their file staged and out of the commit.
        self.git("add", "--", "mine.txt")
        self.git("commit", "-q", "-m", "mine", "--", "mine.txt")
        self.assertEqual(check.inspect(self.repo)["staged"], ["theirs.txt"])

    def test_not_a_repository(self):
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.base)}):
            self.assertEqual(check.main(["--project-root", str(self.base)]), 2)


if __name__ == "__main__":
    unittest.main()
