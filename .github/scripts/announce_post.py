"""Announce newly published blog posts on LinkedIn.

GitHub Actions의 Publish 워크플로가 배포를 마친 뒤 실행합니다.

게시 경로(먼저 가능한 것을 씁니다)
1. LinkedIn 공식 API (Share on LinkedIn, w_member_social 권한, 무료)
   - LINKEDIN_ACCESS_TOKEN, LINKEDIN_PERSON_URN(선택) 필요
   - 글의 링크 미리보기 이미지(og:image)를 썸네일로 올린 링크 카드 게시물을 만듭니다.
2. upload-post (예비 경로, LinkedIn에만 게시)
   - UPLOAD_POST_API_KEY, UPLOAD_POST_USER 필요

X(트위터)는 URL이 들어간 게시물이 유료라 게시하지 않습니다.

front matter 옵션
- share_text: LinkedIn 본문으로 쓸 문장 (없으면 summary)
- hashtags: 본문 아래 붙일 해시태그 목록. 글에 없으면 주제(_index.md)의 hashtags를 씁니다.
- linkedin: false  → 이 글은 게시하지 않음

환경 변수
- ANNOUNCE_FILES: 게시할 markdown 경로 목록(줄바꿈 구분)
- DRY_RUN=1: 실제 요청 없이 보낼 내용만 출력
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import yaml

SITE_BASE = (os.environ.get("SITE_BASE") or "https://2rebcat.github.io").rstrip("/")
BLOG_PREFIX = "content/blog/"
INDEX_NAME = "_index.md"
LINKEDIN_API = "https://api.linkedin.com"
LINKEDIN_VERSION = (os.environ.get("LINKEDIN_VERSION") or "202611").strip()
USER_AGENT = "2rebcat-blog-publisher/1.0 (+https://github.com/2REBCat/2rebcat.github.io)"
DRY_RUN = (os.environ.get("DRY_RUN") or "").strip() not in ("", "0", "false")

# LinkedIn "little text format"에서 의미가 있는 문자는 백슬래시로 이스케이프해야
# 본문이 잘리거나 서식으로 해석되지 않습니다.
LITTLE_TEXT_RESERVED = set("\\|{}@[]()<>#*_~")
MAX_HASHTAGS = 5


class ApiError(RuntimeError):
    def __init__(self, status: int, body: str, url: str):
        super().__init__(f"HTTP {status} from {url}: {body[:500]}")
        self.status = status
        self.body = body


def log(message: str) -> None:
    print(message, flush=True)


# ---------- 글 정보 ----------

def parse_front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{path}: front matter가 없습니다")
    _, fm, _ = text.split("---", 2)
    return yaml.safe_load(fm) or {}


def post_url_for(path: Path, fm: dict) -> str:
    """Hugo 규칙대로 글 주소를 만듭니다. Hugo는 경로를 소문자로 바꿉니다."""
    if fm.get("url"):
        return SITE_BASE + "/" + str(fm["url"]).strip("/") + "/"
    rel = path.relative_to("content")
    parts = [p.lower() for p in rel.parent.parts]
    slug = str(fm.get("slug") or rel.stem).lower()
    return f"{SITE_BASE}/{'/'.join(parts)}/{slug}/"


class MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = dict(attrs)
        key = a.get("property") or a.get("name")
        if key and "content" in a and key not in self.meta:
            self.meta[key] = a["content"] or ""


def http_get(url: str, timeout: int = 30) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def wait_until_live(url: str, attempts: int = 20, delay: int = 15) -> dict:
    """배포 직후 CDN 반영을 기다리며 글 페이지의 메타 정보를 읽습니다."""
    for i in range(1, attempts + 1):
        try:
            status, body = http_get(url)
        except Exception as e:  # 네트워크 일시 오류
            status, body = 0, str(e).encode()
        if status == 200:
            parser = MetaParser()
            parser.feed(body.decode("utf-8", "replace"))
            if parser.meta.get("og:title"):
                return parser.meta
        log(f"  아직 게시 전({status}), {delay}초 뒤 다시 확인 ({i}/{attempts})")
        time.sleep(delay)
    raise RuntimeError(f"{url} 페이지가 배포되지 않았습니다")


# ---------- LinkedIn 공식 API ----------

def escape_little_text(text: str) -> str:
    return "".join("\\" + ch if ch in LITTLE_TEXT_RESERVED else ch for ch in text)


def normalize_hashtags(*sources) -> list[str]:
    """'#AI', 'Agentic AI' 같은 값을 'AI', 'AgenticAI'로 맞추고 중복을 뺍니다."""
    tags: list[str] = []
    for source in sources:
        if isinstance(source, str):
            source = source.replace(",", " ").split()
        for raw in source or []:
            tag = re.sub(r"[^\w]", "", str(raw), flags=re.UNICODE)
            if tag and tag.lower() not in {t.lower() for t in tags}:
                tags.append(tag)
    return tags[:MAX_HASHTAGS]


def linkedin_commentary(text: str, hashtags: list[str]) -> str:
    body = escape_little_text(text)
    if hashtags:
        body += "\n\n" + " ".join("{hashtag|\\#|%s}" % tag for tag in hashtags)
    return body


def plain_commentary(text: str, hashtags: list[str]) -> str:
    return text + ("\n\n" + " ".join("#" + tag for tag in hashtags) if hashtags else "")


class LinkedIn:
    def __init__(self, token: str, person_urn: str | None):
        self.token = token
        self.author = self._normalize_urn(person_urn) if person_urn else self._lookup_author()

    @staticmethod
    def _normalize_urn(value: str) -> str:
        value = value.strip()
        return value if value.startswith("urn:li:person:") else f"urn:li:person:{value}"

    def _request(self, method: str, url: str, body: dict | bytes | None = None,
                 rest: bool = True, extra_headers: dict | None = None) -> tuple[int, dict, bytes]:
        headers = {"Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT}
        if rest:
            headers["LinkedIn-Version"] = LINKEDIN_VERSION
            headers["X-Restli-Protocol-Version"] = "2.0.0"
        data = None
        if isinstance(body, dict):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif isinstance(body, bytes):
            data = body
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as e:
            raise ApiError(e.code, e.read().decode("utf-8", "replace"), url) from None

    def _lookup_author(self) -> str:
        """토큰에 openid·profile 권한이 있으면 회원 ID를 직접 조회합니다."""
        try:
            _, _, raw = self._request("GET", f"{LINKEDIN_API}/v2/userinfo", rest=False)
        except ApiError as e:
            raise RuntimeError(
                "LinkedIn 회원 ID를 알 수 없습니다. LINKEDIN_PERSON_URN 시크릿을 넣거나, "
                "토큰 발급 때 openid·profile 권한도 함께 선택하세요. " + str(e)
            ) from None
        sub = json.loads(raw).get("sub")
        if not sub:
            raise RuntimeError("userinfo 응답에 sub가 없습니다")
        return self._normalize_urn(sub)

    def upload_image(self, image_bytes: bytes) -> str:
        _, _, raw = self._request(
            "POST", f"{LINKEDIN_API}/rest/images?action=initializeUpload",
            {"initializeUploadRequest": {"owner": self.author}},
        )
        value = json.loads(raw)["value"]
        self._request("PUT", value["uploadUrl"], image_bytes, rest=False,
                      extra_headers={"Content-Type": "application/octet-stream"})
        return value["image"]

    def create_article_post(self, commentary: str, hashtags: list[str], url: str, title: str,
                            description: str, thumbnail: str | None) -> str:
        article = {"source": url, "title": title[:400]}
        if description:
            article["description"] = description[:4000]
        if thumbnail:
            article["thumbnail"] = thumbnail
        body = {
            "author": self.author,
            "commentary": linkedin_commentary(commentary, hashtags),
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "content": {"article": article},
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }
        _, headers, _ = self._request("POST", f"{LINKEDIN_API}/rest/posts", body)
        return headers.get("x-restli-id") or headers.get("X-RestLi-Id") or "(id 없음)"


def announce_linkedin(client: LinkedIn, post: dict) -> None:
    thumbnail = None
    image_url = post["meta"].get("og:image")
    if image_url:
        try:
            status, image = http_get(image_url)
            if status != 200:
                raise RuntimeError(f"이미지 다운로드 실패 HTTP {status}")
            thumbnail = client.upload_image(image)
            log(f"  썸네일 업로드: {thumbnail}")
            time.sleep(5)  # 업로드된 이미지 처리 시간
        except Exception as e:
            log(f"  썸네일 없이 진행합니다: {e}")
            thumbnail = None

    attempts = [thumbnail, thumbnail, None] if thumbnail else [None]
    last_error: Exception | None = None
    for i, thumb in enumerate(attempts):
        try:
            post_id = client.create_article_post(
                post["commentary"], post["hashtags"], post["url"], post["title"],
                post["description"], thumb)
            log(f"  LinkedIn 게시 완료: {post_id}")
            return
        except ApiError as e:
            last_error = e
            if e.status in (401, 403):
                raise RuntimeError(
                    "LinkedIn 토큰이 만료됐거나 권한(w_member_social)이 없습니다. "
                    "README의 'LinkedIn 토큰 갱신' 절차로 새 토큰을 발급해 LINKEDIN_ACCESS_TOKEN을 바꿔 주세요. "
                    + str(e)
                ) from None
            log(f"  게시 실패({e.status}), 다시 시도합니다 ({i + 1}/{len(attempts)}): {e.body[:200]}")
            time.sleep(10)
    raise last_error  # type: ignore[misc]


# ---------- 예비 경로: upload-post ----------

def announce_upload_post(post: dict) -> None:
    from upload_post import UploadPostClient  # 필요할 때만 설치·로드

    platforms = [
        p.strip().lower()
        for p in (os.environ.get("UPLOAD_POST_PLATFORMS") or "linkedin").split(",")
        if p.strip() and p.strip().lower() not in ("x", "twitter")
    ] or ["linkedin"]
    message = f"{post['title']}\n\n{plain_commentary(post['commentary'], post['hashtags'])}\n\n{post['url']}"
    client = UploadPostClient(os.environ["UPLOAD_POST_API_KEY"].strip())
    response = client.upload_text(
        title=message,
        user=os.environ["UPLOAD_POST_USER"].strip(),
        platforms=platforms,
        link_url=post["url"],
        # 같은 글을 24시간 안에 두 번 올리지 않도록 막습니다.
        idempotency_key=hashlib.sha256(post["url"].encode()).hexdigest()[:32],
    )
    log(f"  upload-post 응답: {response}")


# ---------- 실행 ----------

def collect_targets() -> list[Path]:
    targets = []
    for raw in (os.environ.get("ANNOUNCE_FILES") or "").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        path = Path(raw)
        if not raw.startswith(BLOG_PREFIX) or path.name == INDEX_NAME or path.suffix != ".md":
            log(f"건너뜀(블로그 글이 아님): {raw}")
            continue
        if not path.exists():
            log(f"건너뜀(파일 없음): {raw}")
            continue
        targets.append(path)
    return targets


def build_post(path: Path) -> dict | None:
    fm = parse_front_matter(path)
    if fm.get("draft") or fm.get("linkedin") is False:
        log(f"건너뜀(draft 또는 linkedin: false): {path}")
        return None
    title = str(fm.get("title") or "").strip()
    summary = str(fm.get("summary") or "").strip()
    if not title or not summary:
        log(f"건너뜀(title/summary 없음): {path}")
        return None
    url = post_url_for(path, fm)
    section = path.parent / INDEX_NAME
    section_fm = parse_front_matter(section) if section.exists() else {}
    hashtags = normalize_hashtags(fm.get("hashtags") or section_fm.get("hashtags"))
    meta = {} if DRY_RUN else wait_until_live(url)
    return {
        "path": str(path),
        "url": url,
        "title": meta.get("og:title") or title,
        "description": meta.get("og:description") or summary,
        "commentary": str(fm.get("share_text") or summary).strip(),
        "hashtags": hashtags,
        "meta": meta,
    }


def main() -> int:
    targets = collect_targets()
    if not targets:
        log("게시할 새 글이 없습니다.")
        return 0

    token = (os.environ.get("LINKEDIN_ACCESS_TOKEN") or "").strip()
    has_upload_post = bool((os.environ.get("UPLOAD_POST_API_KEY") or "").strip())
    mode = "linkedin" if token else ("upload-post" if has_upload_post else None)
    log(f"게시 경로: {mode or '없음'} · 대상 {len(targets)}편 · dry_run={DRY_RUN}")
    if mode is None and not DRY_RUN:
        log("LINKEDIN_ACCESS_TOKEN(또는 예비용 UPLOAD_POST_API_KEY) 시크릿이 없어 게시하지 않습니다.")
        return 0

    client = None
    if mode == "linkedin":
        # dry run이어도 토큰은 확인합니다(회원 정보 조회만 하고 게시하지 않음).
        client = LinkedIn(token, os.environ.get("LINKEDIN_PERSON_URN"))
        log(f"LinkedIn 토큰 확인됨 · 작성자 urn:li:person:…{client.author[-4:]}")

    failures = 0
    for path in targets:
        log(f"\n▶ {path}")
        try:
            post = build_post(path)
            if post is None:
                continue
            log(f"  주소: {post['url']}")
            log(f"  본문: {plain_commentary(post['commentary'], post['hashtags'])}")
            if DRY_RUN:
                log("  (dry run) 실제로 게시하지 않았습니다.")
                continue
            if mode == "linkedin":
                announce_linkedin(client, post)
            else:
                announce_upload_post(post)
        except Exception as e:
            failures += 1
            log(f"  오류: {e}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
