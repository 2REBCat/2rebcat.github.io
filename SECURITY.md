# Security Policy / 보안 정책

This repository hosts the source of <https://2rebcat.github.io/>, a static Hugo blog, and the GitHub Actions workflows that build, deploy and announce it.

이 저장소는 정적 블로그 <https://2rebcat.github.io/>의 소스와, 이를 빌드·배포·공유하는 GitHub Actions 워크플로를 담고 있습니다.

## Scope / 범위

- Site templates and client-side scripts (`themes/2rebcat-academic/`)
- Workflows and scripts (`.github/workflows/`, `.github/scripts/`), including how secrets are handled

Third-party services (GitHub Pages, LinkedIn, upload-post, Google Translate) are out of scope; please report issues in those services to their owners.

## Reporting a vulnerability / 취약점 제보

Please email **2rebcat@gmail.com** with the subject `[security] 2rebcat.github.io` instead of opening a public issue. Include the affected file or URL, steps to reproduce, and the impact you expect.

공개 이슈 대신 **2rebcat@gmail.com** 으로 제목에 `[security]`를 붙여 보내 주세요. 영향받는 파일이나 주소, 재현 방법, 예상되는 영향을 함께 적어 주시면 확인하는 대로 답장드리겠습니다.

## Supported versions / 지원 버전

Only the latest commit on `main` (the version that is deployed) is maintained.

배포 중인 `main` 브랜치의 최신 커밋만 관리합니다.
