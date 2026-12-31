import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import progress  # noqa: E402

CHECKLIST = """# 로드맵
| 순위 | 단계 | 완료/전체 |
| --- | --- | --- |
| 1 | 준비 | 0/2 |
| 2 | 학습 [설계](x.md) | 0/9 |

### 1. 준비 — 끝
- [x] a
- [X] b
### 2. 학습
- [x] c
- [ ] d (차단: 자료 없음)
- [ ] e
```
- [ ] 예시는 세지 않는다
```
## 메모
- [ ] 단계 밖이라 세지 않는다
"""
WEIGHTED = """| 항목 | 내용 | 가중 | 진척 | 근거 |
|---|---|---|---|---|
| B00 | x \\| y | 1 | 100 | - |
| B01 | y | 3 | 50 | 시험 12/20 |

| 진척 | 기준 |
|---|---|
| 25 | 설계만 |
"""


class Progress(unittest.TestCase):
    def run_on(self, text, *args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "r.md"
            path.write_bytes(text.encode("utf-8"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = progress.main([str(path), *args])
            return code, out.getvalue(), path.read_bytes().decode("utf-8")

    def test_checklist(self):
        code, out, after = self.run_on(CHECKLIST, "--open")
        self.assertEqual((code, after), (0, CHECKLIST))
        self.assertIn("[████████████░░░░░░░░]  60%  3/5  (차단 1)", out)
        self.assertIn("2/2  완료", out)
        self.assertIn("1/3  진행 중, 차단 1", out)
        self.assertIn("    - e", out)

    def test_weighted(self):
        code, out, _ = self.run_on(WEIGHTED)
        self.assertEqual(code, 0)
        self.assertIn(" 62%" if progress.percent(.625) == 62 else " 63%", out)
        self.assertIn("항목 2", out)

    def test_nearly_done_is_not_shown_as_done(self):
        self.assertTrue(progress.bar(0.999).endswith(" 99%"))
        self.assertIn("░", progress.bar(0.999))
        self.assertTrue(progress.bar(1.0).startswith("[" + "█" * 20))
        self.assertEqual(progress.percent(0.001), 1)

    def test_table_update_changes_only_the_counts(self):
        for text in (CHECKLIST, CHECKLIST.replace("\n", "\r\n")):
            _, _, after = self.run_on(text, "--update-table")
            self.assertEqual(after, text.replace("| 0/2 |", "| 2/2 |").replace("| 0/9 |", "| 1/3 |"))

    def test_long_names_are_shortened(self):
        name = progress.short("가" * 60)
        self.assertLessEqual(progress.width_of([name]) - 2, 48)
        self.assertTrue(name.endswith("…"))
        self.assertEqual(progress.short("짧은 이름"), "짧은 이름")

    def test_file_without_a_known_layout(self):
        self.assertEqual(self.run_on("# 메모\n- [ ] x\n")[0], 2)


if __name__ == "__main__":
    unittest.main()
