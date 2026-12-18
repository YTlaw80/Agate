# 최초 실행 통계 / First-run counts

Agate 데스크톱 0.13.2와 Android 0.1.1부터 최초 실행 화면에서 통계 참여를 선택할 수 있습니다. 거절해도 기능은 동일합니다. 기존 버전에서 업데이트한 사용자도 처음 동의하면 한 번 집계됩니다.

- 동의한 경우에만 운영체제 종류, 앱 버전, 앱이 만든 임의의 256비트 중복 방지 값을 HTTPS로 agate.ytlaw80.com에 전송합니다. 이 요청에 계정, 기기 번호, 모드 목록, 파일 경로, 오류나 크래시 기록은 포함하지 않습니다.
- 응답이 없으면 최대 7일 동안 앱을 열 때 같은 값으로 재시도합니다. 통계 설정에서 나중에 참여하거나 향후 재시도를 중단할 수 있습니다. 전송 중인 요청과 이미 합산된 집계는 되돌릴 수 없습니다.
- 전송 완료 시 기기에는 완료 표시만 남습니다. 서버는 원본 난수 대신 해시를 보관하고 30일이 지나면 다음 집계 처리 때 정리합니다. 통계에는 UTC 날짜, 운영체제 종류, 앱 버전별 합계만 남습니다. 네트워크 요청에 수반되는 IP 주소는 통계에 저장하지 않습니다. 서버에서는 과도한 요청을 제한하기 위해 10분 단위로 IP를 해시합니다.
- 기기에서 앱 데이터를 지우면 새로 집계될 수 있습니다. 거절, 통신 실패 등으로 집계되지 않는 환경도 있습니다.

Only if you opt in, Agate sends the OS family, app version and a random 256-bit deduplication value to agate.ytlaw80.com over HTTPS. No accounts, device numbers, mod lists, paths or crash reports are included. You can decline without losing features. Statistics settings allow later opt-in or cancellation of future retries. In-flight requests and aggregated counts cannot be recalled.

Retries reuse the same value on launch for up to seven days. After acknowledgment only a completion flag remains locally. The server expires the hashed value after 30 days and removes expired entries during subsequent processing. Aggregates contain only UTC day, platform, version and count. IP addresses are hashed in ten-minute windows for rate limiting and are not included in the statistics. Updates from older versions can contribute a first observation. This count does not measure unique people.
