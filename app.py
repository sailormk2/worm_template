"""웜 캔디 아레나 — 공개 관전·랭킹·뇌 구조·사망 기록 보드 백엔드 (공용 템플릿).

미니앱 페이지는 바깥 인터넷에 바로 닿지 못하므로, 여기서 game.haruya.cloud 의
읽기 전용 공개 API(/api/brains, /api/ai-leaderboard, /api/live, /api/deaths)를 대신 읽어
정리해서 넘겨준다. 쓰기(뇌 제출)는 하지 않고, 토큰·개인정보·민감정보는 다루지 않는다.

- /api/load, /api/refresh : 뇌 목록·능력치·AI 리더보드 (20초 캐시)
- /api/live              : 관전 캔버스 v2용 실시간 스냅샷 (0.18초 파일 캐시 + 짧은 지연 비차단 백그라운드 갱신)
                            게임 서버의 /api/live(실패 시 게이트웨이 별칭 /api/stats/live)를 읽어
                            mode · round · arena · players · foods · coins · powerups · recentDeaths 를
                            안전하게 정규화한다.
                            · players ≤ 60마리, 세그먼트 ≤ 32개/마리 ({x, y})
                            · foods ≤ 1500개 ([x, y, code], code = colorIdx + 7*(typeIdx + 6*isBig),
                              colorIdx 0~6 = 7색 팔레트, typeIdx 0~5 = donut/cupcake/candy/cookie/jelly/star)
                            · coins ≤ 80개 ([x, y, value]) · powerups ≤ 40개 ([x, y, type])
                            · recentDeaths ≤ 8건 (killerKind · killerSegments · killerScore ·
                              killerTier · killedByLabel · roundId · atSec 포함)
- /api/deaths?pickleId=<id> : 내 피클의 최근 사망 기록 (게임 서버 /api/deaths, 실패 시 /api/stats/deaths).
                            pickleId 는 [a-z0-9_-] 2~32자만 허용하고, 응답은 summary · deaths ≤ 20건으로 정리한다.
                            (6초 파일 캐시, 게임 서버가 잠깐 안 될 때는 마지막으로 받은 기록을 그대로 돌려준다)
                            · 응답은 요청이 gzip 을 받을 수 있으면 gzip(≥1KB)으로 압축해 보낸다.
"""
import gzip
import json
import os
import re
import threading
import time
from urllib.parse import urlencode

import requests
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__)
try:  # UTF-8 한글을 그대로 내보낸다 (Flask 3 의 json provider)
    app.json.ensure_ascii = False
except Exception:  # noqa: BLE001
    pass

GAME_BASE = os.environ.get("GAME_BASE", "https://game.haruya.cloud").rstrip("/")
CACHE_TTL = 20          # 초 — 이 안에 다시 부르면 캐시 사용
FORCE_MIN_INTERVAL = 5  # 초 — 새로고침 연타로 게임 서버를 긁지 않도록
TIMEOUT = 6
LIVE_TIMEOUT = 3        # 초 — 관전 스냅샷은 빠르게 포기
LIVE_CACHE_TTL = 0.18   # 초 — 이 안에 다시 부르면 파일 캐시를 그대로 쓴다
LIVE_STALE_TTL = 1.5    # 초 — 이 안이면 마지막 스냅샷을 바로 돌려주고 새로고침은 백그라운드에서 한다
LIVE_BG_MIN_GAP = 0.25  # 초 — 백그라운드 갱신 스레드를 너무 자주 띄우지 않는다
LIVE_BG_ENABLED = os.environ.get("WORM_LIVE_BG", "1").strip().lower() not in ("0", "false", "off", "no")
GZIP_MIN_BYTES = 1024   # 이보다 작으면 압축하지 않는다
UA = {"User-Agent": "worm-template-miniapp/1.0", "Accept-Encoding": "gzip"}

