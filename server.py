#!/usr/bin/env python3
"""Taiwan Forum MCP v0.3.2. Legal public sources only, zero dependencies.
- PTT: official Atom feed https://www.ptt.cc/atom/{board}.xml (keyword filter)
- Dcard: public JSON API https://www.dcard.tw/service/api/v2/search/posts
- Bahamut: public board page https://forum.gamer.com.tw/B.php?bsn={id} (keyword filter)
- Mobile01: public search page (often 403; classified honestly)
No login, no posting, no captcha bypass, no proxy rotation.
Note: forums block datacenter IPs with 403. This MCP is stdio: it runs on the
user's own machine (residential IP), where these public endpoints work.
"""
import sys, json, re, html, time, hashlib, hmac, ipaddress, urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; TaiwanForumMCP/0.3.2)"
CACHE={}; LAST={}; TTL=300; MIN_INTERVAL=2.0
# Per-source circuit breaker: 3 consecutive blocked/error results open the
# circuit for 15 minutes; after that one half-open probe is allowed through.
# While open we do not touch the source at all (no retry, no proxy bypass).
CIRCUIT={}; CIRCUIT_FAILURE_THRESHOLD=3; CIRCUIT_OPEN_SECONDS=900

def _circuit_state(source, now=None):
    now = time.time() if now is None else now
    c = CIRCUIT.setdefault(source, {"failures": 0, "open_until": 0.0})
    if c["open_until"] > now:
        return {"state": "open", "consecutive_failures": c["failures"],
                "retry_after_seconds": int(c["open_until"] - now) + 1}
    if c["failures"] >= CIRCUIT_FAILURE_THRESHOLD:
        return {"state": "half_open", "consecutive_failures": c["failures"],
                "retry_after_seconds": 0}
    return {"state": "closed", "consecutive_failures": c["failures"],
            "retry_after_seconds": 0}

def _circuit_record(source, ok, now=None):
    now = time.time() if now is None else now
    c = CIRCUIT.setdefault(source, {"failures": 0, "open_until": 0.0})
    if ok:
        c["failures"] = 0; c["open_until"] = 0.0
    else:
        c["failures"] += 1
        if c["failures"] >= CIRCUIT_FAILURE_THRESHOLD:
            c["open_until"] = now + CIRCUIT_OPEN_SECONDS
    return _circuit_state(source, now)
SOURCES = {
    "ptt": {"name": "PTT", "tool": "search_ptt_posts", "method": "official_atom_feed"},
    "dcard": {"name": "Dcard", "tool": "search_dcard_posts", "method": "public_json_api"},
    "bahamut": {"name": "巴哈姆特", "tool": "search_bahamut_posts", "method": "public_board_page"},
    "mobile01": {"name": "Mobile01", "tool": "search_mobile01_posts", "method": "public_search_page"},
}

def build_url(source, query, board=None, limit=10):
    q = urllib.parse.quote(query or "")
    if source == "ptt":
        b = urllib.parse.quote(board or "Gossiping", safe="")
        return f"https://www.ptt.cc/atom/{b}.xml"
    if source == "dcard":
        return f"https://www.dcard.tw/service/api/v2/search/posts?query={q}&limit={limit}"
    if source == "bahamut":
        bsn = urllib.parse.quote(str(board or "36730"), safe="")
        return f"https://forum.gamer.com.tw/B.php?bsn={bsn}"
    if source == "mobile01":
        return f"https://www.mobile01.com/search.php?query={q}"
    raise ValueError(source)

ALLOWED_HOSTS={"www.ptt.cc","www.dcard.tw","forum.gamer.com.tw","www.mobile01.com"}
def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=15) as r:
        final=r.geturl(); host=urllib.parse.urlparse(final).hostname
        if urllib.parse.urlparse(final).scheme!="https" or host not in ALLOWED_HOSTS:
            raise ValueError(f"unexpected redirect host {host}")
        body=r.read(2_000_001)
        if len(body)>2_000_000: raise ValueError("response too large")
        return body.decode("utf-8", "ignore"), final, r.status

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def match(query, *texts):
    if not query:
        return True
    q = query.lower()
    return any(q in (t or "").lower() for t in texts)

