"""WORM CANDY 피클 뇌 아레나 — 공개 관전·랭킹 보드 백엔드.

미니앱 페이지는 바깥 인터넷에 바로 닿지 못하므로, 여기서 game.haruya.cloud 의
읽기 전용 공개 API(/api/brains, /api/ai-leaderboard, /api/live)를 대신 읽어 정리해서 넘겨준다.
쓰기(뇌 제출)는 하지 않는다.

- /api/load, /api/refresh : 뇌 목록·능력치·AI 리더보드 (20초 캐시)
- /api/live              : 관전 캔버스용 실시간 스냅샷 (아주 짧은 파일 캐시 — 백엔드는 요청마다 새로 뜬다)
                            게임 서버의 /api/live(실패 시 게이트웨이 별칭 /api/stats/live)를 읽어
                            세그먼트를 솎아내고(≤96개/마리) 응답 크기를 192KB 아래로 묶는다.
"""
import json
import os
import time

import requests
from flask import Flask, jsonify

app = Flask(__name__)

GAME_BASE = os.environ.get("GAME_BASE", "https://game.haruya.cloud").rstrip("/")
CACHE_TTL = 20          # 초 — 이 안에 다시 부르면 캐시 사용
FORCE_MIN_INTERVAL = 5  # 초 — 새로고침 연타로 게임 서버를 긁지 않도록
TIMEOUT = 6
LIVE_TIMEOUT = 3        # 초 — 관전 스냅샷은 빠르게 포기
LIVE_CACHE_TTL = 0.18   # 초 — 겹쳐 들어온 관전 요청이 같은 스냅샷을 쓰도록 하는 파일 캐시
UA = {"User-Agent": "worm-template-miniapp/1.0"}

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
LIVE_MAX_PLAYERS = 24
LIVE_MAX_SEGMENTS = 96
LIVE_RECENT_DEATHS = 8


def _data_dir():
    base = os.environ.get("DATA_DIR") or "."
    return base


def _cache_path():
    return os.path.join(_data_dir(), "snapshot.json")


def _live_cache_path():
    return os.path.join(_data_dir(), "live.json")


def _read_json_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json_file(path, payload):
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = "%s.%d.tmp" % (path, os.getpid())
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


def _get_json(url, timeout=TIMEOUT):
    r = requests.get(url, timeout=timeout, headers=UA)
    r.raise_for_status()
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
            clean_stats[k] = int(round(float(stats.get(k, 0))))
        except Exception:
            clean_stats[k] = 0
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


def _int(v, default=0):
    return int(round(_num(v, default)))


def _opt_text(v, limit=24):
    if v is None:
        return None
    s = str(v).strip()
    return s[:limit] if s else None


def _downsample_segments(segs, max_n):
    clean = []
    if isinstance(segs, list):
        for s in segs:
            if not isinstance(s, dict):
                continue
            clean.append({
                "x": _int(s.get("x")),
                "y": _int(s.get("y")),
                "radius": max(1, _int(s.get("radius"), 18)),
            })
    n = len(clean)
    if n <= max_n:
        return clean
    out = []
    for i in range(max_n):
        idx = int(round(i * (n - 1) / (max_n - 1)))
        out.append(clean[idx])
    return out


def _norm_live_player(p):
    return {
        "id": str(p.get("id") or "")[:40],
        "name": str(p.get("name") or "")[:24],
        "x": _int(p.get("x")),
        "y": _int(p.get("y")),
        "angle": round(_num(p.get("angle")), 3),
        "score": _int(p.get("score")),
        "kills": _int(p.get("kills")),
        "isBoosting": bool(p.get("isBoosting")),
        "dead": bool(p.get("dead")),
        "skinIndex": _int(p.get("skinIndex")),
        "isAI": bool(p.get("isAI")),
        "pickleId": _opt_text(p.get("pickleId"), 40),
        "brainName": _opt_text(p.get("brainName"), 24),
        "brainMode": _opt_text(p.get("brainMode"), 16),
        "deathCause": _opt_text(p.get("deathCause"), 16),
        "killedBy": _opt_text(p.get("killedBy"), 24),
        "killedById": _opt_text(p.get("killedById"), 40),
        "segments": _downsample_segments(p.get("segments"), LIVE_MAX_SEGMENTS),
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
        "killedById": _opt_text(d.get("killedById"), 40),
        "killedByPickleId": _opt_text(d.get("killedByPickleId"), 40),
    }


def _norm_live(raw):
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

    return {
        "ok": True,
        "ts": _int(raw.get("ts"), int(time.time() * 1000)),
        "arena": arena,
        "players": players,
        "recentDeaths": deaths,
    }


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


@app.get("/api/live")
def live():
    now = time.time()
    cached = _read_live_cache()
    if cached and isinstance(cached.get("data"), dict):
        age = now - float(cached.get("_fetchedAt") or 0)
        if 0 <= age < LIVE_CACHE_TTL:
            out = dict(cached["data"])
            out["cached"] = True
            return jsonify(out)
    try:
        data = _fetch_live()
        _write_live_cache({"_fetchedAt": now, "data": data})
        out = dict(data)
        out["cached"] = False
        return jsonify(out)
    except Exception:  # noqa: BLE001
        return jsonify({
            "ok": False,
            "error": "게임 서버의 실시간 관전 정보를 불러오지 못했어요",
            "ts": int(now * 1000),
            "arena": DEFAULT_ARENA,
            "players": [],
            "recentDeaths": [],
        })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8787, debug=False)