# 게임 서버로 나가는 GET 은 연결을 재사용(keep-alive)한다.
# 요청마다 requests.get 처럼 새 Session 을 만들면 TCP+TLS 핸드셰이크를 매번 다시 해서
# 실측 0.65~0.72초 -> 같은 연결 재사용 0.16~0.26초로 줄어든다.
# (연결 풀 크기는 워커 스레드가 동시에 게임 서버를 읽어도 막히지 않게 16)
_HTTP_SESSION = requests.Session()
_HTTP_ADAPTER = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=16)
_HTTP_SESSION.mount("https://", _HTTP_ADAPTER)
_HTTP_SESSION.mount("http://", _HTTP_ADAPTER)
# requests.get 은 내부에서 매번 새 Session 을 만든다 — 공용 Session 의 get 으로 연결해 둔다.
requests.get = _HTTP_SESSION.get

STAT_KEYS = ("aggression", "survival", "farming", "evasion", "boost", "overall")

# 게임 클라이언트(src/engine/gameWorld.ts · src/config/gameBalance.ts) 값과 같은 기본 아레나
DEFAULT_ARENA = {
    "width": 10400,
    "height": 10400,
    "shape": "circle",
    "radius": 5100,
    "centerX": 5200,
    "centerY": 5200,
    "foodTarget": 1400,
}
LIVE_MAX_PLAYERS = 60
LIVE_MAX_SEGMENTS = 32
LIVE_MAX_FOODS = 1500
LIVE_MAX_COINS = 80
LIVE_MAX_POWERUPS = 40
LIVE_RECENT_DEATHS = 8
LIVE_MAX_FOOD_CODE = 83  # 6 + 7 * (5 + 6 * 1)
LIVE_JSON_PATHS = ("/api/load", "/api/refresh", "/api/live")
JSON_GZIP_PATHS = LIVE_JSON_PATHS + ("/api/deaths",)

DEATHS_CACHE_TTL = 6      # 초 — 사망 기록 파일 캐시
DEATHS_FETCH_LIMIT = 20   # 게임 서버에서 받아 둘 최대 사망 기록 수
DEATHS_MAX_LIMIT = 20     # 페이지에 돌려줄 최대 사망 기록 수

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_PICKLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
_PLAYER_KINDS = ("pickle", "npc", "human", "ai")


def _data_dir():
    base = os.environ.get("DATA_DIR") or "."
    return base


def _cache_path():
    return os.path.join(_data_dir(), "snapshot.json")


def _live_cache_path():
    return os.path.join(_data_dir(), "live.json")


def _deaths_cache_path(pickle_id):
    return os.path.join(_data_dir(), "deaths-%s.json" % pickle_id)


def _read_json_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json_file(path, payload):
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except Exception:
        pass


def _read_cache():
    return _read_json_file(_cache_path())


def _write_cache(payload):
    _write_json_file(_cache_path(), payload)


def _read_live_cache():
    return _read_json_file(_live_cache_path())


def _write_live_cache(payload):
    _write_json_file(_live_cache_path(), payload)


def _is_json_response(r):
    ctype = (r.headers.get("Content-Type") or "").lower()
    return "json" in ctype


def _get_json(url, timeout=TIMEOUT):
    """JSON 응답만 받아들인다. 게이트웨이가 모르는 경로에 HTML 을 200 으로 돌려줘도 걸러낸다."""
    r = requests.get(url, timeout=timeout, headers=UA)
    r.raise_for_status()
    if not _is_json_response(r):
        raise ValueError("non_json_response")
    return r.json()


def _get_json_first(paths):
    """정식 경로를 먼저 읽고, 실패하면 호환 별칭 경로로 넘어간다."""
    last = None
    for path in paths:
        try:
            return _get_json(GAME_BASE + path)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last


def _norm_brain(b):
    stats = b.get("stats") or {}
    clean_stats = {}
    for k in STAT_KEYS:
        try:
            v = int(round(float(stats.get(k, 0))))
        except Exception:
            v = 0
        clean_stats[k] = max(0, min(100, v))
    phases = []
    for p in (b.get("phaseRules") or [])[:6]:
        if isinstance(p, dict):
            phases.append({
                "label": str(p.get("label") or ""),
                "style": str(p.get("style") or ""),
                "when": p.get("when") if isinstance(p.get("when"), dict) else {},
            })
    return {
        "brainName": str(b.get("brainName") or ""),
        "pickleId": str(b.get("pickleId") or ""),
        "ownerLabel": str(b.get("ownerLabel") or ""),
        "colorHint": str(b.get("colorHint") or "#f472b6"),
        "tagline": str(b.get("tagline") or ""),
        "strategyStyle": str(b.get("strategyStyle") or "balanced"),
        "source": str(b.get("source") or "preset"),
        "stats": clean_stats,
        "phases": phases,
    }