def parse_ptt_atom(body, query, limit=10):
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(body)
    out = []
    for e in root.findall("a:entry", ns):
        title = clean(e.findtext("a:title", "", ns))
        link_el = e.find("a:link", ns)
        url = link_el.get("href") if link_el is not None else ""
        content = clean(e.findtext("a:content", "", ns))
        if not match(query, title, content):
            continue
        out.append({"id": hashlib.sha1(url.encode()).hexdigest()[:12], "title": title, "url": url, "source": "ptt",
                    "board": (url.split("/bbs/")[1].split("/")[0] if "/bbs/" in url else ""), "author": clean(e.findtext("a:author/a:name", "", ns)), "excerpt": content[:200],
                    "published_at": e.findtext("a:published", "", ns) or e.findtext("a:updated", "", ns)})
        if len(out) >= limit:
            break
    return out

def parse_dcard_json(body, query, limit=10):
    data = json.loads(body)
    out = []
    for p in data if isinstance(data, list) else []:
        if not isinstance(p, dict): continue
        alias, pid = str(p.get("forumAlias", "")), p.get("id")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", alias) or not isinstance(pid, int): continue
        if not match(query, p.get("title",""), p.get("excerpt","")): continue
        out.append({"id": f"dcard-{pid}", "title": clean(p.get("title", "")), "source": "dcard",
                    "url": f"https://www.dcard.tw/f/{alias}/p/{pid}",
                    "forum": p.get("forumName", ""), "published_at": p.get("createdAt", ""),
                    "excerpt": clean(p.get("excerpt", ""))[:200]})
        if len(out) >= limit:
            break
    return out

def parse_html(source, body, base, query="", limit=10):
    out, seen = [], set()
    for href, title in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, re.I | re.S):
        t = clean(title)
        if len(t) < 6 or t in seen:
            continue
        if any(x in t for x in ["登入", "註冊", "首頁", "上一頁", "下一頁", "返回"]):
            continue
        url = urllib.parse.urljoin(base, html.unescape(href))
        if urllib.parse.urlparse(url).scheme not in ("https","http"): continue
        if urllib.parse.urlparse(url).hostname not in ALLOWED_HOSTS: continue
        if url in seen: continue
        if source == "bahamut" and "C.php" not in url and "Co.php" not in url:
            continue
        if source == "mobile01" and "topicdetail" not in url:
            continue
        if not match(query, t):
            continue
        seen.add(url)
        out.append({"id": hashlib.sha1(url.encode()).hexdigest()[:12], "title": t, "url": url, "source": source, "excerpt": "", "published_at": ""})
        if len(out) >= limit:
            break
    return out

PARSERS = {"ptt": parse_ptt_atom, "dcard": parse_dcard_json}

def search(source, query, board=None, limit=10):
    if not isinstance(query,str) or not query.strip() or len(query)>200: raise ValueError("query must be 1-200 chars")
    query=query.strip()
    if isinstance(limit,bool) or not isinstance(limit,int): raise ValueError("limit must be integer")
    limit = max(1, min(limit, 20))
    if source=="ptt" and board is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",str(board)): raise ValueError("invalid board")
    if source=="bahamut" and board is not None and not re.fullmatch(r"[0-9]{1,10}",str(board)): raise ValueError("invalid bsn")
    key=(source,query,board,limit); now=time.time()
    if key in CACHE and now-CACHE[key][0]<TTL:
        r=dict(CACHE[key][1]); r["cached"]=True; return r
    url = build_url(source, query, board, limit)
    ts = datetime.now(timezone.utc).isoformat()
    base = {"source": source, "query": query, "board": board, "search_url": url,
            "fetched_at": ts, "method": SOURCES[source]["method"], "cached": False,
            "experimental": source=="mobile01"}
    circuit = _circuit_state(source, now)
    if circuit["state"] == "open":
        return {**base, "status": "circuit_open", "count": 0, "items": [],
                "error": "circuit breaker open after repeated source failures",
                "retry": False, "retry_after_seconds": circuit["retry_after_seconds"],
                "circuit": circuit,
                "note": "此來源連續失敗已熔斷，期間不打來源。不要重試、不要換代理繞過；等 retry_after_seconds 後再查。"}
    wait=MIN_INTERVAL-(now-LAST.get(source,0))
    if wait>0: time.sleep(wait)
    LAST[source]=time.time()
    try:
        body, final, status = fetch(url)
        items = PARSERS[source](body, query, limit) if source in PARSERS else parse_html(source, body, final, query, limit)
        seen=set(); uniq=[]
        for it in items:
            if it.get("url") in seen: continue
            seen.add(it.get("url")); uniq.append(it)
        r={**base, "status": "ok" if uniq else "empty", "http_status": status, "count": len(uniq), "items": uniq,
           "retry": False, "note": "公開貼文，內容以原站為準。PTT/巴哈只查最新一頁，搜不到舊文。" if uniq else "來源有回應但無符合關鍵字（PTT/巴哈只查最新一頁）。不要自動重試。"}
    except urllib.error.HTTPError as e:
        blocked=e.code in (403,429)
        r={**base,"status":"blocked" if blocked else "error","http_status":e.code,"count":0,"items":[],
           "error":f"HTTP {e.code}","retry":False,"retry_after_seconds":3600 if blocked else 300,
           "note":"來源擋自動存取或限流。不要重試、不要換代理繞過；稍後再查或改用原站。" if blocked else "來源回應錯誤，不要立即重試。"}
    except Exception as e:
        r={**base,"status":"error","count":0,"items":[],"error":f"{type(e).__name__}: {e}","retry":False,"retry_after_seconds":300}
    r["circuit"] = _circuit_record(source, r["status"] in ("ok", "empty"))
    if r["status"] in ("ok","empty"):
        CACHE[key]=(time.time(),r)
        while len(CACHE)>128: CACHE.pop(next(iter(CACHE)))
    return r

