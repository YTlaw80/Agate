# Agate

[![Build Agate](https://github.com/YTlaw80/Agate/actions/workflows/build.yml/badge.svg)](https://github.com/YTlaw80/Agate/actions/workflows/build.yml) · [Download](https://agate.ytlaw80.com/en?via=github) · [Compatibility results](https://agate.ytlaw80.com/?via=github#mods) · [한국어](#한국어)

Agate checks Geometry Dash mods after a game or Geode update. Scan local packages, search for older releases, and see which ports are available for your platform. The app interface is in Korean.

| Target | Version | Scope |
| --- | --- | --- |
| Windows 10/11 x64 | 0.13.3 | Desktop preview with embedded Python and Tk |
| macOS 14+ Apple Silicon and Intel | 0.13.3 | Universal desktop app with SwiftUI and embedded Python |
| Android 9+ | 0.1.2 | Native preview for package inspection, search and original file export |

![Agate searching for older Geode releases](docs/search.png)

## Try the desktop app

1. Extract the entire ZIP into a fresh folder. Open Agate.exe or Agate.app. Windows builds are unsigned. macOS builds use an ad hoc signature and are not notarized.
2. Select your geode/mods directory and click **호환성 분석**. This checks package metadata, dependencies, native architectures and available binding fingerprints without executing the mods.
3. Review the results. Passing static checks does not guarantee the game will run. An older original package can still be incompatible.
4. Before applying a port, quit the game and back up mods and saves. Agate checks the original file hash, dependencies and recent game log for GD 2.2091 and Geode 6.1.0. Only selected ports are available. Restore replaces the mod file only.

Local analysis and backups stay on your device. Optional Geode error summaries are off by default. See [privacy and reporting](PRIVACY.md). Online searches contact the Geode API. Downloads use the Geode CDN or Agate website. The optional [first-run count](PRIVACY.md) is off unless you agree. Do not post personal paths, account information or complete logs in public issues.

## Build from source

See [build instructions](BUILD.md) for native build and test commands. Each [Actions run](https://github.com/YTlaw80/Agate/actions) produces two desktop ZIPs and a test-signed APK with checksums. CI packages are short-lived test artifacts and may differ from the website downloads. No production signing keys are used.

This repository covers the distributed desktop apps and Android preview. It excludes the separate porting lab, VM harness, backend, third-party mod binaries and game files. The public catalog records metadata for separately hosted ports.

## 한국어

[홈페이지](https://agate.ytlaw80.com/?via=github) · [구버전 검색](https://agate.ytlaw80.com/?via=github#legacy) · [비공개 제보](https://agate.ytlaw80.com/?via=github#report)

Agate는 지메 업데이트 후 설치된 Geode 모드를 분석하고 구버전과 지원되는 이식본을 찾는 도구입니다. 위 표에 있는 데스크톱 앱과 Android 미리보기 소스를 공개합니다.

- Windows와 Mac은 ZIP 전체를 새 폴더에 풀고 실행하세요. Python은 내장되어 있습니다. Windows는 미서명, Mac은 Apple 미공증 빌드입니다.
- 게임의 geode/mods 폴더를 선택하고 **호환성 분석**을 누르세요. 분석 결과만으로 실제 작동을 보장할 수 없습니다.
- 이식본을 적용하기 전에 게임을 종료하고 모드와 세이브를 백업하세요. 적용 대상은 GD 2.2091과 Geode 6.1.0에서 원본 지문과 환경이 일치하는 일부 모드입니다. 원본 복구는 모드 파일만 되돌립니다.
- [Android 미리보기](android/README.md)는 사용자가 고른 모드를 분석하고 구버전 원본을 검색·내보냅니다. 게임 파일을 자동으로 교체하지 않습니다.
- **모드 오류 제보**는 기본으로 꺼져 있습니다. Geode 로그 폴더를 지정하면 다음 실행부터 새 로그를 확인합니다. 로드 실패만 자동 전송할 수 있고, 크래시 관련 제보는 매번 확인합니다.
- 최초 실행 통계는 선택 사항입니다. [수집 항목과 재시도 정책](PRIVACY.md)을 확인하세요.
- 공개 이슈에는 개인정보를 올리지 마세요. 모드 버전, 운영체제, 재현 방법을 남기면 확인에 도움이 됩니다.

## License

[MIT](LICENSE) © 2026 YTlaw80. Keep the copyright and permission notice with copies or substantial portions of the software. See [third-party notices](THIRD_PARTY.md) for bundled runtimes and separately licensed projects.