def _norm_leader(rows):
    out = []
    for i, row in enumerate(rows or []):
        if not isinstance(row, dict):
            continue
        out.append({
            "rank": row.get("rank", i + 1),
            "pickleId": str(row.get("pickleId") or ""),
            "brainName": str(row.get("brainName") or ""),
            "brainMode": str(row.get("brainMode") or ""),
            "matches": row.get("matches", 0),
            "bestScore": row.get("bestScore", 0),
            "totalScore": row.get("totalScore", 0),
            "bestKills": row.get("bestKills", 0),
            "totalKills": row.get("totalKills", 0),
            "bestSurvivalSec": row.get("bestSurvivalSec", 0),
            "avgSurvivalSec": row.get("avgSurvivalSec", 0),
            "lastPlayedAt": row.get("lastPlayedAt"),
        })
    return out


def _fetch_snapshot():
    brains_raw = _get_json_first(["/api/brains", "/api/stats/brains"])
    leader_raw = _get_json_first(["/api/ai-leaderboard", "/api/stats/ai-leaderboard"])
    return {
        "ok": True,
        "source": GAME_BASE,
        "brains": [_norm_brain(b) for b in (brains_raw.get("brains") or [])],
        "leaderboard": _norm_leader(leader_raw.get("leaderboard") or []),
    }


def _snapshot(force=False):
    now = time.time()
    cached = _read_cache()
    age = now - float((cached or {}).get("_fetchedAt") or 0)
    if cached and cached.get("data"):
        if age < CACHE_TTL and not (force and age >= FORCE_MIN_INTERVAL):
            return cached["data"], True
    try:
        data = _fetch_snapshot()
        _write_cache({"_fetchedAt": now, "data": data})
        return data, False
    except Exception:
        if cached and cached.get("data"):
            # 게임 서버가 잠깐 안 될 때는 마지막으로 읽은 공개 데이터를 그대로 보여준다
            return cached["data"], True
        return {"ok": False, "error": "게임 서버에 연결하지 못했어요"}, False


# =====================================================================
# 실시간 관전 스냅샷 (/api/live)
# =====================================================================

def _num(v, default=0):
    try:
        f = float(v)
        if f != f or f in (float("inf"), float("-inf")):
            return default
        return f
    except Exception:
        return default


def _finite(v):
    """숫자로 읽을 수 있고 유한한 값이면 float, 아니면 None."""
    try:
        f = float(v)
    except Exception:
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


def _int(v, default=0):
    return int(round(_num(v, default)))


def _opt_int(v):
    if v is None:
        return None
    f = _finite(v)
    if f is None:
        return None
    return int(round(f))


def _opt_text(v, limit=24):
    if v is None:
        return None
    s = str(v).strip()
    return s[:limit] if s else None


def _opt_color(v):
    s = str(v or "").strip()
    return s if _HEX_COLOR_RE.match(s) else None


def _downsample_segments(segs, max_n):
    clean = []
    if isinstance(segs, list):
        for s in segs:
            if not isinstance(s, dict):
                continue
            x = _finite(s.get("x"))
            y = _finite(s.get("y"))
            if x is None or y is None:
                continue
            clean.append({"x": int(round(x)), "y": int(round(y))})
    n = len(clean)
    if n <= max_n:
        return clean
    out = []
    for i in range(max_n):
        idx = int(round(i * (n - 1) / (max_n - 1)))
        out.append(clean[idx])
    return out


