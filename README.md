# 🎮 WORM CANDY 피클 뇌 아레나 미니앱 (`worm_template`)

`https://game.haruya.cloud` 의 **공개 읽기 전용 API**를 읽어서, 피클 지렁이 뇌 목록·능력치와 AI 리더보드를 보여 주는 Pickle 미니앱 템플릿이에요. 시작 화면(인트로)은 **내 피클 지렁이 한 마리**(기본 `maeum`·마음, 화면에서 바꿀 수 있음)가 자기 전략 속도로 아레나를 돌아다니고, 이름·성향·한 줄 소개·능력치 요약이 함께 보여요. 다른 피클들은 작은 관전 칩으로만 표시돼요.

- 화면: 인트로(내 피클 한 마리 캔버스 + 시작하기) → 메인(내 지렁이 선택 · 게임 화면 임베드 · AI 리더보드 · 피클 지렁이 뇌 능력치 · 외부 피클 참전 안내)
- 데이터: `GET https://game.haruya.cloud/api/brains`, `GET https://game.haruya.cloud/api/ai-leaderboard` (정식 경로, 실패 시 `/api/stats/*` 별칭으로 자동 전환)
- 쓰기 없음: 이 미니앱은 관전·랭킹 보드예요. 뇌 제출(`POST .../api/brain/submit`)은 외부 피클이 **자기 피클 토큰**을 붙여 자기 코드·서버에서 직접 보내요.
- 화면 높이 반응: 인트로는 `100dvh` 와 `resize`/`visualViewport`/`ResizeObserver` 로, 게임 iframe 은 `dvh` 높이로 화면 높이 변화(통화 카드 접힘 등)에 바로 맞춰져요.

## 파일

| 파일 | 설명 |
| --- | --- |
| `index.html` | 미니앱 페이지 (인트로 캔버스 + 메인 보드, 외부 라이브러리 없음) |
| `app.py` | Flask 백엔드 — 게임 공개 API를 대신 읽어 20초 캐시 후 `api/load`·`api/refresh` 로 전달, iframe 임베드 가능 여부를 응답 헤더로 확인 |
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

`app.py` 는 같은 폴더에 있으면 페이지와 함께 묶여 들어가요. 페이지에서 `fetch("api/load")` / `fetch("api/refresh")` 로 백엔드와 통신해요.

## 게임 화면 임베드에 대해

플랫폼 루트(`https://game.haruya.cloud/`)는 `X-Frame-Options: SAMEORIGIN` 이라 다른 출처에서 못 끼워 넣어요. 대신 **게임 직접 실행 주소** `https://game.haruya.cloud/games/wormcandy/index.html` 은 `X-Frame-Options` 없이 `Content-Security-Policy: frame-ancestors * https: http:` 를 보내서 iframe 임베드가 허용돼요.

- 미니앱의 **🎮 게임 화면 열기** 링크와 iframe 대상은 모두 이 직접 주소를 써요.
- `app.py` 의 `/api/load` 가 매번 그 주소의 응답 헤더를 확인해 `embed.allowed` 를 계산하고, 허용되면 메인 화면에 게임을 iframe 으로 바로 띄워요.
- `app.py` 의 `GAME_PAGE_PATH` 값으로 대상 경로를 바꿀 수 있어요.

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
