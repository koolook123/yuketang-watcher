"""浏览器一键绑定：会话管理 + 抓包结果分析 + 配置生成。"""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .paths import project_root

CHROME_CANDIDATES = [
    os.getenv("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

TYPE_HINTS = {
    "homework": ["homework", "作业", "task", "assignment"],
    "exercise": ["exercise", "习题", "quiz", "practice", "question"],
    "discussion": ["discussion", "讨论", "topic", "comment"],
}

# 平台字段 -> 程序字段。按优先级匹配。
FIELD_CANDIDATES = {
    "id": ["id", "taskid", "homeworkid", "exerciseid", "discussionid", "uuid"],
    "title": ["title", "name", "subject", "taskname", "homeworkname"],
    "course": ["course", "coursename", "coursename", "classname", "coursetitle"],
    "publisher": ["publisher", "teacher", "teachername", "creator", "author", "username"],
    "published_at": ["published_at", "createtime", "createdat", "createtime", "time", "publishtime", "updatetime"],
    "url": ["url", "detailurl", "link", "href"],
    "preview": ["preview", "content", "desc", "description", "text", "summary"],
}


def _sessions_dir() -> Path:
    p = project_root() / "data" / "bind_sessions"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _session_dir(sid: str) -> Path:
    return _sessions_dir() / sid


def _read(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def has_chrome() -> bool:
    return any(p and os.path.exists(p) for p in CHROME_CANDIDATES)


def has_playwright() -> bool:
    try:
        r = subprocess.run(
            ["node", "-e", "require.resolve('playwright')"],
            cwd=str(project_root()), capture_output=True, timeout=10,
        )
        return r.returncode == 0
    except Exception:
        return False


def start_session(start_url: str = "https://www.yuketang.cn/", timeout_ms: int = 600000) -> dict:
    sid = uuid.uuid4().hex[:12]
    d = _session_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    _write(d / "control.json", {"stop": False})
    _write(d / "state.json", {"phase": "starting", "message": "正在打开浏览器…", "captured": 0})

    script = project_root() / "src" / "yuketang_watch" / "bind_capture.cjs"
    log = open(d / "capture.log", "wb")
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS |
             subprocess.CREATE_NO_WINDOW | 0x08000000) if sys.platform == "win32" else 0
    p = subprocess.Popen(
        ["node", str(script), str(d), start_url, str(timeout_ms)],
        cwd=str(project_root()), stdout=log, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True,
    )
    _write(d / "meta.json", {"sid": sid, "pid": p.pid, "start_url": start_url, "started": int(time.time())})
    return {"sid": sid, "pid": p.pid, "state": _read(d / "state.json", {})}


def session_status(sid: str) -> dict:
    d = _session_dir(sid)
    if not d.exists():
        return {"exists": False}
    state = _read(d / "state.json", {})
    captured = _read(d / "captured.json", [])
    meta = _read(d / "meta.json", {})
    return {
        "exists": True,
        "sid": sid,
        "state": state,
        "count": len(captured or []),
        "preview": [
            {"method": c.get("method"), "url": c.get("url", "")[:160], "status": c.get("status"),
             "lists": c.get("lists", [])[:2]}
            for c in (captured or [])[-40:]
        ],
        "start_url": meta.get("start_url"),
    }


def stop_session(sid: str) -> dict:
    d = _session_dir(sid)
    if not d.exists():
        return {"ok": False, "error": "会话不存在"}
    _write(d / "control.json", {"stop": True})
    return {"ok": True}


def _score_endpoint(captured: dict) -> float:
    score = 0.0
    url = captured.get("url", "").lower()
    for typ, hints in TYPE_HINTS.items():
        for h in hints:
            if h.lower() in url:
                score += 1
                break
    for lst in captured.get("lists", []):
        score += min(3.0, lst.get("score", 0) * 0.5)
    if captured.get("status") == 200:
        score += 0.5
    return score


def guess_type(url: str) -> str:
    u = url.lower()
    for typ, hints in TYPE_HINTS.items():
        if any(h.lower() in u for h in hints):
            return typ
    return ""


def analyze(sid: str) -> dict:
    """从抓到的请求里挑出三类接口，生成配置草案。"""
    d = _session_dir(sid)
    captured = _read(d / "captured.json", []) or []
    candidates = [c for c in captured if c.get("status") == 200 and c.get("lists")]
    candidates.sort(key=_score_endpoint, reverse=True)

    endpoints = {}
    chosen = []
    used_hosts = {}
    for c in candidates:
        typ = guess_type(c.get("url", ""))
        host = c.get("host", "")
        # 每类最多选一条；如果 URL 里分不出类型，就按分数依次填到还没占的类型里
        if not typ:
            for t in ("homework", "exercise", "discussion"):
                if t not in endpoints:
                    typ = t
                    break
        if not typ or typ in endpoints:
            continue
        endpoints[typ] = c.get("path", "")
        used_hosts[typ] = host
        chosen.append(c)
        if len(endpoints) == 3:
            break

    # 从得分最高的候选里提取字段映射与列表路径
    field_map = {}
    list_path = "data.list"
    if chosen:
        best = chosen[0]
        for lst in best.get("lists", []):
            if lst.get("score", 0) > 0:
                list_path = lst.get("path") or list_path
                break
        all_keys = []
        for lst in best.get("lists", []):
            all_keys.extend([k.lower() for k in lst.get("sampleKeys", [])])
        for key, possibilities in FIELD_CANDIDATES.items():
            for p in possibilities:
                if p.lower() in all_keys:
                    field_map[key] = p
                    break

    # 从抓到的请求头里提取登录态
    auth = {}
    headers = {}
    for c in captured:
        h = c.get("headers") or {}
        for k, v in (c.get("auth") or {}).items():
            auth.setdefault(k, v)
        # 保留有用的通用请求头，去掉浏览器自动生成的噪音
        for k, v in h.items():
            kl = k.lower()
            if kl in ("authorization", "cookie", "token", "x-token", "accesstoken", "content-type", "referer", "user-agent"):
                headers.setdefault(k, v)

    token = ""
    for k in ("authorization", "token", "x-token", "accesstoken", "access-token", "cookie", "sessionid"):
        if k in auth:
            token = auth[k]
            if k == "authorization" and token.lower().startswith("bearer "):
                token = token[7:]
            break

    hosts = list(dict.fromkeys([h for h in used_hosts.values() if h]))
    base_url = hosts[0] if len(hosts) == 1 else (hosts[0] if hosts else "")

    draft = {
        "collector": {
            "mode": "http" if endpoints else "mock",
            "base_url": base_url,
            "headers": headers,
            "endpoints": {
                "homework": endpoints.get("homework", ""),
                "exercise": endpoints.get("exercise", ""),
                "discussion": endpoints.get("discussion", ""),
            },
            "list_path": list_path,
            "field_map": field_map,
        },
        "token": token,
    }
    return {
        "draft": draft,
        "endpoints_found": endpoints,
        "field_map": field_map,
        "list_path": list_path,
        "token_found": bool(token),
        "base_url": base_url,
        "candidates": [
            {"method": c.get("method"), "url": c.get("url", "")[:200],
             "lists": c.get("lists", [])[:2], "score": round(_score_endpoint(c), 2)}
            for c in candidates[:12]
        ],
    }


def apply(sid: str) -> dict:
    """把分析出的配置草案写入生效配置。"""
    from .settings import effective, save_draft, apply_draft
    result = analyze(sid)
    d = result["draft"]
    current = effective()
    # 只覆盖采集相关配置，不动频率/时段/渠道
    current["collector"] = d["collector"]
    if d.get("token"):
        current["token"] = d["token"]
    save_draft(current)
    applied = apply_draft()
    return {
        "ok": bool(result["endpoints_found"]),
        "endpoints_found": result["endpoints_found"],
        "mode": applied.get("collector", {}).get("mode"),
    }


def list_sessions() -> list:
    out = []
    for d in sorted(_sessions_dir().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir():
            out.append(session_status(d.name))
    return out[:10]
