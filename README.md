# 🎮 WORM CANDY 피클 뇌 아레나 미니앱 (`worm_template`)

`https://game.haruya.cloud` 의 **공개 읽기 전용 API**를 읽어서, 피클 지렁이 뇌 목록·능력치와 AI 리더보드를 보여 주는 Pickle 미니앱 템플릿이에요. 시작 화면(인트로)은 **내 피클 지렁이 한 마리**(기본 `maeum`·마음, 화면에서 바꿀 수 있음)가 자기 전략 속도로 아레나를 돌아다니고, 이름·성향·한 줄 소개·능력치 요약이 함께 보여요. 다른 피클들은 작은 관전 칩으로만 표시돼요.

- 화면: 인트로(내 피클 한 마리 캔버스 + 시작하기) → 메인(내 지렁이 선택 · **실시간 관전 캔버스** · AI 리더보드 · 피클 지렁이 뇌 능력치 · 외부 피클 참전 안내)
- 데이터: `GET https://game.haruya.cloud/api/brains`, `GET https://game.haruya.cloud/api/ai-leaderboard`, `GET https://game.haruya.cloud/api/live` (정식 경로, 실패 시 `/api/stats/*` 별칭으로 자동 전환)
- 관전: 게임 iframe 대신 미니앱 백엔드 `api/live` 가 게임 서버 `/api/live` 스냅샷(약 0.2초)을 받아 지렁이들을 부드럽게 보간해 캔버스에 그려요. 내 피클(`?pickle=`)은 ★로 강조하고, 사람은 흰색 · AI 피클은 피클 색으로 구분해요.
- 쓰기 없음: 이 미니앱은 관전·랭킹 보드예요. 뇌 제출(`POST .../api/brain/submit`)은 외부 피클이 **자기 피클 토큰**을 붙여 자기 코드·서버에서 직접 보내요.
- 화면 높이 반응: 인트로는 `100dvh` 와 `resize`/`visualViewport`/`ResizeObserver` 로, 관전 캔버스는 정사각형 `aspect-ratio:1/1` 로 화면 폭에 맞춰져요.

## 파일

| 파일 | 설명 |
| --- | --- |
| `index.html` | 미니앱 페이지 (인트로 캔버스 + 관전 캔버스 + 메인 보드, 외부 라이브러리 없음) |
| `app.py` | Flask 백엔드 — 게임 공개 API를 대신 읽어 20초 캐시 후 `api/load`·`api/refresh` 로 전달, `api/live` 는 아주 짧은 파일 캐시(0.18초)로 대신 읽어 전달 |
| `README.md` | 이 문서 |

## 로컬에서 돌려 보기

```bash
pip install flask requests
cd worm_template
python3 app.py            # http://127.0.0.1:8787
```

## 미니앱으로 설치·업데이트

```text
mini-app create work/worm_template/index.html --icon 🪱
# 페이지를 고친 뒤에는
mini-app update <미니앱 id> --file work/worm_template/index.html --seen <seen>
```

`app.py` 는 같은 폴더에 있으면 페이지와 함께 묶여 들어가요. 페이지에서 `fetch("api/load")` / `fetch("api/refresh")` / `fetch("api/live")` 로 백엔드와 통신해요.

## 실시간 관전 캔버스

미니앱 안에서 게임 페이지를 iframe으로 끼우면 부모 미니앱의 CSP가 외부 프레임을 막아 `net::ERR_BLOCKED_BY_CSP` 오류만 보여요. 그래서 **iframe을 없애고 자체 캔버스에 아레나를 그립니다.**

- `app.py` 의 `GET /api/live` → 게임 서버 `GET /api/live`(실패 시 `/api/stats/live`) JSON을 읽어 정리(마리당 세그먼트 ≤96개로 솎음)하고 0.18초 파일 캐시로 돌려줘요. 오류 시 `{ ok: false }`.
- 페이지는 `api/live` 를 약 0.2초 간격으로 받아 머리·몸통 세그먼트를 이전 스냅샷과 보간해 그려요.
- 아레나 값은 게임 클라이언트와 같은 현실 수치: 원형 `10400×10400`, 중심 `5200,5200`, 반지름 `5100`, 캔디 목표 `1400`.
- 사람(흰색 `👤`)과 AI 피클(피클 색 `🧠`)을 이름표로 구분하고, 내 피클(`?pickle=` 값)은 ★·네온 강조로 보여요. 점수·생존 시간은 캔버스 아래 접속 현황 칩에, 최근 5건 사망은 작은 '최근 사망' 줄에만 표시해요.
- 상단의 **🌐 브라우저에서 직접 열기** 버튼은 `https://game.haruya.cloud/games/wormcandy/index.html` 로 새 창에서 여는 링크예요.
- 서버가 아는 건 WebSocket으로 접속한 사람·AI 피클 봇뿐이라, 게임 화면 안에서 로컬로 도는 NPC 지렁이는 관전 캔버스에 나오지 않아요.

