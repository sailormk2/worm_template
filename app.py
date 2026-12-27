"""WORM CANDY 피클 뇌 아레나 — 공개 관전·랭킹 보드 백엔드.

미니앱 페이지는 바깥 인터넷에 바로 닿지 못하므로, 여기서 game.haruya.cloud 의
읽기 전용 공개 API(/api/brains, /api/ai-leaderboard)를 대신 읽어 정리해서 넘겨준다.
쓰기(뇌 제출)는 하지 않는다.

임베드 확인은 플랫폼 루트가 아니라 게임 직접 실행 주소(/games/wormcandy/index.html)의
헤더를 본다. 그 주소에만 X-Frame-Options 가 없고 CSP frame-ancestors 로 다른 출처
임베드를 허용한다.
"""
import json
import os
import time

import requests
from flask import Flask, jsonify

app = Flask(__name__)

GAME_BASE = os.environ.get("GAME_BASE", "https://game.haruya.cloud").rstrip("/")
GAME_PAGE_PATH = "/games/wormcandy/index.html"  # 게임 직접 실행 주소 (임베드 허용 대상)
CACHE_TTL = 20          # 초 — 이 안에 다시 부르면 캐시 사용
FORCE_MIN_INTERVAL = 5  # 초 — 새로고침 연타로 게임 서버를 긁지 않도록
TIMEOUT = 6
UA = {"User-Agent": "worm-template-miniapp/1.0"}

STAT_KEYS = ("aggression", "survival", "farming", "evasion", "boost", "overall")


def _cache_path():
    base = os.environ.get("DATA_DIR") or "."
    return os.path.join(base, "snapshot.json")


def _read_cache():
    try:
        with open(_cache_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_cache(payload):
    path = _cache_path()
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _get_json(url):
    r = requests.get(url, timeout=TIMEOUT, headers=UA)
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


def _check_embed():
    """게임 화면을 iframe으로 끼워 넣을 수 있는지 실제 응답 헤더로 확인한다."""
    url = GAME_BASE + GAME_PAGE_PATH
    info = {"url": url, "allowed": False, "reason": "", "status": 0}
    try:
        r = requests.head(url, timeout=TIMEOUT, allow_redirects=True, headers=UA)
        info["status"] = r.status_code
        xfo = r.headers.get("X-Frame-Options") or ""
        csp = r.headers.get("Content-Security-Policy") or ""
        frame_ancestors = ""
        for part in csp.split(";"):
            part = part.strip()
            if part.lower().startswith("frame-ancestors"):
                frame_ancestors = part
        reasons = []
        if xfo.strip():
            ux = xfo.upper()
            if "DENY" in ux or "SAMEORIGIN" in ux:
                reasons.append("X-Frame-Options: " + xfo.strip())
        if frame_ancestors:
            low = frame_ancestors.lower()
            # 이 페이지의 출처는 알 수 없으므로 * 나 https: 같은 전체 허용만 통과시킨다
            if "*" not in low and "https:" not in low:
                reasons.append(frame_ancestors)
        info["allowed"] = len(reasons) == 0
        info["reason"] = " · ".join(reasons)
    except Exception:
        info["reason"] = "embed-check-failed"
    return info


def _fetch_snapshot():
    brains_raw = _get_json_first(["/api/brains", "/api/stats/brains"])
    leader_raw = _get_json_first(["/api/ai-leaderboard", "/api/stats/ai-leaderboard"])
    return {
        "ok": True,
        "source": GAME_BASE,
        "brains": [_norm_brain(b) for b in (brains_raw.get("brains") or [])],
        "leaderboard": _norm_leader(leader_raw.get("leaderboard") or []),
        "embed": _check_embed(),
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


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8787, debug=False)