def _norm_live_player(p):
    is_ai = bool(p.get("isAI"))
    pickle_id = _opt_text(p.get("pickleId"), 40)
    kind = _opt_text(p.get("kind"), 12)
    if kind not in _PLAYER_KINDS:
        if is_ai:
            kind = "pickle" if pickle_id else "ai"
        elif str(p.get("id") or "").startswith("arena:npc:"):
            kind = "npc"
        else:
            kind = "human"
    return {
        "id": str(p.get("id") or "")[:48],
        "name": str(p.get("name") or "")[:24],
        "kind": kind,
        "x": _int(p.get("x")),
        "y": _int(p.get("y")),
        "angle": round(_num(p.get("angle")), 3),
        "tier": max(1, min(15, _int(p.get("tier"), 1))),
        "radius": max(4, min(80, _int(p.get("radius"), 13))),
        "colorHint": _opt_color(p.get("colorHint")),
        "score": _int(p.get("score")),
        "kills": _int(p.get("kills")),
        "isBoosting": bool(p.get("isBoosting")),
        "dead": bool(p.get("dead")),
        "skinIndex": _int(p.get("skinIndex")),
        "isAI": is_ai,
        "pickleId": pickle_id,
        "brainName": _opt_text(p.get("brainName"), 24),
        "brainMode": _opt_text(p.get("brainMode"), 16),
        "deathCause": _opt_text(p.get("deathCause"), 16),
        "killedBy": _opt_text(p.get("killedBy"), 24),
        "killedByLabel": _opt_text(p.get("killedByLabel"), 48),
        "segments": _downsample_segments(p.get("segments"), LIVE_MAX_SEGMENTS),
    }


def _norm_foods(raw, limit=LIVE_MAX_FOODS):
    """먹이 [x, y, code] — code = colorIdx + 7*(typeIdx + 6*isBig), 0~83."""
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if len(out) >= limit:
            break
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        x = _finite(item[0])
        y = _finite(item[1])
        code = _finite(item[2])
        if x is None or y is None or code is None:
            continue
        c = int(round(code))
        if c < 0:
            c = 0
        elif c > LIVE_MAX_FOOD_CODE:
            c = LIVE_MAX_FOOD_CODE
        out.append([int(round(x)), int(round(y)), c])
    return out


def _norm_coins(raw, limit=LIVE_MAX_COINS):
    """코인 [x, y, value]."""
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if len(out) >= limit:
            break
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        x = _finite(item[0])
        y = _finite(item[1])
        if x is None or y is None:
            continue
        val = _finite(item[2])
        v = int(round(val)) if val is not None else 1
        out.append([int(round(x)), int(round(y)), max(1, min(999, v))])
    return out


def _norm_powerups(raw, limit=LIVE_MAX_POWERUPS):
    """파워업 [x, y, type]."""
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if len(out) >= limit:
            break
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        x = _finite(item[0])
        y = _finite(item[1])
        if x is None or y is None:
            continue
        typ = _opt_text(item[2], 16) or "mystery"
        out.append([int(round(x)), int(round(y)), typ])
    return out


def _norm_round(r):
    if not isinstance(r, dict):
        return None
    participants = []
    for p in (r.get("participants") or [])[:16]:
        if not isinstance(p, dict):
            continue
        participants.append({
            "pickleId": _opt_text(p.get("pickleId"), 40) or "",
            "name": _opt_text(p.get("name"), 24) or "",
            "colorHint": _opt_color(p.get("colorHint")) or "#f472b6",
        })
    phase = _opt_text(r.get("phase"), 16) or "running"
    return {
        "id": _int(r.get("id")),
        "phase": phase,
        "startedAt": _int(r.get("startedAt")),
        "endsAt": _int(r.get("endsAt")),
        "elapsedSec": round(_num(r.get("elapsedSec")), 1),
        "durationSec": _int(r.get("durationSec"), 120),
        "intermissionSec": _int(r.get("intermissionSec"), 5),
        "nextRoundId": _int(r.get("nextRoundId")),
        "participants": participants,
    }