def search_all(query, limit=5):
    results={src:search(src,query,None,limit) for src in ("ptt","dcard","bahamut")}
    return {"query":query,"fetched_at":datetime.now(timezone.utc).isoformat(),
            "sources":{k:{"status":v["status"],"count":v["count"],
                          "circuit":v.get("circuit")} for k,v in results.items()},
            "partial_failure":any(v["status"] not in ("ok","empty") for v in results.values()),
            "items":[it for v in results.values() for it in v["items"]],
            "note":"一站失敗會在 sources 標明，不假裝沒文章。Mobile01 實驗性不含在統一搜尋。"}

# --- Webhook security definition (spec only; NOT enabled in this version) ---
# No webhook is sent by this local free version. These helpers pin down the
# contract a future hosted/paid version must follow, and only after source
# authorization / legal review (see README compliance section):
# - Delivery: HTTPS POST only, TLS verification on, no redirects, 5s timeout,
#   response body capped/discarded, payload = title/url/source/timestamp only
#   (no full text, no author IP).
# - SSRF: validate_webhook_url() rejects non-HTTPS, credentials, fragments,
#   non-443 ports and literal private/loopback/link-local IPs. A hosted
#   sender must additionally resolve DNS at send time, reject private
#   results, and re-check on every retry (DNS-rebinding defence).
# - Signing: header X-Taiwan-Forum-Signature: t=<unix>,v1=<hex hmac-sha256>
#   over "<t>.<raw body>"; secret >= 32 bytes, per-subscription, rotatable
#   with an overlap window. Receivers reject timestamps >300s off.
# - Idempotency: Idempotency-Key is stable per (subscription, source, item);
#   receivers dedupe for >= 7 days and return 2xx for duplicates.
# - Retries: only on timeout/429/5xx, backoff 1m/5m/30m/2h, then dead-letter;
#   other 4xx stops delivery and disables the subscription after notice.
WEBHOOK_SIGNATURE_HEADER = "X-Taiwan-Forum-Signature"
WEBHOOK_TIMESTAMP_TOLERANCE = 300

def _webhook_secret_bytes(secret):
    raw = secret.encode() if isinstance(secret, str) else bytes(secret)
    if len(raw) < 32:
        raise ValueError("webhook secret must be at least 32 bytes")
    return raw

def validate_webhook_url(url):
    p = urllib.parse.urlparse(url or "")
    if p.scheme != "https" or not p.hostname:
        raise ValueError("webhook url must be https with a host")
    if p.username or p.password or p.fragment:
        raise ValueError("webhook url must not contain credentials or fragment")
    if p.port not in (None, 443):
        raise ValueError("webhook url port must be 443")
    host = p.hostname.lower()
    if host in ("localhost",) or host.endswith((".local", ".internal")):
        raise ValueError("webhook host must be public")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url  # DNS name: hosted sender must resolve+recheck at send time
    if not ip.is_global:
        raise ValueError("webhook host must be a public IP")
    return url

