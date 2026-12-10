# 2REBCat 블로그

모의해킹 연구원 2REBCat의 기술 블로그 <https://2rebcat.github.io/> 소스입니다. Hugo로 만들고 GitHub Pages로 배포합니다.

## 구조

| 경로 | 내용 |
|---|---|
| `content/` | 글과 페이지. 홈(`_index.md`), 소개(`about/_index.md`), 글(`blog/<주제>/<글>.md`) |
| `themes/2rebcat-academic/` | 직접 만든 테마 (레이아웃, CSS, 검색·번역·공유 스크립트, OG 이미지 생성) |
| `.github/workflows/publish.yml` | 날짜 기록 → 빌드 → 배포 → LinkedIn 게시 |
| `.github/workflows/check.yml` | 스크립트 테스트·글 front matter 점검, PR이면 사이트 빌드까지 |
| `.github/workflows/linkedin-token-reminder.yml` | LinkedIn 토큰 만료 전 안내 이슈 생성 (매주) |
| `.github/actions/setup-hugo/` | Hugo 설치(체크섬 검증). **Hugo 버전은 여기서만 바꿉니다** |
| `.github/scripts/` | 날짜 기록(`stamp_dates.py`), LinkedIn 게시(`announce_post.py`), 테스트(`test_scripts.py`), Python 버전(`.python-version`)과 패키지(`requirements.txt`) |
| `.github/dependabot.yml` | 액션·패키지 버전 업데이트 PR (매달) |

## 글 쓰기

`content/blog/<주제 폴더>/<영문-슬러그>.md` 파일을 만들고 `main`에 올리면 됩니다.

```yaml
---
title: "글 제목"
summary: "목록, 링크 미리보기, LinkedIn 소개에 쓰이는 한두 문장"
hashtags: ["AI", "LLM"]   # LinkedIn 본문 아래 붙는 해시태그(최대 5개). 없으면 주제 _index.md의 hashtags
# share_text: "LinkedIn 본문을 summary와 다르게 쓰고 싶을 때"
# linkedin: false   # 이 글은 LinkedIn에 올리지 않음
---
```

- `date`, `lastmod`는 워크플로가 자동으로 적습니다.
- 본문 제목은 `##`부터 시작하세요. 긴 글은 목차가 자동으로 붙습니다.
- 새 주제를 만들 때는 폴더에 `_index.md`를 두고 `title`과 한 문장 `description`을 적습니다.

## 발행 흐름 (`publish.yml`)

1. **stamp**: 이번 push에서 추가·수정된 글에 날짜를 기록하고 커밋합니다.
2. **build**: 날짜가 기록된 커밋으로 빌드합니다. Hugo는 공식 릴리스를 체크섬으로 검증해 설치합니다.
3. **deploy**: GitHub Pages에 배포합니다.
4. **announce**: 배포가 끝나고 페이지가 실제로 열리는지 확인한 뒤, 새 글을 LinkedIn에 링크 카드로 올립니다. 썸네일은 빌드 때 만든 글별 미리보기 이미지를 씁니다.

Actions 탭에서 **Publish → Run workflow**로 특정 글을 다시 올리거나(`announce`에 글 경로 입력), `dry_run`으로 토큰이 유효한지와 보낼 내용만 확인할 수 있습니다. 새로 *추가된* 글만 자동 게시되고, 수정한 글은 다시 올라가지 않습니다.

## LinkedIn 게시 설정

LinkedIn 공식 API의 **Share on LinkedIn**(무료, 개인 프로필 게시)을 씁니다. X는 URL이 들어간 게시물이 유료라 올리지 않습니다.

1. <https://www.linkedin.com/developers/apps> 에서 앱을 만들고 **Products** 탭에서 *Share on LinkedIn*과 *Sign In with LinkedIn using OpenID Connect*를 추가합니다.
2. <https://www.linkedin.com/developers/tools/oauth/token-generator> 에서 그 앱을 고르고 `w_member_social`, `openid`, `profile` 권한으로 토큰을 발급합니다.
3. 저장소 **Settings → Secrets and variables → Actions**에 다음을 넣습니다.

| 종류 | 이름 | 값 |
|---|---|---|
| Secret | `LINKEDIN_ACCESS_TOKEN` | 발급한 토큰 |
| Secret | `LINKEDIN_PERSON_URN` | (선택) `urn:li:person:...`. 없으면 토큰으로 자동 조회 |
| Variable | `LINKEDIN_TOKEN_CREATED` | 토큰 발급일 `YYYY-MM-DD` (만료 안내용) |
| Variable | `LINKEDIN_VERSION` | (선택) API 버전 `YYYYMM`. 기본값 `202611` |

토큰은 **60일** 뒤 만료됩니다. 개인용 앱은 자동 갱신 토큰을 받을 수 없어서, 50일이 지나면 `linkedin-token-reminder` 워크플로가 이슈로 알려 줍니다. 2번 절차로 다시 발급해 시크릿과 `LINKEDIN_TOKEN_CREATED`를 바꾸면 됩니다.

`LINKEDIN_ACCESS_TOKEN`이 없으면 배포만 하고 게시는 경고를 남기고 건너뜁니다. 게시가 실패하면 Publish 실행이 빨간색으로 표시되고, 토큰 문제(401/403)면 로그에 갱신 안내가 나옵니다.

## 번역

글은 한국어로 씁니다. 한국어가 아닌 브라우저로 들어온 독자에게는 그 언어로 번역해 읽을지 묻는 안내가 뜨고, 상단 지구본 버튼으로 언제든 언어를 고를 수 있습니다. 번역은 Google 번역의 웹 페이지 번역(`translate.goog`)을 쓰며, 공식 API가 아니어서 Google이 방식을 바꾸면 동작이 달라질 수 있습니다.

## 로컬에서 보기

```bash
hugo server   # Hugo extended 0.145.0 이상
python -m unittest discover -s .github/scripts   # 스크립트·글 점검 (pyyaml 필요)
```

## 유지보수

- **Dependabot PR**이 매달 열립니다. Check 워크플로가 초록색이면 병합하면 됩니다.
- **Hugo 버전**을 올릴 때는 `.github/actions/setup-hugo/action.yml`의 `default`만 바꾸고, 로컬에서 같은 버전으로 `hugo server`를 먼저 띄워 확인합니다.
- **LinkedIn 토큰**은 60일마다 갱신합니다. 안내 이슈가 열리면 위 'LinkedIn 게시 설정' 2~3번을 다시 합니다.
- **LinkedIn API 버전**(`LINKEDIN_VERSION`)은 약 1년 지원됩니다. 게시가 버전 오류(HTTP 426)로 실패하면 변수에 최근 `YYYYMM`을 넣습니다.