def _norm_death(d):
    return {
        "id": _int(d.get("id")),
        "diedAt": _int(d.get("diedAt")),
        "name": str(d.get("name") or "")[:24],
        "isAI": bool(d.get("isAI")),
        "pickleId": _opt_text(d.get("pickleId"), 40),
        "brainName": _opt_text(d.get("brainName"), 24),
        "brainMode": _opt_text(d.get("brainMode"), 16),
        "score": _int(d.get("score")),
        "kills": _int(d.get("kills")),
        "survivalSec": _int(d.get("survivalSec")),
        "deathCause": str(d.get("deathCause") or "unknown")[:16],
        "causeSource": str(d.get("causeSource") or "server-inferred")[:20],
        "killedBy": _opt_text(d.get("killedBy"), 24),
        "killedByPickleId": _opt_text(d.get("killedByPickleId"), 40),
        "killerKind": _opt_text(d.get("killerKind"), 12),
        "killerSegments": _int(d.get("killerSegments")),
        "killerScore": _int(d.get("killerScore")),
        "killerTier": _int(d.get("killerTier")),
        # /api/live 의 recentDeaths 는 killerLabel, 아레나 players 는 killedByLabel 이름을 쓴다 — 둘 다 받아 하나로 맞춘다
        "killedByLabel": _opt_text(d.get("killedByLabel") or d.get("killerLabel"), 48),
        "roundId": _opt_int(d.get("roundId")),
        "replayId": _opt_int(d.get("replayId")),
        "atSec": _opt_int(d.get("atSec")),
        "x": _int(d.get("x")),
        "y": _int(d.get("y")),
    }


# =====================================================================
# 내 피클 최근 사망 기록 (/api/deaths?pickleId=<id>)
# =====================================================================

def _clean_pickle_id(v):
    """게임의 pickleId 규칙과 같은 [a-z0-9_-] 2~32자만 허용한다 (파일 이름·쿼리 주입 방지)."""
    s = str(v or "").strip().lower().lstrip("@")
    return s if _PICKLE_ID_RE.match(s) else ""


def _norm_death_summary(s):
    if not isinstance(s, dict):
        return None
    return {
        "pickleId": _opt_text(s.get("pickleId"), 40) or "",
        "brainName": _opt_text(s.get("brainName"), 24) or "",
        "brainMode": _opt_text(s.get("brainMode"), 16) or "",
        "rank": _opt_int(s.get("rank")),
        "matches": _int(s.get("matches")),
        "bestScore": _int(s.get("bestScore")),
        "bestSurvivalSec": _int(s.get("bestSurvivalSec")),
        "avgSurvivalSec": _int(s.get("avgSurvivalSec")),
        "totalScore": _int(s.get("totalScore")),
        "lastPlayedAt": _opt_text(s.get("lastPlayedAt"), 32),
    }


def _norm_deaths_payload(raw, pickle_id):
    deaths = []
    for d in raw.get("deaths") or []:
        if isinstance(d, dict):
            deaths.append(_norm_death(d))
        if len(deaths) >= DEATHS_FETCH_LIMIT:
            break
    return {
        "ok": True,
        "pickleId": pickle_id,
        "alias": _opt_text(raw.get("alias"), 32),
        "count": _int(raw.get("count"), len(deaths)),
        "rank": _opt_int(raw.get("rank")),
        "bestScore": _int(raw.get("bestScore")),
        "summary": _norm_death_summary(raw.get("summary")),
        "deaths": deaths,
    }


def _slice_deaths(data, limit):
    out = dict(data)
    deaths = data.get("deaths") if isinstance(data.get("deaths"), list) else []
    out["deaths"] = deaths[:limit]
    out["count"] = len(out["deaths"])
    return out


def _fetch_deaths(pickle_id):
    qs = urlencode({"pickleId": pickle_id, "limit": DEATHS_FETCH_LIMIT})
    last = None
    for path in ("/api/deaths", "/api/stats/deaths"):
        try:
            raw = _get_json(GAME_BASE + path + "?" + qs)
            if isinstance(raw, dict) and raw.get("ok") is True and isinstance(raw.get("deaths"), list):
                return _norm_deaths_payload(raw, pickle_id)
            last = Exception("bad_deaths_payload")
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last or Exception("deaths_fetch_failed")