def sign_webhook(payload, secret, timestamp=None):
    raw = payload.encode() if isinstance(payload, str) else bytes(payload)
    t = int(time.time()) if timestamp is None else int(timestamp)
    sig = hmac.new(_webhook_secret_bytes(secret),
                   str(t).encode() + b"." + raw, hashlib.sha256).hexdigest()
    return f"t={t},v1={sig}"

def verify_webhook(payload, secret, header, now=None,
                   tolerance=WEBHOOK_TIMESTAMP_TOLERANCE):
    raw = payload.encode() if isinstance(payload, str) else bytes(payload)
    parts = dict(kv.split("=", 1) for kv in (header or "").split(",") if "=" in kv)
    try:
        t = int(parts["t"]); given = parts["v1"]
    except (KeyError, ValueError):
        return False
    now = int(time.time()) if now is None else int(now)
    if abs(now - t) > tolerance:
        return False
    expected = hmac.new(_webhook_secret_bytes(secret),
                        str(t).encode() + b"." + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, given)

def webhook_idempotency_key(subscription_id, source, item_id):
    return hashlib.sha256(
        f"{subscription_id}\x00{source}\x00{item_id}".encode()).hexdigest()

TOOLS = []
for src, meta in SOURCES.items():
    props = {"query": {"type": "string", "description": "搜尋關鍵字"},
             "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10}}
    if src == "ptt":
        props["board"] = {"type": "string", "description": "PTT看板英文名，預設Gossiping", "default": "Gossiping"}
    if src == "bahamut":
        props["board"] = {"type": "string", "description": "巴哈哈啦板bsn編號，預設36730", "default": "36730"}
    TOOLS.append({"name": meta["tool"],
                  "description": f"Search public {meta['name']} posts by keyword via {meta['method']}. Read-only, no login. Returns title, url, excerpt, published_at. PTT/Bahamut latest page only." + (" Experimental: often blocked." if src=="mobile01" else "") + " [alma-output-safety: compact]",
                  "inputSchema": {"type": "object", "properties": props, "required": ["query"]},
                  "annotations": {"readOnlyHint": True, "openWorldHint": True}, "_meta": {"alma/outputSafetyMode": "compact"}})

TOOLS.append({"name":"search_taiwan_forums","description":"Search PTT, Dcard and Bahamut public posts in one call with per-source status. Read-only, no login.",
 "inputSchema":{"type":"object","properties":{"query":{"type":"string"},"limit":{"type":"integer","minimum":1,"maximum":20,"default":5}},"required":["query"]},
 "annotations":{"readOnlyHint":True,"openWorldHint":True},"_meta":{"alma/outputSafetyMode":"compact"}})

def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}}, "serverInfo": {"name": "taiwan-forum-mcp", "version": "0.3.2"}}}
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc":"2.0","id":mid,"result":{}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        p = msg.get("params") or {}; name = p.get("name"); args = p.get("arguments") or {}
        if not isinstance(args,dict): return {"jsonrpc":"2.0","id":mid,"error":{"code":-32602,"message":"arguments must be object"}}
        if name=="search_taiwan_forums":
            if not str(args.get("query","")).strip():
                return {"jsonrpc":"2.0","id":mid,"error":{"code":-32602,"message":"query required"}}
            try: result=search_all(args["query"],args.get("limit",5))
            except ValueError as e: return {"jsonrpc":"2.0","id":mid,"error":{"code":-32602,"message":str(e)}}
            return {"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False)}],"structuredContent":result,"isError":result["partial_failure"] and not result["items"]}}
        src = next((k for k, v in SOURCES.items() if v["tool"] == name), None)
        if not src:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        if not str(args.get("query", "")).strip():
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "query required"}}
        try: result = search(src, args["query"], args.get("board"), args.get("limit", 10))
        except ValueError as e: return {"jsonrpc":"2.0","id":mid,"error":{"code":-32602,"message":str(e)}}
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "structuredContent": result, "isError": result["status"] in ("error","blocked","circuit_open")}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found {method}"}}
    return None

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle(json.loads(line))
        except Exception as e:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}}
        if resp:
            print(json.dumps(resp, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
