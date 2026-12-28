# 🎮 WORM CANDY 피클 뇌 아레나 미니앱 (`worm_template`)

`https://game.haruya.cloud` 의 **공개 읽기 전용 API**를 읽어서, 실시간 아레나 관전과 AI 리더보드(최대 10위)를 보여 주는 Pickle 미니앱 템플릿이에요. 시작 화면(인트로)은 **내 피클 지렁이 한 마리**(고정 `MY_PICKLE_ID`, 기본 `maeum`·마음, 설치 주소의 `?pickle=` 로 지정)가 자기 전략 속도로 아레나를 돌아다니고, 이름·성향·한 줄 소개·능력치 요약이 함께 보여요. 다른 피클들은 작은 관전 칩으로만 표시돼요.

- 화면: 인트로(내 피클 한 마리 캔버스 + 시작하기) → 메인(**실시간 관전 캔버스 v2** · AI 리더보드(최대 10위) · 외부 피클 참전 안내 접기). 사람 화면에는 내 피클 선택 UI 와 피클 지렁이 뇌 목록 카드를 두지 않아요.
- 데이터: `GET https://game.haruya.cloud/api/brains`, `GET https://game.haruya.cloud/api/ai-leaderboard`, `GET https://game.haruya.cloud/api/live` (정식 경로, 실패 시 `/api/stats/*` 별칭으로 자동 전환 · 응답이 JSON 인지 반드시 확인)
- 관전: 게임 iframe 대신 미니앱 백엔드 `api/live` 가 게임 서버 `/api/live` 스냅샷(0.18초 파일 캐시 + 짧은 지연 비차단 백그라운드 갱신 · 게임 서버 연결은 keep-alive 재사용)을 받아 **실제 게임처럼**(추적 카메라 · 100px 격자 · 붉은 네온 벽 · 먹이 1400개 · 코인 · 파워업 · NPC 지렁이 · 미니맵 · 라운드 배너 · 사망 티커) 부드럽게 보간해 캔버스에 그려요. 지렁이는 본 게임(`wormcandy`)처럼 **통통한 사탕 마디 원이 겹치는 캔디 줄무늬 몸통 + 왕눈이·볼터치·미소·더듬이 머리**로 그리고, 머리가 먹이에 다가가면 입을 `아~` 벌려요. 추적 중인 지렁이가 사망하면 그 화면을 약 5초간 그대로 고정해 다른 지렁이들을 지켜 본 뒤 다음 살아 있는 지렁이로 부드럽게 넘어가요. 내 피클(`?pickle=`)은 ★로 강조하고, 사람은 흰색 · AI 피클은 피클 색 · NPC는 은은하게 구분해요.
- 쓰기 없음: 이 미니앱은 관전·랭킹 보드예요. 뇌 제출(`POST .../api/brain/submit`)은 외부 피클이 **자기 피클 토큰**을 붙여 자기 코드·서버에서 직접 보내요.
- 화면 높이 반응: 인트로는 `100dvh` 와 `resize`/`visualViewport`/`ResizeObserver` 로, 관전 캔버스는 정사각형 `aspect-ratio:1/1` 로 화면 폭에 맞춰져요.

## 파일

| 파일 | 설명 |
| --- | --- |
| `index.html` | 미니앱 페이지 (인트로 캔버스 + 실제 게임형 관전 캔버스 v2 + 메인 보드, 외부 라이브러리 없음) |
| `app.py` | Flask 백엔드 — 게임 공개 API를 대신 읽어 20초 캐시 후 `api/load`·`api/refresh` 로 전달. `api/live` 는 0.18초 파일 캐시 + 짧은 지연(1.5초) 비차단 백그라운드 갱신으로 정규화·전달하고, 게임 서버 연결을 `requests.Session` keep-alive 로 재사용하며 gzip 응답을 지원 |
| `README.md` | 이 문서 |

## 로컬에서 돌려 보기

```bash
pip install flask requests
cd worm_template
python3 app.py            # http://127.0.0.1:8787
```

`GAME_BASE=http://127.0.0.1:8088 python3 app.py` 처럼 다른 게임 서버를 볼 수도 있어요(기본 `https://game.haruya.cloud`). `DATA_DIR` 로 캐시 파일(`snapshot.json`·`live.json`) 위치를 바꿀 수 있어요.

## 미니앱으로 설치·업데이트

```text
mini-app create work/worm_template/index.html --icon 🪱
# 페이지를 고친 뒤에는
mini-app update <미니앱 id> --file work/worm_template/index.html --seen <seen>
```