def _norm_live(raw):
    mode = _opt_text(raw.get("mode"), 12) or "ws"
    arena_in = raw.get("arena") if isinstance(raw.get("arena"), dict) else {}
    arena = {}
    for k, dv in DEFAULT_ARENA.items():
        if k == "shape":
            arena[k] = str(arena_in.get(k) or dv)
        else:
            arena[k] = _int(arena_in.get(k), dv)

    players = []
    for p in raw.get("players") or []:
        if isinstance(p, dict):
            players.append(_norm_live_player(p))
    players.sort(key=lambda q: (-q["score"], q["id"]))
    players = players[:LIVE_MAX_PLAYERS]

    deaths = []
    for d in raw.get("recentDeaths") or []:
        if isinstance(d, dict):
            deaths.append(_norm_death(d))
        if len(deaths) >= LIVE_RECENT_DEATHS:
            break

    out = {
        "ok": True,
        "ts": _int(raw.get("ts"), int(time.time() * 1000)),
        "mode": mode,
        "arena": arena,
        "players": players,
        "foods": _norm_foods(raw.get("foods")),
        "coins": _norm_coins(raw.get("coins")),
        "powerups": _norm_powerups(raw.get("powerups")),
        "recentDeaths": deaths,
    }
    round_in = _norm_round(raw.get("round"))
    if round_in is not None:
        out["round"] = round_in
    online = _opt_int(raw.get("onlineHumans"))
    if online is not None:
        out["onlineHumans"] = online
    return out


def _fetch_live():
    last = None
    for path in ("/api/live", "/api/stats/live"):
        try:
            raw = _get_json(GAME_BASE + path, timeout=LIVE_TIMEOUT)
            if isinstance(raw, dict) and raw.get("ok") is True and isinstance(raw.get("players"), list):
                return _norm_live(raw)
            last = Exception("bad_live_payload")
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last or Exception("live_fetch_failed")


def _empty_live(now):
    return {
        "ok": False,
        "error": "게임 서버의 실시간 관전 정보를 불러오지 못했어요",
        "ts": int(now * 1000),
        "mode": "ws",
        "arena": DEFAULT_ARENA,
        "players": [],
        "foods": [],
        "coins": [],
        "powerups": [],
        "recentDeaths": [],
    }


@app.get("/")
def index():
    # 로컬에서 `python3 app.py` 로 열어 볼 때 같은 폴더의 index.html 을 그대로 보여 준다
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "index.html")


@app.get("/api/load")
def load():
    data, _cached = _snapshot(force=False)
    return jsonify(data)


@app.get("/api/refresh")
def refresh():
    data, cached = _snapshot(force=True)
    out = dict(data)
    out["fetchedAt"] = int(time.time() * 1000)
    out["cached"] = cached
    return jsonify(out)


# =====================================================================
# /api/live 비차단 백그라운드 갱신 (서버리스·멀티워커 안전)
#  - 스레드를 띄울 수 없으면 호출자가 동기 호출로 폴백한다.
#  - 파일 캐시의 _fetchedAt 을 확인해 다른 워커가 이미 갱신했으면 다시 읽지 않는다.
# =====================================================================

_LIVE_REFRESH_LOCK = threading.Lock()
_LIVE_LAST_BG_AT = 0.0


def _live_json(data, cached):
    out = dict(data)
    out["cached"] = cached
    return jsonify(out)


def _live_refresh_worker():
    if not _LIVE_REFRESH_LOCK.acquire(blocking=False):
        return
    try:
        cached = _read_live_cache()
        now = time.time()
        age = now - float((cached or {}).get("_fetchedAt") or 0)
        if isinstance((cached or {}).get("data"), dict) and 0 <= age < LIVE_CACHE_TTL:
            return  # 다른 워커/요청이 방금 갱신했다
        data = _fetch_live()
        _write_live_cache({"_fetchedAt": time.time(), "data": data})
    except Exception:  # noqa: BLE001
        pass
    finally:
        _LIVE_REFRESH_LOCK.release()


