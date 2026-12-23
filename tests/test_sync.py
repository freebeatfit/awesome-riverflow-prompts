import contextlib
import io
import json
import re
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import build_readme, sync

PROMPT = "Editorial product photograph of a cobalt enamel camping mug on a limestone block in soft north window light, with crisp material texture and gentle shadow rolloff."
EDIT_PROMPT = "Edit @Image1. Change only the mug glaze from cobalt blue to warm terracotta while keeping the handle, tabletop, window light, and background completely unchanged."
PHOTO_URL = "https://pbs.twimg.com/media/RiverflowExample42.jpg"


def x_candidate(post_id="42", title="Ceramicist Studio Portrait", category="Editorial & Portraits", mode="text-to-image", ref_count=0):
    return sync.Candidate(entry_id=f"x-{post_id}", post_url=f"https://x.com/Artist/status/{post_id}", creator="Artist", title=title, category=category, prompt=PROMPT, mode=mode, ref_count=ref_count, source_type="published", aspect_ratio="4:5", model_version="2.7 Pro")


def verified(creator="Artist"):
    return {"status": "found", "creator": creator, "language": "en", "prompt": "", "likes": 19, "photos": [{"url": PHOTO_URL, "width": 1200, "height": 1500}]}


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def run_sync(self, *sources):
        return sync.sync(self.root, [(url, lambda rows: rows) for url in sources])

    def entries(self):
        return json.loads((self.root / "data/prompts.json").read_bytes())

    @patch.object(sync, "download_preview", return_value=b"\xff\xd8preview\xff\xd9")
    @patch.object(sync, "verify_post", return_value=verified())
    @patch.object(sync, "read_json")
    def test_dedupes_posts_and_skips_failed_source(self, read, verify, download):
        read.side_effect = [OSError("unavailable"), [x_candidate(), x_candidate(title="Alternate title")]]
        self.assertEqual(self.run_sync("unavailable-url", "working-url"), 0)
        verify.assert_called_once_with("42")
        download.assert_called_once_with(PHOTO_URL)
        self.assertEqual([entry["id"] for entry in self.entries()], ["x-42"])
        self.assertEqual(self.entries()[0]["model_version"], "2.7 Pro")
        self.assertEqual((self.root / "data/prompts/x-42.txt").read_text(), PROMPT)

    @patch.object(sync, "download_preview")
    @patch.object(sync, "verify_post")
    def test_local_jsonl_ingests_published_and_original_without_network(self, verify, download):
        (self.root / "data").mkdir(parents=True)
        (self.root / "previews").mkdir(parents=True)
        (self.root / "previews/fal-example-1.jpg").write_bytes(b"\xff\xd8local\xff\xd9")
        rows = [{"id": "fal-example-1", "title": "Armchair", "creator": "Sourceful", "post_url": "https://openrouter.ai/sourceful/riverflow-v2.7-pro", "prompt": EDIT_PROMPT, "category": "precise-edits", "mode": "edit", "ref_count": 1, "model_version": "2.7 Pro", "source_type": "published", "aspect_ratio": "1:1", "request": {"prompt": EDIT_PROMPT}, "output_assets": [{"url": "https://example.com/out.webp"}], "input_assets": [{"url": "https://example.com/in.webp"}]}, {"id": "fb-orig-sample", "title": "Starter", "creator": "Freebeat", "post_url": "", "prompt": PROMPT, "category": "editorial-portraits", "mode": "text-to-image", "ref_count": 0, "model_version": "2.7 Pro", "source_type": "original", "aspect_ratio": "4:5"}]
        (self.root / "data/prompts.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        self.assertEqual(sync.sync(self.root), 0)
        verify.assert_not_called()
        download.assert_not_called()
        by_id = {e["id"]: e for e in self.entries()}
        self.assertEqual(by_id["fal-example-1"]["model_version"], "2.7 Pro")
        self.assertEqual(by_id["fal-example-1"]["request"]["prompt"], EDIT_PROMPT)
        self.assertEqual(by_id["fb-orig-sample"]["source_type"], "original")

    @patch.object(sync, "read_json", side_effect=OSError("unavailable"))
    def test_all_sources_failing_keeps_files_untouched(self, read):
        path = self.root / "data/prompts.json"
        path.parent.mkdir()
        path.write_text("[]\n")
        original = path.read_bytes(), path.stat().st_mtime_ns
        self.assertEqual(self.run_sync("unavailable-url"), 1)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)

    def test_prompt_with_web_link_is_rejected(self):
        candidate = sync.Candidate(entry_id="x-42", post_url="https://x.com/Artist/status/42", creator="Artist", title="Portrait", category="Editorial & Portraits", prompt=PROMPT + " Visit https://example.com")
        self.assertEqual(sync.choose_entry("x-42", [candidate], verified(), {}, "2026-12-23"), ("prompt contains web link", None))

    def test_mode_and_reference_normalization(self):
        self.assertEqual(sync.normalize_mode_and_refs("text-to-image", 0, PROMPT), ("text-to-image", 0))
        self.assertEqual(sync.normalize_mode_and_refs("edit", 1, EDIT_PROMPT), ("edit", 1))
        self.assertEqual(sync.normalize_mode_and_refs("", 0, "Place @Image1 inside @Image2 and match @Image3 light"), ("edit", 3))
        self.assertEqual(sync.normalize_mode_and_refs("edit", 15, EDIT_PROMPT), ("edit", 10))

    def test_readme_render_includes_current_urls_versions_and_badges(self):
        published = sync.choose_entry("riverflow-27-0", [sync.Candidate(entry_id="riverflow-27-0", post_url="https://openrouter.ai/sourceful/riverflow-v2.7-pro", creator="Sourceful", title="Storefront", category="typography-layouts", prompt=PROMPT, model_version="2.7 Pro", source_type="published")], None, {}, "2026-12-23", local_preview=True)[1]
        original = sync.choose_entry("fb-orig-1", [sync.Candidate(entry_id="fb-orig-1", post_url="", creator="Freebeat", title="Starter", category="product-branding", prompt=PROMPT, model_version="2.7 Pro", source_type="original")], None, {}, "2026-12-23", local_preview=True)[1]
        pages = build_readme.render_all([published, original])
        self.assertEqual(len(pages), 8)
        for path, readme in pages.items():
            urls = [unescape(u) for u in re.findall(r"https://freebeat\.ai/[^\s\")]+", readme)]
            self.assertTrue(urls and all(u.startswith(build_readme.PAGE_URL) for u in urls))
            self.assertIn(build_readme.SISTER_REPO, readme)
            self.assertIn("Riverflow 2.7 Pro", readme)
            self.assertIn("Freebeat original", readme)
            self.assertEqual(sum(line.startswith("| **") for line in readme.splitlines()), 5)

    def test_repo_counts_prompt_files_and_preview_limits(self):
        entries = json.loads((sync.ROOT / "data/prompts.json").read_text())
        published = [e for e in entries if e["source_type"] == "published"]
        originals = [e for e in entries if e["source_type"] == "original"]
        self.assertEqual(len(published), 11)
        self.assertEqual(len(originals), 30)
        self.assertEqual({e["model_version"] for e in published}, {"2.7 Pro", "2.6 Pro", "2.5 Pro"})
        for entry in entries:
            prompt_path = sync.ROOT / "data/prompts" / f"{entry['id']}.txt"
            self.assertEqual(prompt_path.read_text(encoding="utf-8"), entry["prompt"])
            if entry["source_type"] == "published":
                preview = sync.ROOT / entry["preview"]
                self.assertTrue(preview.exists())
                self.assertLess(preview.stat().st_size, 500_000)
                self.assertEqual(entry["request"]["prompt"], entry["prompt"])
            else:
                self.assertEqual(entry["preview"], "")

    def test_generated_readmes_are_current_and_have_all_preview_files(self):
        with patch("sys.argv", ["build_readme.py"]):
            self.assertEqual(build_readme.main(), 0)
        for path in [sync.ROOT / "README.md", *[sync.ROOT / f"README.{lang}.md" for lang in ("zh-CN", "ja", "ko", "pt", "es", "fr", "de")]]:
            readme = path.read_text(encoding="utf-8")
            for img_path in re.findall(r'<img src="([^"]+)"', readme):
                self.assertTrue((sync.ROOT / img_path).exists(), img_path)


if __name__ == "__main__":
    unittest.main()