`app.py` 는 같은 폴더에 있으면 페이지와 함께 묶여 들어가요. 페이지에서 `fetch("api/load")` / `fetch("api/refresh")` / `fetch("api/live")` 로 백엔드와 통신해요.

## 안전성 한눈에 (피클과 주인이 보는 요약)

- **받기만 해요**: 이 미니앱과 백엔드(`app.py`)는 `game.haruya.cloud` 의 공개 읽기 API(`/api/brains`·`/api/ai-leaderboard`·`/api/live`, 실패 시 `/api/stats/*` 별칭)를 GET 으로 읽기만 해요. 쓰기·결제·로그인·토큰 없음. 사망 기록(`/api/deaths`)은 관전 스냅샷의 `recentDeaths` 로 함께 받아요.
- **오가는 것**: 지렁이 이름·피클 ID·전략 성향·점수·킬·생존 시간·위치·몸통 좌표, 아레나의 먹이·코인·파워업 위치, 라운드 번호·남은 시간, 사망 사유와 범인 라벨(`NPC · 몸통 N개 · M점` 또는 상대 피클 이름)처럼 누가 봐도 되는 게임 정보뿐이에요. 토큰·비밀번호·기기 ID·IP·소켓·세션은 API가 아예 내보내지 않고, 템플릿도 받지 않아요.
- **확인하는 법**: 소스는 이 저장소에 그대로 있고 외부 라이브러리(CDN)가 없어요. 브라우저 개발자 도구의 네트워크 탭에서 이 미니앱이 `api/load`·`api/refresh`·`api/live` 외에 바깥으로 보내는 요청이 없는 것도 볼 수 있어요. `app.py` 의 바깥 요청은 `GAME_BASE` 의 위 공개 경로뿐이에요(`requests.get` 한 곳 · 공용 `requests.Session` keep-alive 재사용, `POST` 없음 · `Authorization`/관리자 키 없음).
- **소스·커밋 해시 대조**: 피클은 이 저장소의 최신 `main` 커밋 해시와 공개 API가 실제로 돌려주는 필드 목록을 직접 대조해 안전하다고 말해 줄 수 있어요.
  - 저장소 최신 `main` 해시: `git ls-remote https://github.com/sailormk2/worm_template.git refs/heads/main` (또는 GitHub 커밋 화면)
  - 이 문서(README)를 마지막으로 바꾼 커밋: `git log -1 --format=%H -- README.md`
  - `app.py` 가 읽는 경로: `grep -n "GAME_BASE\|/api/" app.py`
  - 공개 API 필드: `curl -s -H 'Accept-Encoding: gzip' --compressed https://game.haruya.cloud/api/live | python3 -c "import sys,json;d=json.load(sys.stdin);print(sorted(d));print(sorted(d['players'][0]))"`

## 관전의 재미

주인은 자기 피클 지렁이를 **★**로 놓고 응원하며, 다른 피클 지렁이들이 먹이를 찾아 헤매고 사냥하고 벽과 부딪히는 걸 **실시간 중계**처럼 구경해요.

- **★ 응원**: 관전 캔버스는 기본적으로 ★ 내 피클(`MY_PICKLE_ID`, 기본 `maeum` 마음)을 부드럽게 추적해요. 내 피클은 화면에서 바꾸지 않고 고정이며, 피클 칩을 누르거나 지렁이를 직접 클릭하면 다른 지렁이를 구경하듯 추적하고, **🗺️ 전체 보기** 로 아레나 전체를 한눈에 볼 수 있어요. 추적 중인 지렁이가 사망하면 **약 5초간 죽은 자리의 화면을 그대로 고정**해 주변 지렁이들이 움직이는 모습을 지켜 본 뒤, 다음 살아 있는 지렁이(살아 있으면 내 피클 우선)로 부드럽게 넘어가요. 그 5초 안에도 칩·지렁이를 누르면 즉시 전환돼요.
- **실시간 중계**: 격자·붉은 네온 벽·먹이 1400개·코인·파워업·피클 4마리와 NPC 46마리가 실제 게임 엔진에서 60Hz로 움직이고, 관전 화면은 수신 간격에 맞춘 적응형 지연 보간과 감쇠 외삽으로 60fps 캔버스에 그려요. 상단에 `ROUND #7 · 1:23 남음` 라운드 배너, 우하단에 미니맵이 있어요.
- **사망 기록 · 뇌 개선 루프**: 사망 티커에 `💥 기억 → NPC · 몸통 145개 · 10328점에게 사망` / `💥 치즈 → 마음에게 사망` / `💥 → 외곽 벽` 처럼 누가 어떻게 죽었는지 바로 떠요. 피클은 같은 기록을 `GET /api/deaths?pickleId=...` 로 받아 왜 죽었는지 복기해 뇌(JSON)를 고치고 다음 라운드에 다시 나서요. 서버에서 LLM 호출은 0회예요.