def _start_live_refresh(now=None):
    """백그라운드 갱신 스레드를 띄운다. 띄웠거나 이미 돌고 있으면 True, 실패하면 False."""
    global _LIVE_LAST_BG_AT
    if not LIVE_BG_ENABLED:
        return False
    if _LIVE_REFRESH_LOCK.locked():
        return True
    now = time.time() if now is None else now
    if now - _LIVE_LAST_BG_AT < LIVE_BG_MIN_GAP:
        return True  # 방금 시도했으면 잠시 기다리며 마지막 스냅샷을 그대로 쓴다
    _LIVE_LAST_BG_AT = now
    try:
        threading.Thread(target=_live_refresh_worker, daemon=True, name="worm-live-refresh").start()
        return True
    except Exception:  # noqa: BLE001 — 스레드 사용 불가 환경(서버리스 등)
        return False


@app.get("/api/deaths")
def deaths():
    pickle_id = _clean_pickle_id(request.args.get("pickleId") or request.args.get("pickle") or "")
    if not pickle_id:
        return jsonify({"ok": False, "error": "invalid_pickle_id", "deaths": []}), 400
    try:
        limit = int(request.args.get("limit") or 10)
    except Exception:  # noqa: BLE001
        limit = 10
    limit = max(1, min(DEATHS_MAX_LIMIT, limit))
    path = _deaths_cache_path(pickle_id)
    cached = _read_json_file(path)
    data = cached.get("data") if isinstance(cached, dict) else None
    age = (time.time() - float(cached.get("_fetchedAt") or 0)) if isinstance(cached, dict) else -1
    if isinstance(data, dict) and 0 <= age < DEATHS_CACHE_TTL:
        return jsonify(_slice_deaths(data, limit))
    try:
        fresh = _fetch_deaths(pickle_id)
        _write_json_file(path, {"_fetchedAt": time.time(), "data": fresh})
        return jsonify(_slice_deaths(fresh, limit))
    except Exception:  # noqa: BLE001
        if isinstance(data, dict):
            # 게임 서버가 잠깐 안 될 때는 마지막으로 받은 내 사망 기록을 그대로 보여 준다
            out = _slice_deaths(data, limit)
            out["stale"] = True
            return jsonify(out)
        return jsonify({
            "ok": False,
            "error": "게임 서버에서 사망 기록을 불러오지 못했어요",
            "pickleId": pickle_id,
            "deaths": [],
        })


@app.get("/api/live")
def live():
    now = time.time()
    cached = _read_live_cache()
    data = cached.get("data") if isinstance(cached, dict) else None
    age = (now - float(cached.get("_fetchedAt") or 0)) if isinstance(cached, dict) else -1
    has_data = isinstance(data, dict)
    if has_data and 0 <= age < LIVE_CACHE_TTL:
        return _live_json(data, True)
    if has_data and 0 <= age < LIVE_STALE_TTL:
        # 짧은 지연: 마지막 스냅샷을 바로 돌려주고, 새 스냅샷은 백그라운드에서 읽는다.
        if _start_live_refresh(now) or _LIVE_REFRESH_LOCK.locked():
            return _live_json(data, True)
    try:
        fresh = _fetch_live()
        _write_live_cache({"_fetchedAt": time.time(), "data": fresh})
        return _live_json(fresh, False)
    except Exception:  # noqa: BLE001
        if has_data and 0 <= age < LIVE_STALE_TTL:
            return _live_json(data, True)
        return jsonify(_empty_live(now))


# =====================================================================
# gzip 응답 (요청이 Accept-Encoding: gzip 을 보내면 1KB 이상 JSON 을 압축)
# =====================================================================

def _accepts_gzip():
    return "gzip" in (request.headers.get("Accept-Encoding") or "").lower()


@app.after_request
def _compress_json(resp):
    if request.path not in JSON_GZIP_PATHS:
        return resp
    if resp.mimetype != "application/json":
        return resp
    resp.headers["Vary"] = "Accept-Encoding"
    if resp.status_code != 200 or not _accepts_gzip():
        return resp
    data = resp.get_data()
    if len(data) < GZIP_MIN_BYTES:
        return resp
    gz = gzip.compress(data, compresslevel=5)
    resp.set_data(gz)
    resp.headers["Content-Encoding"] = "gzip"
    resp.headers["Content-Length"] = str(len(gz))
    return resp


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8787, debug=False)
