"""발행 스크립트와 글 front matter 점검.

저장소 루트에서 실행합니다:  python -m unittest discover -s .github/scripts
Check 워크플로가 PR마다 같은 명령을 돌립니다.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("SITE_BASE", "https://example.test")

import announce_post as ap  # noqa: E402
import stamp_dates as sd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


class AnnounceTests(unittest.TestCase):
    def test_hashtags_are_cleaned_deduplicated_and_capped(self):
        tags = ap.normalize_hashtags(["#AI", "Agentic AI", "ai", "데이터분석", "a-b", "x", "y", "z"])
        self.assertEqual(tags, ["AI", "AgenticAI", "데이터분석", "ab", "x"])
        self.assertEqual(ap.normalize_hashtags("AI, LLM"), ["AI", "LLM"])
        self.assertEqual(ap.normalize_hashtags(None), [])

    def test_linkedin_commentary_escapes_reserved_characters(self):
        body = ap.linkedin_commentary("요약 (테스트) #1 @me", ["AI"])
        self.assertEqual(body, "요약 \\(테스트\\) \\#1 \\@me\n\n{hashtag|\\#|AI}")
        self.assertEqual(ap.linkedin_commentary("요약", []), "요약")

    def test_post_url_follows_hugo_lowercase_paths(self):
        path = Path("content/blog/AI/My-Post.md")
        self.assertEqual(ap.post_url_for(path, {}), f"{ap.SITE_BASE}/blog/ai/my-post/")
        self.assertEqual(ap.post_url_for(path, {"slug": "Other"}), f"{ap.SITE_BASE}/blog/ai/other/")
        self.assertEqual(ap.post_url_for(path, {"url": "/custom/"}), f"{ap.SITE_BASE}/custom/")


class StampTests(unittest.TestCase):
    def write(self, text: str) -> Path:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        tmp.write(text)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        return Path(tmp.name)

    def test_new_post_gets_date_and_lastmod(self):
        path = self.write('---\ntitle: "글"\nsummary: "요약"\n---\n본문\n')
        self.assertTrue(sd.stamp(path, set_date=True, now="2026-01-02T03:04:05+09:00"))
        text = path.read_text(encoding="utf-8")
        self.assertIn("date: 2026-01-02T03:04:05+09:00", text)
        self.assertIn("lastmod: 2026-01-02T03:04:05+09:00", text)
        self.assertTrue(text.startswith('---\ntitle: "글"\nsummary: "요약"\n'))
        self.assertTrue(text.endswith("---\n본문\n"))

    def test_modified_post_keeps_date(self):
        path = self.write("---\ntitle: t\ndate: 2025-01-01\nlastmod: 2025-01-01\n---\n")
        sd.stamp(path, set_date=False, now="2026-01-02T00:00:00+09:00")
        text = path.read_text(encoding="utf-8")
        self.assertIn("date: 2025-01-01\n", text)
        self.assertIn("lastmod: 2026-01-02T00:00:00+09:00", text)


class PostFrontMatterTests(unittest.TestCase):
    """새 글을 올리기 전에 빠뜨리기 쉬운 항목을 잡습니다."""

    def test_every_post_has_title_summary_and_valid_hashtags(self):
        posts = [p for p in (ROOT / "content/blog").rglob("*.md") if p.name != "_index.md"]
        self.assertTrue(posts)
        for path in posts:
            with self.subTest(post=str(path.relative_to(ROOT))):
                fm = ap.parse_front_matter(path)
                self.assertTrue(str(fm.get("title") or "").strip(), "title이 비어 있습니다")
                self.assertTrue(str(fm.get("summary") or "").strip(), "summary가 비어 있습니다 (목록·LinkedIn 본문에 쓰입니다)")
                tags = fm.get("hashtags")
                if tags is not None:
                    self.assertIsInstance(tags, list, 'hashtags는 ["AI", "LLM"] 같은 목록이어야 합니다')
                    self.assertLessEqual(len(tags), ap.MAX_HASHTAGS, f"hashtags는 {ap.MAX_HASHTAGS}개까지 쓰입니다")


if __name__ == "__main__":
    unittest.main()