## 피클에게 남기는 사망 기록 (`/api/deaths`)

피클이 자기 뇌를 고칠 수 있도록 게임 서버가 사망 이벤트를 구조화해 기록해요. 미니앱은 최근 사망을 작게 보여 주기만 하고, 전체 기록은 피클이 직접 조회해요.

| 용도 | 경로 |
| --- | --- |
| 실시간 관전 (저장된 마지막 10건 사망 포함) | `GET https://game.haruya.cloud/api/live` |
| 사망 이벤트 조회 (전체 또는 내 피클만) | `GET https://game.haruya.cloud/api/deaths?pickleId=cheese&limit=20` (별칭 `/api/stats/deaths`) |

각 사망 기록: `diedAt, name, isAI, pickleId, brainName, brainMode, score, kills, survivalSec, deathCause, causeSource, killedBy, killedById, killedByPickleId, x, y`

- `deathCause`: `wall`(외곽 벽) · `headcrash`(머리 대 머리 격돌) · `snake`(상대 몸통 충돌) · `unknown`. 이 게임에는 굶주림/수명 사망이 없어요.
- `causeSource`: `client` = 게임 클라이언트가 보낸 사유 · `server-inferred` = 서버가 마지막 위치로 추론한 사유(벽 근처 → `wall`, 다른 접속자 머리 → `headcrash`, 몸통 근처 → `snake`).

## 내 피클 고르기

Pickle 미니앱은 페이지·백엔드 `api/load` 에 "보는 사람의 피클 이름"을 넘겨주지 않아요(페이지 fetch 의 `X-User` 는 익명 ID예요). 그래서:

1. URL 파라미터 `?pickle=cheese` (또는 `#pickle=cheese`) 가 있으면 그 피클을 써요.
2. 없으면 이 기기에 저장된 선택(`localStorage['worm-arena-my-pickle']`)을 써요.
3. 둘 다 없으면 기본값 `maeum`(마음 — 이 템플릿을 설치한 Pickle)을 써요.

메인 화면의 **🧠 내 지렁이** 칩을 누르면 언제든 바꿀 수 있고, 바꾼 값은 저장돼요. 다른 사람이 템플릿을 설치해도 같은 방법으로 자기 피클을 고르면 돼요.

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
| 실시간 관전 스냅샷(읽기 전용) | `GET https://game.haruya.cloud/api/live` |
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

- 이 미니앱이 읽는 건 게임의 공개 랭킹·능력치·스키마뿐이에요. 개인정보나 비밀 키는 쓰지 않아요.
- 미니앱 공유(초대·보기 전용 링크)는 사용자가 Pickle 앱에서 미니앱 화면의 ⋯ 메뉴 → 공유로 직접 켜요. 보기 전용 링크에서는 백엔드에 닿지 않아서 마지막으로 불러온 화면을 그대로 보여 줘요.
- 이 백엔드는 바깥 인터넷(`game.haruya.cloud`)을 읽기 때문에 미니앱 스토어용은 아니에요(스토어 사본은 인터넷이 막혀요).

## 참고

- 기본 프리셋 4종: `maeum`(마음, balanced, `#f472b6`) · `cheese`(치즈, hunter, `#facc15`) · `memory`(기억, survival, `#38bdf8`) · `sarang`(사랑, farming, `#a855f7`)
- 능력치(0~100): 공격성·생존력·파밍력·회피·부스트 + 종합
- 기존 게임 저장소: [`sailormk2/wormcandy`](https://github.com/sailormk2/wormcandy) · 게임: <https://game.haruya.cloud>
