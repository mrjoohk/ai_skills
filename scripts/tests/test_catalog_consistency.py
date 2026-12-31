"""The catalog, the README files and the stage documents must agree with skills/pipelines.json. Read-only."""
import json
from pathlib import Path
import re
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "skills/pipelines.json").read_text(encoding="utf-8"))
SKILLS = {name: category for category, names in CATALOG["categories"].items() for name in names}
LISTING_WIDTH = 150  # a runtime with many skills shows only about this much of a description


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def description(name):
    text = read(f"skills/{SKILLS[name]}/{name}/SKILL.md")
    value = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|^---)", text, re.S | re.M).group(1)
    return re.sub(r"\s+", " ", value).strip().strip('"')


def head(text):
    width = 0
    for index, char in enumerate(text):
        width += 2 if unicodedata.east_asian_width(char) in "WF" else 1
        if width > LISTING_WIDTH:
            return text[:index]
    return text


class CatalogConsistencyTests(unittest.TestCase):
    def test_category_counts(self):
        for page, link in (("docs/skill-catalog.md", r"\[{}\]"), ("README.md", r"\[skills/{}/\]")):
            for category, names in CATALOG["categories"].items():
                row = re.search(r"^\| " + link.format(category) + r"\([^)]*\) \|.*\| (\d+) \|$", read(page), re.M)
                self.assertIsNotNone(row, (page, category))
                self.assertEqual(int(row.group(1)), len(names), (page, category))
            self.assertIn(f"**{len(SKILLS)}개**", read(page))

    def test_catalog_descriptions_match_the_skills(self):
        page = read("docs/skill-catalog.md")
        for name in SKILLS:
            self.assertIn(f"/{name}/SKILL.md) | {description(name)} | ", page, name)

    def test_trigger_phrases_survive_a_shortened_listing(self):
        for name in SKILLS:
            text = description(name)
            phrases = re.findall(r'"[^"]+"', text)
            shown = re.findall(r'"[^"]+"', head(text))
            self.assertGreaterEqual(len(shown), min(2, len(phrases)), name)

    def test_starter_bundle_has_every_skill_its_rules_name(self):
        profile = CATALOG["project_template"]
        bundle = {name for category in profile["categories"] for name in CATALOG["categories"][category]}
        bundle |= set(profile["include_skills"])
        named = set(re.findall(r"`([a-z][a-z-]+)`", read("templates/project/GLOBAL_RULES.md"))) & set(SKILLS)
        self.assertIn("resource-lease", named)
        self.assertEqual(named - bundle, set())
        self.assertIn(f"{len(bundle)}개 스킬", read("templates/project/README.md"))

    def test_stage_table_skills_can_be_installed_and_delegated(self):
        steps = read("skills/general/work-cycle/references/steps.md")
        rows = re.findall(r"^\| [^|]+ \| `([a-z-]+)` \| [^|]+ \| ([^|]+) \|$", steps, re.M)
        self.assertGreaterEqual(len(rows), 10)
        used = {name for name, _ in rows} | {x for _, check in rows for x in re.findall(r"`([a-z-]+)`", check)}
        manifest = read("skills/agent_orchestration/agent-orchestration/references/engineering-manifest.md")
        for name in used & set(SKILLS):
            self.assertIn(name, CATALOG["pipelines"]["engineering"]["skills"])
            self.assertIn(f"\nskill: {name}\n", manifest)
        self.assertIn("work-cycle", CATALOG["pipelines"]["engineering"]["skills"])


class FanoutTests(unittest.TestCase):
    MANIFEST = "skills/agent_orchestration/agent-orchestration/references/engineering-manifest.md"

    def test_no_fixed_number_of_workers(self):
        self.assertNotIn("max_parallel", read(self.MANIFEST))

    def test_split_stages_name_who_writes_each_output(self):
        """A file whose name does not change per worker must be written by the main agent."""
        checked = 0
        for section in re.split(r"(?m)^### ", read(self.MANIFEST))[1:]:
            if "strategy: per-" not in section:
                continue
            checked += 1
            name = section.split("\n", 1)[0].strip()
            self.assertEqual(section.count("strategy: per-"), section.count("worker_writes: ["), name)
            self.assertEqual(section.count("strategy: per-"), section.count("main_writes: ["), name)
            workers = " ".join(re.findall(r"worker_writes: \[(.*?)\]", section))
            main = " ".join(re.findall(r"main_writes: \[(.*?)\]", section))
            for path in re.findall(r"- path: (\S+)", section.split("outputs:", 1)[1].split("human_in_loop:", 1)[0]):
                per_worker = re.search(r"<(?!timestamp>)[^>]+>", path)
                self.assertIn(path, workers if per_worker else main, name + ": " + path)
        self.assertEqual(checked, 6)


if __name__ == "__main__":
    unittest.main()
