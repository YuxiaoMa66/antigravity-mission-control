import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from antigravity_mission_control import __version__
from antigravity_mission_control import common


ROOT = Path(__file__).resolve().parents[1]


class ReleaseIntegrityTests(unittest.TestCase):
    def test_versions_are_synchronized(self):
        package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        npm_cli = (ROOT / "npm" / "cli.mjs").read_text(encoding="utf-8")
        self.assertEqual(common.VERSION, "1.1.0")
        self.assertEqual(__version__, common.VERSION)
        self.assertIn('version = "1.1.0"', pyproject)
        self.assertEqual(package["version"], "1.1.0")
        self.assertIn("const VERSION = '1.1.0'", npm_cli)
        self.assertIn("const PYTHON_VERSION = '1.1.0'", npm_cli)
        # npm renders README images from the repository, so the tarball carries no assets.
        self.assertNotIn("assets/", package["files"])
        self.assertIn('skill_bundle/**/__pycache__/*', pyproject)

    def test_skill_sources_are_host_neutral(self):
        # Only host-notes.md may name a specific host.
        for path in [ROOT / "SKILL.md", *sorted((ROOT / "references").glob("*.md"))]:
            if path.name == "host-notes.md":
                continue
            with self.subTest(path=path.name):
                self.assertNotIn("Codex", path.read_text(encoding="utf-8").replace("Codex or Claude Code", ""))

    def test_bilingual_document_pairs_exist(self):
        pairs = (
            ("README.md", "README.zh-CN.md"),
            ("docs/INSTALL.md", "docs/INSTALL.zh-CN.md"),
            ("docs/REFERENCE.md", "docs/REFERENCE.zh-CN.md"),
            ("docs/RELEASING.md", "docs/RELEASING.zh-CN.md"),
            ("docs/releases/v0.1.0a1.md", "docs/releases/v0.1.0a1.zh-CN.md"),
            ("docs/releases/v0.1.0a2.md", "docs/releases/v0.1.0a2.zh-CN.md"),
            ("docs/releases/v0.1.0a3.md", "docs/releases/v0.1.0a3.zh-CN.md"),
            ("docs/releases/v0.1.0a4.md", "docs/releases/v0.1.0a4.zh-CN.md"),
            ("docs/releases/v0.2.0.md", "docs/releases/v0.2.0.zh-CN.md"),
            ("docs/releases/v0.3.0.md", "docs/releases/v0.3.0.zh-CN.md"),
            ("docs/releases/v0.3.1.md", "docs/releases/v0.3.1.zh-CN.md"),
            ("docs/releases/v0.4.0.md", "docs/releases/v0.4.0.zh-CN.md"),
            ("docs/releases/v0.4.1.md", "docs/releases/v0.4.1.zh-CN.md"),
            ("docs/releases/v0.4.2rc1.md", "docs/releases/v0.4.2rc1.zh-CN.md"),
            ("docs/releases/v0.4.2rc2.md", "docs/releases/v0.4.2rc2.zh-CN.md"),
            ("docs/releases/v0.4.2rc3.md", "docs/releases/v0.4.2rc3.zh-CN.md"),
            ("docs/releases/v0.5.0.md", "docs/releases/v0.5.0.zh-CN.md"),
            ("docs/releases/v0.6.0.md", "docs/releases/v0.6.0.zh-CN.md"),
            ("docs/releases/v0.6.1.md", "docs/releases/v0.6.1.zh-CN.md"),
            ("docs/releases/v0.7.0rc1.md", "docs/releases/v0.7.0rc1.zh-CN.md"),
            ("docs/releases/v0.7.0.md", "docs/releases/v0.7.0.zh-CN.md"),
            ("docs/releases/v0.8.0rc1.md", "docs/releases/v0.8.0rc1.zh-CN.md"),
            ("docs/releases/v0.9.0.md", "docs/releases/v0.9.0.zh-CN.md"),
            ("docs/releases/v1.0.0.md", "docs/releases/v1.0.0.zh-CN.md"),
            ("docs/releases/v1.0.1.md", "docs/releases/v1.0.1.zh-CN.md"),
            ("docs/releases/v1.1.0.md", "docs/releases/v1.1.0.zh-CN.md"),
        )
        for english, chinese in pairs:
            with self.subTest(english=english):
                self.assertTrue((ROOT / english).is_file())
                self.assertTrue((ROOT / chinese).is_file())

    def test_embedded_skill_matches_canonical_sources(self):
        bundle = ROOT / "antigravity_mission_control" / "skill_bundle"
        paths = [ROOT / "SKILL.md", ROOT / "scripts" / "agy_delegate.py"]
        for directory in ("agents", "policies", "references"):
            paths.extend(path for path in (ROOT / directory).rglob("*") if path.is_file())
        for source in paths:
            relative = source.relative_to(ROOT)
            target = bundle / relative
            with self.subTest(path=str(relative)):
                self.assertTrue(target.is_file())
                self.assertEqual(source.read_bytes(), target.read_bytes())

    def test_local_markdown_links_resolve(self):
        markdown_files = [path for path in ROOT.rglob("*.md") if not {".git", "build", "node_modules"} & set(path.parts)]
        for document in markdown_files:
            text = document.read_text(encoding="utf-8")
            for raw_target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
                target = raw_target.strip().strip("<>").split("#", 1)[0]
                if not target or "://" in target or target.startswith("mailto:"):
                    continue
                resolved = (document.parent / target).resolve()
                with self.subTest(document=str(document.relative_to(ROOT)), target=target):
                    self.assertTrue(resolved.exists(), f"Broken local link: {document} -> {target}")

    def test_svg_assets_are_well_formed(self):
        for asset in (ROOT / "assets").rglob("*.svg"):
            with self.subTest(asset=str(asset.relative_to(ROOT))):
                root = ET.parse(asset).getroot()
                self.assertTrue(root.tag.endswith("svg"))

    def test_interface_assets_match_renderer(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "render_interface_assets.py"), "--check"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_benchmark_charts_match_the_published_data(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "render_benchmark_charts.py"), "--check"],
                                cwd=ROOT, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for chart in ("v1.1.0-lean-mode", "v1.0.1-lean-results"):
            self.assertIn(f"assets/charts/{chart}.svg", (ROOT / "README.md").read_text(encoding="utf-8"))
            self.assertIn(f"assets/charts/{chart}.zh-CN.svg", (ROOT / "README.zh-CN.md").read_text(encoding="utf-8"))

    def test_bilingual_readmes_show_every_interface_asset(self):
        assets = sorted(path.name for path in (ROOT / "assets" / "interfaces").glob("*.svg"))
        self.assertEqual(len(assets), 8)
        for readme_name in ("README.md", "README.zh-CN.md"):
            text = (ROOT / readme_name).read_text(encoding="utf-8")
            for asset in assets:
                with self.subTest(readme=readme_name, asset=asset):
                    self.assertIn(f'assets/interfaces/{asset}', text)

    def test_current_release_assets_and_install_refs(self):
        self.assertTrue((ROOT / "assets" / "release-v1.1.0.svg").is_file())
        for document_name in (
            "README.md",
            "README.zh-CN.md",
            "docs/RELEASING.md",
            "docs/RELEASING.zh-CN.md",
            "docs/releases/v1.1.0.md",
            "docs/releases/v1.1.0.zh-CN.md",
        ):
            text = (ROOT / document_name).read_text(encoding="utf-8")
            with self.subTest(document=document_name):
                self.assertIn("v1.1.0", text)
                self.assertNotIn("v0.2.0", text)
        for readme_name in ("README.md", "README.zh-CN.md"):
            text = (ROOT / readme_name).read_text(encoding="utf-8")
            self.assertIn("assets/release-v1.1.0.svg", text)
            self.assertNotIn("release-v0.2.0.png", text)


if __name__ == "__main__":
    unittest.main()