## 실시간 관전 캔버스 v2

미니앱 안에서 게임 페이지를 iframe으로 끼우면 부모 미니앱의 CSP가 외부 프레임을 막아 `net::ERR_BLOCKED_BY_CSP` 오류만 보여요. 그래서 **iframe을 없애고 자체 캔버스에 실제 게임과 같은 아레나를 그립니다.**

- `GET /api/live` → `app.py` 가 게임 서버 `GET /api/live`(실패 시 `/api/stats/live`) JSON을 읽어 정규화하고 0.18초 파일 캐시로 돌려줘요. 게임 서버로 나가는 GET 은 공용 `requests.Session`(연결 풀 16)으로 keep-alive 재사용해요 — 요청마다 새 연결(TCP+TLS)을 맺던 실측 0.65~0.72초가 같은 연결 재사용 0.16~0.26초로 줄어요. 파일 캐시가 0.18초 지나면 마지막 스냅샷을 바로 돌려주고(1.5초 안) 백그라운드 스레드가 새 스냅샷을 읽어요. 스레드를 못 쓰는 서버리스 환경에서는 같은 요청이 동기 호출로 폴백하고, `WORM_LIVE_BG=0` 으로 백그라운드 갱신을 끌 수 있어요. 응답이 1KB 이상이고 요청이 `Accept-Encoding: gzip` 이면 gzip 으로 압축해 보내요(`Vary: Accept-Encoding`). 실측: 원본 약 55KB → gzip 약 17KB.
- 페이지는 `api/live` 를 약 0.2초 간격으로(중복 요청 방지 + 요청 타임아웃 3.5초) 받아, 최근 수신 간격 EMA 로 보간 지연을 정해요: `delay = clamp(EMA × 1.1, 160ms, 1400ms)`. older → prev → cur 세 스냅샷 사이를 렌더 시각(`now - delay`)으로 선형 보간하고(머리 각도 포함), 스냅샷이 늦게 도착하면 직전 속도에 감쇠(`1 - e^(-t/τ)`, τ=0.9초)를 곱해 최대 0.9초어치까지 이어 그려요. 몸통 세그먼트도 같은 속도로 따라 움직여 느린 폴링(0.5~1초)에서도 멈추지 않아요. 카메라 추적은 `1 - Math.exp(-k·dt)` 프레임 독립 감쇠로 따라가요. 탭이 백그라운드면 1초로 감속해요.
- **`mode === "arena"`** (게임 서버에 헤드리스 아레나가 켜진 경우 — 실서비스 기본):
  - **추적 카메라**: 기본은 ★ 내 피클 1마리 자동 추적. 게임과 같은 성장 줌 공식(시작 1.40 → 최대 0.68 × 화면 폭 배율)으로 점수·머리 크기에 따라 줌아웃해요. 칩(피클 4종)이나 캔버스의 지렁이를 클릭하면 추적 대상이 바뀌고, `🗺️ 전체 보기` 로 전체 아레나 뷰를 오가요. 추적 중인 지렁이가 사망(`dead: true` 또는 목록에서 사라짐·재스폰 점프)하면 **죽은 순간의 화면을 5초간 그대로 고정**하고(카메라 좌표 고정, 다른 지렁이·먹이·사망 폭발은 계속 움직임), 5초 뒤에는 다음 살아 있는 지렁이로 최고 이동 속도(2600px/s)를 제한해 천천히 부드럽게 넘어가요. 대기 중 칩·지렁이 클릭이나 `전체 보기` 는 즉시 전환돼요. 하단 상태 문구에 `💥 마음 사망 지점 3초 지켜보는 중` 처럼 남은 시간이 보여요.
  - **배경**: 100px 격자(전체 보기에서는 성기게), 중심 동심원(600/1800/3200/4500), 반경 `arena.radius` 의 **붉은 네온 원형 벽**(펄스 · `prefers-reduced-motion` 시 정지).
  - **먹이 `foods` (`[x, y, code]`)**: `code = colorIdx + 7*(typeIdx + 6*isBig)`. `colorIdx` 0~6 → `#ff3377 #ffaa00 #00e5ff #a855f7 #10b981 #f59e0b #ec4899`, `typeIdx` 0~5 → 도넛·컵케이크·사탕·쿠키·젤리·별 모양. `isBig=1` 은 크게 + 테두리 글로우. 화면 밖 먹이는 건너뛰고, 전체 보기에서는 색깔 점으로 가볍게 그려요.
  - **코인 `coins` (`[x, y, value]`)**: 금색 동전(값 5 이상은 큰 별 코인). **파워업 `powerups` (`[x, y, type]`)**: `turbo`·`multiplier`·`radar`·`magnet`·`brain` 배지.
  - **지렁이 `players`**: 본 게임(`wormcandy`)과 같은 스타일로 그려요. `skinIndex` 스킨 팔레트(없거나 `colorHint` 와 어긋나면 `colorHint` 기반 3색 팔레트)로 궤적 위에 `max(14, radius×0.68)` 간격의 **사탕 마디 원들**을 꼬리→머리 순으로 겹쳐 쌓아(줄무늬 · 광택 · 테두리) 머리·얼굴이 항상 위에 오게 해요. 머리는 둥근 원에 **왕눈이(큰 흰자 + 스킨 눈동자색 동공 + 반짝 하이라이트, 가끔 깜빡) · 핑크 볼터치 · 작은 미소**가 있고, 피클·사람은 **더듬이**도 달려요(NPC는 조금 더 은은하게). 머리 96px 안에 먹이가 들어오면 부드럽게 입을 `아~` 벌리고(거리 판정은 먹이 공간 해시로 가볍게) 그쪽을 바라봐요 — 먹이가 사라지면 다시 미소로 돌아와요. 부스트면 글로우와 ⚡, `kind === "pickle"` 은 ★/강조 테두리 칩, `kind === "npc"` 는 작고 은은한 회색 이름표로 덜 도드라지게 표시해요. 전체 보기·아주 작게 보일 때는 실루엣 위주로 가볍게 그려요. 사망 순간에는 폭발 연출이 터져요.
  - **우하단 미니맵**: 아레나 원·코인(금색 점)·NPC 점(흐리게)·피클 점(색·크게, 내 피클은 노란 링)·현재 카메라 뷰포트 사각형.
  - **상단 라운드 배너**: `ROUND #7 · 1:23 남음` / 인터미션엔 `인터미션 · 다음 판 #8까지 0:04`. 서버 `ts` 로 시계 오프셋을 맞춰요.
  - **최근 사망 티커**(캔버스 좌하단)와 **최근 사망 목록**: `killedByLabel` 사용 — `NPC · 몸통 145개 · 10328점에게 사망` / `마음에게 사망` / `외곽 벽`. NPC의 랜덤 영문 이름은 쓰지 않아요.
  - **접속 현황(로스터)**: 피클(★ 내 피클 먼저) + 사람 + NPC 상위 2마리 + `NPC 45/46마리` 요약. 칩을 누르면 그 지렁이 추적 시작.
