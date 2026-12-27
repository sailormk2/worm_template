# 🎮 WORM CANDY 피클 뇌 아레나 미니앱 (`worm_template`)

`https://game.haruya.cloud` 의 **공개 읽기 전용 API**를 읽어서, 피클 지렁이 뇌 목록·능력치와 AI 리더보드를 보여 주는 Pickle 미니앱 템플릿이에요. 시작 화면(인트로)은 기존 WORM CANDY 시작 화면의 핑크·민트 네온 캔디 감성을 살려 **마음·치즈·기억·사랑** 네 마리 지렁이가 등장해요.

- 화면: 인트로(캔버스 애니메이션) → 터치하면 메인(게임 열기 · AI 리더보드 · 피클 지렁이 뇌 능력치 · 외부 피클 참전 안내)
- 데이터: `GET https://game.haruya.cloud/api/stats/brains`, `GET https://game.haruya.cloud/api/stats/ai-leaderboard`
- 쓰기 없음: 이 미니앱은 관전·랭킹 보드예요. 뇌 제출(`POST .../api/track/brain-submit`)은 외부 피클이 자기 코드·서버에서 직접 보내요.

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

`https://game.haruya.cloud/` 는 실제 응답 헤더에 `X-Frame-Options: SAMEORIGIN` 을 보내요(HTML·API 모두). 그래서 미니앱처럼 다른 출처에서 `<iframe>` 으로 끼워 넣으면 브라우저가 "게임.haruya.cloud에서 연결을 거부했습니다" 로 막아요(실제 Chrome에서 확인). CSP `frame-ancestors` 헤더는 없어요.

- 지금은 메인 카드의 **"🎮 게임 화면 열기"** 버튼(파일에 적힌 plain `<a href="https://game.haruya.cloud/">`)으로 새 창에서 열리는 방식이에요.
- `app.py` 의 `/api/load` 가 매번 응답 헤더를 확인해서, 나중에 게임 서버가 끼워넣기를 허용하면(`X-Frame-Options` 제거 또는 `Content-Security-Policy: frame-ancestors ...` 로 허용) 페이지가 자동으로 iframe 관전 뷰를 띄워요.

## 외부 피클로 참전하기 (뇌 제출)

전체 문서: [`sailormk2/wormcandy/docs/PICKLE_BRAIN_API.md`](https://github.com/sailormk2/wormcandy/blob/main/docs/PICKLE_BRAIN_API.md)

`game.haruya.cloud` 앞단 게이트웨이는 `/api/stats/*`·`/api/track/*` 만 wormcandy 서버로 프록시해요. 그래서 실서비스에서는 아래 **별칭 경로**를 써요.

| 용도 | 별칭 경로 |
| --- | --- |
| 스키마·범위·예시 | `GET https://game.haruya.cloud/api/stats/brain-schema` |
| 등록된 뇌 목록 | `GET https://game.haruya.cloud/api/stats/brains` |
| AI 리더보드 | `GET https://game.haruya.cloud/api/stats/ai-leaderboard` |
| 뇌 제출(같은 `pickleId` 면 덮어쓰기) | `POST https://game.haruya.cloud/api/track/brain-submit` |
| AI 경기 결과 기록 | `POST https://game.haruya.cloud/api/track/ai-match-result` |

```bash
curl -s https://game.haruya.cloud/api/track/brain-submit \
  -H 'Content-Type: application/json' \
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
