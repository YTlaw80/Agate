# 최초 실행 통계 / First-run counts

Agate 데스크톱 0.13.2와 Android 0.1.1부터 최초 실행 화면에서 통계 참여를 선택할 수 있습니다. 거절해도 기능은 동일합니다. 기존 버전에서 업데이트한 사용자도 처음 동의하면 한 번 집계됩니다.

- 동의한 경우에만 운영체제 종류, 앱 버전, 앱이 만든 임의의 256비트 중복 방지 값을 HTTPS로 agate.ytlaw80.com에 전송합니다. 이 요청에 계정, 기기 번호, 모드 목록, 파일 경로, 오류나 크래시 기록은 포함하지 않습니다.
- 응답이 없으면 최대 7일 동안 앱을 열 때 같은 값으로 재시도합니다. 통계 설정에서 나중에 참여하거나 향후 재시도를 중단할 수 있습니다. 전송 중인 요청과 이미 합산된 집계는 되돌릴 수 없습니다.
- 전송 완료 시 기기에는 완료 표시만 남습니다. 서버는 원본 난수 대신 해시를 보관하고 30일이 지나면 다음 집계 처리 때 정리합니다. 통계에는 UTC 날짜, 운영체제 종류, 앱 버전별 합계만 남습니다. 네트워크 요청에 수반되는 IP 주소는 통계에 저장하지 않습니다. 서버에서는 과도한 요청을 제한하기 위해 10분 단위로 IP를 해시합니다.
- 기기에서 앱 데이터를 지우면 새로 집계될 수 있습니다. 거절, 통신 실패 등으로 집계되지 않는 환경도 있습니다.

Only if you opt in, Agate sends the OS family, app version and a random 256-bit deduplication value to agate.ytlaw80.com over HTTPS. No accounts, device numbers, mod lists, paths or crash reports are included. You can decline without losing features. Statistics settings allow later opt-in or cancellation of future retries. In-flight requests and aggregated counts cannot be recalled.

Retries reuse the same value on launch for up to seven days. After acknowledgment only a completion flag remains locally. The server expires the hashed value after 30 days and removes expired entries during subsequent processing. Aggregates contain only UTC day, platform, version and count. IP addresses are hashed in ten-minute windows for rate limiting and are not included in the statistics. Updates from older versions can contribute a first observation. This count does not measure unique people.

## 모드 오류 제보 / Optional mod diagnostics

데스크톱 0.13.3과 Android 0.1.2부터 **모드 오류 제보**는 별도 선택 사항이며 기본값은 꺼짐입니다. 지정한 폴더에 동의 후 새로 생긴 2 MiB 이하의 .log 파일을 다음 실행 또는 지금 확인 시 읽습니다. Android에서는 파일을 직접 선택할 수도 있습니다. 최초 수동 선택 시점부터 생성된 파일만 대상입니다. 폴더를 바꾸거나 제보를 끄면 대기열을 삭제합니다.

‘보내기 전에 확인’은 요약을 보여주고 허락을 받습니다. ‘요약만 자동 전송’도 로더가 한 모드의 로드 실패를 명시한 경우만 자동으로 보냅니다. 스택에 나타난 모드는 원인으로 단정하지 않으며 항상 전송 전에 확인합니다. 버전이나 대상이 모호하면 건너뜁니다. 이 기능은 모드를 변경하지 않습니다.

비공개 제보함으로 보내는 값은 플랫폼, 게임 및 Geode 버전, 모드 ID와 버전, 오류 유형과 근거, 중복 방지용 임의의 사건 번호입니다. 경로나 원문, 계정, 설치 목록, 최초 실행 통계 값은 제외합니다. 같은 요약은 UTC 날짜별 한 번만 등록하고 전송 실패 시 최대 7일 동안 재시도합니다. 전송 중이거나 접수된 제보는 설정을 꺼도 회수되지 않습니다.

Mod diagnostics are independent of first-run counts and disabled by default. On launch or manual check, Agate reads new .log files up to 2 MiB in the selected folder. Android also supports a file picker. Review mode asks before sending. Automatic mode only sends explicit single-mod loader failures automatically. Stack matches always require confirmation and do not prove causation.

Only the platform, game and Geode versions, mod ID and version, evidence category and a random per-event number go to Agate’s private inbox. Logs, paths, accounts, installed lists and first-run tokens stay out of these requests. Matching summaries are queued once per UTC day and retried for up to seven days. Disabling clears the queue but cannot recall in-flight or received reports.
