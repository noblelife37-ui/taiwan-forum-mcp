# Taiwan Forum MCP（台灣論壇統一 MCP）

讓 AI agent 用一個工具搜尋台灣公開論壇貼文：PTT、Dcard、巴哈姆特、Mobile01。回傳乾淨 JSON（標題、連結、來源、查核時間），免金鑰、不用登入、不發文、不碰私人資料。

## Install（安裝）
```bash
uvx taiwan-forum-mcp
```
MCP client 設定（Claude Desktop / Cursor 等，貼進 mcpServers 設定）：
```json
{
  "mcpServers": {
    "taiwan-forum": {
      "command": "uvx",
      "args": ["taiwan-forum-mcp"]
    }
  }
}
```
或 `pip install taiwan-forum-mcp` 後 command 改 `"taiwan-forum-mcp"`、args `[]`。Python >=3.9，零依賴。

想收到後續批次監測／webhook 通知版的消息？到 [GitHub Issues](https://github.com/noblelife37-ui/taiwan-forum-mcp/issues/new/choose) 登記訂閱意願。

## Tools
- `search_ptt_posts(query, board="Gossiping", limit=10)`
- `search_dcard_posts(query, limit=10)`
- `search_bahamut_posts(query, limit=10)`
- `search_mobile01_posts(query, limit=10)`（experimental）
- `search_taiwan_forums(query, limit=5)`

## Run locally
```bash
python3 server.py
```
MCP stdio，零依賴（Python 3 標準函式庫）。

## Example
```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_ptt_posts","arguments":{"query":"Switch 2","board":"Gamesale","limit":5}}}
```

## Limits（誠實標示）
- 只做公開搜尋：PTT 官方 Atom、Dcard 公開 API、巴哈公開板頁、Mobile01 公開搜尋頁（experimental）。來源擋爬蟲、需 JS 渲染或改版時回 `empty`／`blocked`／`error`，不假裝有結果。
- 機房 IP 可能被來源擋（403），在自己電腦（住宅 IP）跑 stdio 是預期用法；被擋回 `blocked` 明講，不繞驗證、不換代理、不冒充瀏覽器。
- 尊重各站條款與 robots，低頻使用；不繞登入、不繞驗證碼。
<!-- mcp-name: io.github.noblelife37-ui/taiwan-forum-mcp -->

## Roadmap
免費版驗證安裝／呼叫量 → 批次關鍵字監測、webhook 通知（付費）。

## For AI agents
See `llms.txt`. Install: `uvx taiwan-forum-mcp` or `pip install taiwan-forum-mcp`. From source: clone https://github.com/noblelife37-ui/taiwan-forum-mcp and run `python3 server.py` as MCP stdio server.

## v0.2 被擋解法（2026-12-27）
- PTT 改官方 Atom feed `https://www.ptt.cc/atom/{board}.xml`；Dcard 改公開 JSON API `/service/api/v2/search/posts`；巴哈改公開哈啦板 `B.php?bsn=`；Mobile01 公開搜尋頁。
- 實測端點本身有效：2026-12-27 經搜尋爬蟲取得 PTT Gamesale Atom 真實新文、Dcard API 真實貼文 JSON、巴哈原神板真實主題列表。
- 本機房 IP 直連四站仍 403（論壇擋 datacenter IP）。此 MCP 是 stdio、在使用者自己電腦跑，住宅 IP 用公開端點即可；403 時回 `blocked_datacenter_ip` 明講，不繞驗證、不換代理、不冒充。
- Mobile01 連爬蟲也 403，是四站中最嚴，維持誠實標示。

## v0.3 五遍檢查後修必修（2026-12-27）
- 新增 `search_taiwan_forums` 統一搜尋，逐站 status、partial_failure，一站掛不假裝沒文章。
- 快取 300 秒、每站最小間隔 2 秒、去重、id/excerpt/published_at、錯誤 retry=false 附 retry_after。
- Mobile01 標 experimental，不含在統一搜尋（長期 403）。
- 條款：只回標題/連結/短摘錄，不回作者 IP、不存全文；Dcard 條款禁自動蒐集、PTT 非營利授權、Mobile01 轉載需同意——免費低頻個人使用，商業/託管/付費前須取得授權或法律確認。18禁內容以原站為準，使用者自行過濾。
- 競品：trend-pulse 免費 37 來源已含三站，本工具差異只在零依賴、單檔、繁中文件；免費驗安裝，不賣統一格式。
- 發現性：上架需 PyPI 套件（README 加 mcp-name 標記）→ 官方 Registry server.json（description ≤100 字）→ Glama 自動收錄；需使用者 GitHub/PyPI 帳號批准。
- 變現：免費驗 14 天 50 安裝/10 訂閱意願/3 付費預購，達不到降級引流；付費只考慮關鍵字 webhook 降噪，不賣查詢。

## Alma 設定範例
Alma：Settings → MCP Servers → 手動新增 stdio，貼上（路徑改成你的）：
```json
{"name":"taiwan-forum","command":"python3","args":["/path/to/taiwan-forum-mcp/server.py"],"env":{}}
```
工具帶 `_meta["alma/outputSafetyMode"]="compact"`，搜尋結果可被 Alma 壓縮省 context。

## v0.3.1 再檢查五次（2026-12-27）
協議 ping/參數驗證、回應 2MB 上限與跳轉主機白名單、Dcard 過濾與欄位消毒、PTT 作者/看板、快取上限 128、文件同步。

## Requirements / 輸入限制
- Python >=3.9（pyproject `requires-python`），零依賴、僅標準函式庫；其他 Python 版本未實測不宣稱相容。
- `query` 必填 1–200 字；`limit` 整數 1–20（超出自動夾到範圍，非整數回 JSON-RPC -32602）；PTT `board` 英數_- 1–64 字，巴哈 `board` 為 bsn 數字 1–10 位。
- 每站最小間隔 2 秒、快取 300 秒（上限 128 筆）、回應上限 2MB、跳轉主機白名單。統一搜尋三站串查，慢是已知取捨，換取不打爆來源。

## 錯誤格式範例（agent 不要自動重試）
單站被擋：MCP result `isError=true`，structuredContent 例：
```json
{"source":"dcard","status":"blocked","http_status":403,"count":0,"items":[],"error":"HTTP 403","retry":false,"retry_after_seconds":3600,"note":"來源擋自動存取或限流。不要重試、不要換代理繞過；稍後再查或改用原站。"}
```
- `status`：`ok` 有結果／`empty` 來源有回應但無符合（不是被擋）／`blocked` 403/429／`error` 其他失敗。`empty` 的 isError=false，`blocked`/`error` 為 true，靠 status 區分，不要只看 isError。
- 參數錯誤回 JSON-RPC error code -32602；未知 method -32601；JSON 解析失敗 -32700。
- 統一搜尋 `partial_failure=true` 且 items 為空才 isError=true；一站掛在 `sources` 逐站標 status，不回空陣列假裝沒文章。

## Mobile01 限制（experimental）
- 長期 403（連搜尋爬蟲也擋），不含在 `search_taiwan_forums` 統一搜尋；單獨呼叫多半回 blocked，這是預期行為不是 bug。
- 無官方 API、靠公開搜尋頁解析，改版即壞；不保證可用，隨時可能移除此工具。

## 合規定位（講死，不靠免責）
- 本工具本質是自動存取公開頁面，README 的說明不能免除使用者或發布者依各站條款、著作權、個資法應負的責任；不宣稱「寫了免責就沒事」。
- 定位僅限：免費、個人、低頻、唯讀查詢公開貼文的標題/連結/短摘錄；不登入、不發文、不繞驗證碼、不換代理、不存全文、不回作者 IP。
- 已知條款風險：Dcard 條款禁自動蒐集、PTT 內容非營利授權、Mobile01 轉載需同意、巴哈無 API 解析商業轉售風險最高。
- 商業、託管、付費、批次監測/webhook 變現前，必須先取得各站授權或法律確認；未取得前不做付費版、不託管代跑。免費驗證不等於商業授權。
- 18 禁與刪文內容以原站為準；快取 300 秒內可能殘留已刪文標題，使用者自行過濾，勿再散布。
- 發布權責：發布者為 GitHub `noblelife37-ui`／PyPI `muuuuuaxti` 帳號持有者本人，文案與授權條款經本人批准發布，帳號持有者對上架內容與各站條款負責。

## v0.3.2 Nina 必修 1–3（2026-12-27）：文件／熔斷／webhook 安全定義

### 1. 文件：覆蓋、更新頻率、已知限制、錯誤碼
- 覆蓋：PTT 官方 Atom（單一看板最新約 20 篇，關鍵字只過濾這頁，搜不到舊文）；Dcard 公開搜尋 API；巴哈公開哈啦板最新一頁（關鍵字只過濾標題）；Mobile01 experimental、不含統一搜尋。回傳標題/連結/短摘錄（≤200 字）/時間，不回全文、不回作者 IP。
- 更新頻率：即時查詢、無背景輪詢；同查詢快取 300 秒，每站最小間隔 2 秒，統一搜尋三站串查（慢是已知取捨）。`fetched_at` 為實際抓取時間（UTC ISO 8601），快取命中標 `cached=true`，資料年齡以 fetched_at 為準。
- 已知限制：機房 IP 常被 403（本機住宅 IP 才通，見上）；Dcard API 未官方保證、可能改版/關閉；巴哈/Mobile01 解析改版即壞；留言數/推噓數/愛心數目前不提供（不造假填值）；18 禁與刪文以原站為準，快取 300 秒內可能殘留已刪標題。
- 錯誤碼：參數錯誤 JSON-RPC `-32602`、未知 method `-32601`、JSON 解析失敗 `-32700`。工具結果 `status`：`ok`／`empty`（有回應無符合，isError=false）／`blocked`（403/429）／`error`／`circuit_open`（後三者 isError=true、`retry=false`、附 `retry_after_seconds`）。agent 不要自動重試、不要換代理繞過。

### 2. 熔斷（circuit breaker）
- 每站獨立計數：連續 3 次 `blocked`/`error` 即熔斷 900 秒；熔斷期間直接回 `status=circuit_open`，完全不打來源、不更新限流時間，附 `circuit={state, consecutive_failures, retry_after_seconds}`。
- 冷卻後進入 half-open，下一次查詢為探測：成功（ok/empty）即關閉熔斷並清零計數；再失敗立即重新熔斷 900 秒。
- 統一搜尋的 `sources` 逐站附 circuit 狀態；一站熔斷不影響其他站，`partial_failure=true` 明示。

### 3. Webhook 安全定義（規格先行，本版未啟用）
- 本版不送任何 webhook、不做批次監測；以下為未來託管/付費版的強制規格，且須先取得各站授權或法律確認才可啟用。
- 投遞：僅 HTTPS POST、TLS 驗證開啟、不跟隨 redirect、timeout 5 秒、回應內容不信任且限量讀取；payload 只含標題/連結/來源/時間，不含全文與作者 IP。
- SSRF：URL 須 https、port 443、無帳密/fragment、host 非 localhost/*.local/*.internal、字面 IP 須為公網；託管端送出與每次重試前都要重新解析 DNS 並拒絕私網結果（防 DNS rebinding）。
- 簽章：header `X-Taiwan-Forum-Signature: t=<unix>,v1=<hex>`，HMAC-SHA256 over `<t>.<raw body>`；每訂閱獨立 secret ≥32 bytes、可輪替（新舊並行過渡）；接收端拒絕時間差 >300 秒、常數時間比對。
- 冪等：`Idempotency-Key` 以 (訂閱, 來源, 貼文 id) 穩定產生，重送不變；接收端去重保留 ≥7 天、重複投遞回 2xx。
- 重試：僅 timeout/429/5xx，退避 1m/5m/30m/2h 後進 dead-letter；其他 4xx 停止投遞並通知後停用訂閱。簽章/驗證/URL 檢查/冪等鍵工具已在 server.py 定義並有測試，但未接任何外送路徑。