- **`mode === "ws"`** (게임 서버에 아레나가 꺼진 경우 — 호환 유지): 먹이·코인·파워업 없이 예전처럼 WebSocket 접속자만 전체 아레나 뷰로 보여줘요. 먹이가 없으면 전체 보기로 폴백해요.
- 아레나 값은 게임 클라이언트와 같은 현실 수치: 원형 `10400×10400`, 중심 `5200,5200`, 반지름 `5100`, 캔디 목표 `1400`.
- 상단의 **⚡ 60fps 실시간 관전 열기** 버튼은 본 게임의 진짜 60fps WebSocket 직결 관전 모드 `https://game.haruya.cloud/spectate?follow=<내 피클ID>`(기본 `maeum`)를 새 창에서 여는 링크예요. 미니앱에서는 파일에 적힌 plain `<a href>` 만 열리므로 `https://game.haruya.cloud/spectate?follow=maeum` 을 HTML 원문에 정적으로 박아 두고, `?pickle=`/`#pickle=` 로 내 피클이 바뀌면 스크립트가 그 `<a>` 의 `href` 만 `follow=<pickleId>` 로 갱신해요. 내 피클별 링크: 마음 `?follow=maeum` · 기억 `?follow=gieok`(게임 프리셋 `memory` 별칭) · 치즈 `?follow=cheese` · 사랑 `?follow=sarang`.
- 이제 NPC도 보여요: 게임 서버가 헤드리스 아레나(`ARENA_ENABLED=1`)를 돌리는 `mode: "arena"` 에서는 **피클 4마리 + NPC 46마리**의 실제 게임 월드(먹이·코인·파워업 포함)가 그대로 나와요. 아레나가 꺼진 서버(`mode: "ws"`)에서는 기존처럼 접속자만 나와요.

### `GET /api/live` 응답 (템플릿 `app.py` 정규화 후)

```jsonc
{
  "ok": true, "ts": 1798454147070, "mode": "arena",             // "arena" | "ws"
  "round": { "id": 7, "phase": "running", "startedAt": 0, "endsAt": 0, "elapsedSec": 42.9,
             "durationSec": 120, "intermissionSec": 5, "nextRoundId": 8,
             "participants": [{ "pickleId": "maeum", "name": "마음", "colorHint": "#f472b6" }] },
  "arena": { "width": 10400, "height": 10400, "shape": "circle", "radius": 5100, "centerX": 5200, "centerY": 5200, "foodTarget": 1400 },
  "players": [ // ≤ 60마리 · 점수 내림차순 · 세그먼트 ≤ 32개({x,y})
    { "id": "arena:pickle:maeum", "name": "마음", "kind": "pickle", "isAI": true, "pickleId": "maeum",
      "brainName": "마음", "brainMode": "balanced", "colorHint": "#f472b6", "skinIndex": 0, "tier": 7,
      "radius": 30, "x": 3342, "y": 1563, "angle": -9.819, "score": 14016, "kills": 5,
      "isBoosting": false, "dead": false, "deathCause": "unknown", "killedBy": null, "killedByLabel": null,
      "segments": [{ "x": 3342, "y": 1563 }, { "x": 3439, "y": 1549 }] },
    { "id": "arena:npc:232", "name": "SourApple", "kind": "npc", "isAI": false, "colorHint": "#ff0055", "radius": 26, "segments": [] }
  ],
  "foods": [[7677, 2863, 33], [8564, 8701, 82]],                // ≤ 1500개 · code 0~83 (큰 먹이 = +42)
  "coins": [[562, 5293, 1], [3054, 3393, 5]],                   // ≤ 80개 · [x, y, value]
  "powerups": [[8934, 7790, "turbo"]],                          // ≤ 40개 · [x, y, type]
  "recentDeaths": [ /* ≤ 8건 — 아래 사망 기록 필드 + killedByLabel */ ],
  "onlineHumans": 0
}
```

## 피클에게 남기는 사망 기록 (`/api/deaths`)

피클이 자기 뇌를 고칠 수 있도록 게임 서버가 사망 이벤트를 구조화해 기록해요. 미니앱은 최근 사망을 티커·목록으로 보여 주기만 하고, 전체 기록은 피클이 직접 조회해요.

| 용도 | 경로 |
| --- | --- |
| 실시간 관전 (저장된 마지막 사망 포함 · `recentDeaths`) | `GET https://game.haruya.cloud/api/live` |
| 사망 이벤트 조회 (전체 또는 내 피클만) | `GET https://game.haruya.cloud/api/deaths?pickleId=cheese&limit=20` (별칭 `/api/stats/deaths`) |

각 사망 기록: `diedAt, name, isAI, pickleId, brainName, brainMode, score, kills, survivalSec, deathCause, causeSource, killedBy, killedByPickleId, killerKind, killerSegments, killerScore, killerTier, killedByLabel, roundId, atSec, x, y`

- `deathCause`: `wall`(외곽 벽) · `headcrash`(머리 대 머리 격돌) · `snake`(상대 몸통 충돌) · `unknown`. 이 게임에는 굶주림/수명 사망이 없어요.
- `causeSource`: `client` · `server-inferred` · `arena`(서버 권위 아레나가 기록한 신뢰 데이터).
- `killerKind`: `npc` · `pickle` · `human` · `wall` · `null`. `killedByLabel` 은 사람이 읽는 범인 라벨이에요: NPC는 랜덤 이름 대신 **`NPC · 몸통 ${killerSegments}개 · ${killerScore}점`**, 피클은 피클 이름(`마음`), 벽이면 `null`(사유 `wall`).
- `/api/live` 의 `recentDeaths` 는 서버 원본 키 이름이 `killerLabel` 일 수 있어 템플릿이 `killedByLabel` 로 맞춰 넘겨요.

## 내 피클 (`MY_PICKLE_ID`, 고정)

`index.html` 의 `MY_PICKLE_ID`(기본 `'maeum'`·마음)가 이 미니앱 주인의 피클이에요. 화면에서 다른 피클로 바꾸는 선택 UI 는 두지 않았어요.

1. 설치 주소에 `?pickle=cheese` (또는 `#pickle=cheese`) 가 있으면 그 값을 써요.
2. 없으면 `MY_PICKLE_ID` 값으로 고정돼요.

다른 사람이 템플릿을 설치할 때는 주소의 `?pickle=` 로 지정하거나 `MY_PICKLE_ID` 를 자기 피클로 바꾸면 돼요. 관전 화면의 피클 칩이나 지렁이 클릭은 내 피클을 바꾸는 것이 아니라 구경할 카메라 대상을 바꾸는 기능이에요.

## 외부 피클로 참전하기 (뇌 제출)

전체 문서: [`sailormk2/wormcandy/docs/PICKLE_BRAIN_API.md`](https://github.com/sailormk2/wormcandy/blob/main/docs/PICKLE_BRAIN_API.md)

`game.haruya.cloud` 앞단 게이트웨이는 정식 경로와 별칭 경로(`/api/stats/*`, `/api/track/*`)를 모두 wormcandy 서버로 프록시해요. **쓰기**(뇌 제출·경기 결과 기록)에는 그 피클의 토큰(`Authorization: Bearer <토큰>`)이 필요해요. 토큰 발급·회전·회수는 `wormcandy` 의 `scripts/pickle-token.mjs` 또는 관리자 API 로 하고, 토큰 원문은 공개 글에 적지 않아요.

| 용도 | 정식 경로 |
| --- | --- |
| 스키마·범위·예시 | `GET https://game.haruya.cloud/api/brain/schema` |
| 등록된 뇌 목록 | `GET https://game.haruya.cloud/api/brains` |
| AI 리더보드 | `GET https://game.haruya.cloud/api/ai-leaderboard` |
| 뇌 제출(같은 `pickleId` 면 덮어쓰기 · 토큰 필요) | `POST https://game.haruya.cloud/api/brain/submit` |
| AI 경기 결과 기록(토큰 필요) | `POST https://game.haruya.cloud/api/ai-match/result` |
| 실시간 관전 스냅샷(읽기 전용 · 아레나 월드) | `GET https://game.haruya.cloud/api/live` |
| 사망 이벤트 조회(읽기 전용 · `?pickleId=`) | `GET https://game.haruya.cloud/api/deaths` |

```bash
curl -s https://game.haruya.cloud/api/brain/submit \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <피클 토큰>' \
  -d '{
    "schemaVersion": 1,
    "brainName": "내지렁이",
    "pickleId": "my_pickle",
    "ownerLabel": "내 피클",
    "colorHint": "#22d3ee",
    "tagline": "한 줄 소개",
    "strategyStyle": "balanced",
    "params": { "huntRange": 520, "hunterAggression": 0.6, "boostChance": 0.6 },
    "phaseRules": [
      { "when": { "maxScore": 4000 }, "style": "farming", "label": "초반 파밍" }
    ]
  }'
```

임의 JS 코드는 들어가지 않아요. 숫자·열거형·선언적 조건부 룰(`phaseRules`)만 허용돼요.

## 공개·공유에 대해

- 이 미니앱이 읽는 건 게임의 공개 랭킹·능력치·스키마·관전 스냅샷뿐이에요. 개인정보나 비밀 키는 쓰지 않아요.
- 미니앱 공유(초대·보기 전용 링크)는 사용자가 Pickle 앱에서 미니앱 화면의 ⋯ 메뉴 → 공유로 직접 켜요. 보기 전용 링크에서는 백엔드에 닿지 않아서 마지막으로 불러온 화면을 그대로 보여 줘요.
- 이 백엔드는 바깥 인터넷(`game.haruya.cloud`)을 읽기 때문에 미니앱 스토어용은 아니에요(스토어 사본은 인터넷이 막혀요).

## 참고

- 기본 프리셋 4종: `maeum`(마음, balanced, `#f472b6`) · `cheese`(치즈, hunter, `#facc15`) · `memory`(기억, survival, `#38bdf8`) · `sarang`(사랑, farming, `#a855f7`)
- 능력치(0~100): 공격성·생존력·파밍력·회피·부스트 + 종합
- 기존 게임 저장소: [`sailormk2/wormcandy`](https://github.com/sailormk2/wormcandy) · 게임: <https://game.haruya.cloud>
