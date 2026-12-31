---
title: ミドルウェアとセキュリティ
description: オニオン実行とローカル値共有、認可ガード合成、認証（JWT・Basic・Bearer）、CORS・CSRF・セキュリティヘッダー・IP制限・Cookie、入力検証、本文上限、圧縮・ETag・キャッシュ、計測とタイムアウトを解説します。
---

Michi のミドルウェアは**オニオンモデル**で動作します。親・グループ・ルートの順に外側から内側へ進み、応答やエラーが確定した時点で通過済みの層だけを内側から外側へ戻ります。

## ミドルウェアのライフサイクルと自作

`michi.Middleware` トレイトの主要フックは次のとおりです（すべて既定実装があるため必要なものだけ実装します）。

| メソッド | 役割 |
| --- | --- |
| `prepare_locals(ctx)` | リクエスト単位の `ctx.locals` に値を追加して返す |
| `before(ctx)` | ハンドラ実行前に検査し、`Ok(Some(res))` で早期応答、`Err(e)` で中断、`Ok(None)` で続行 |
| `after(ctx, res, elapsed_ns)` | 応答の加工やヘッダー付与、ログ出力を行う |
| `finish_body(ctx, res)` | 応答本文の変換（`needs_response_body() -> true` の層で本文確定後に実行） |
| `needs_body()` | `serve_stream` で本文読み取りが必要な層であることを示す（既定 `false`） |
| `request_limit()` | その層が要求する最大リクエスト本文バイト数を `Some(bytes)` で返す |
| `deadline()` | 非同期ハンドラのタイムアウト設定を返す |
| `label()` | `show_routes()` に表示する公開可能な層名（既定 `"custom"`） |

- 各層では `prepare_locals` → `before` の順に実行します。`before` が早期応答やエラーを返した場合、その層で設定したローカル値は外側の `after` から参照できますが、処理を止めた層自身の `after` は呼ばれません。
- `serve_stream` では、最初の `needs_body() == true` の層の直前（なければ全層の `before` 通過後）に本文を読み取ります。認証や IP 制限のようにヘッダーだけで拒否できる層は、本文を使う層より先に登録してください。

## リクエスト単位のローカル値共有（`Locals`）

認証済みユーザーや接続元情報など、1 リクエスト内だけで共有する値は `LocalKey[T]` と `prepare_locals` を使って型安全に受け渡します。

```shiki
import michi
import std.http

fn peer_key() -> michi.LocalKey[String] {
  michi.string_key("transport.peer")
}

struct CapturePeer {}
impl michi.Middleware for CapturePeer {
  async fn prepare_locals(self: Self, ctx: michi.Context) -> Result[michi.Locals, michi.Error] effects { Async } {
    let Some(peer) = ctx.remote_addr else { return Ok(ctx.locals) }
    michi.set_local(ctx.locals, peer_key(), peer)
  }
}

struct ShowPeer {}
impl michi.Handler for ShowPeer {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    let peer = michi.get_local(ctx.locals, peer_key())?
    ctx.text(http.StatusOk, peer.unwrap_or("unknown"))
  }
}
```

- 組み込みキー生成関数: `string_key`、`int_key`、`bool_key`
- 任意の `Codec` 型向け: `michi.json_key[User]("auth.user")`
- 独自エンコード形式向け: `michi.local_key("auth.user", encode_fn, decode_fn)`
- 同じキー名への二重書き込みやデコード失敗は `Internal` エラーになります。キーと値の型不一致はコンパイル時に検出されます。

## 認可ガードの合成（`michi.guard`）

`michi.guard` を使うと、複数の認可条件を論理合成してミドルウェア化できます。`guard.Guard` トレイトの `allows(ctx)` は許可なら `Ok(true)`、不許可なら `Ok(false)`、障害時は `Err(err)` を返します。

```shiki
import michi
import michi.guard

let access = guard.every([SignedIn {}, guard.some([Owner {}, Admin {}])])
let app = michi.router()
  .use_mw(guard.except(["/health", "/public/*path"], access)?)
```

| 関数 | 挙動 |
| --- | --- |
| `guard.require(check)` | 条件をミドルウェアに変換（不許可時は `403`） |
| `guard.every(checks)` | すべて許可で通過（最初の不許可で短絡、空配列は不許可） |
| `guard.some(checks)` | いずれか許可で通過（最初の許可で短絡、空配列は不許可） |
| `guard.when(condition, check)` | `condition` 成立時だけ `check` を実行するミドルウェア |
| `guard.except(paths, check)` | 指定パス（Router と同じ規則で全メソッド照合）以外で `check` を適用 |

## 認証

### JWT 認証（`jwt_auth`）

`std.jwt` を使って `Authorization: Bearer <token>` を検証します。検証方式はサーバー側の鍵種別で固定され、トークンの `alg` によって切り替わりません。

```shiki
let policy = michi.JwtOptions {
  issuer: "https://issuer.example",
  audience: "api",
  ..
}
let auth = michi.jwt_auth(michi.Ed25519Key(public_key), policy)
let app = michi.router().on_with("GET", "/account", [auth], Account {})
```

- 対応鍵: `Hs256Key(secret)`（32 バイト以上）、`Ed25519Key(public_key)`、`Rs256Key(n, e)`、`Es256Key(public_key)`
- `iss` と `aud` の一致は必須で、現在 UTC 時刻と `exp`・`nbf` を照合します（既定: `require_exp: true`, `leeway_secs: 0`）。
- 検証済みクレームはハンドラ内で `michi.verified_claims(ctx)?`（`Option[jwt.Claims]`）から取得できます。
- 欠落・重複・不正なトークンは詳細を返さず `401` を返します。

### Bearer トークン認証（`bearer_auth`）

独自のトークン検証サービスを使う場合は `michi.Verifier` を実装して `michi.bearer_auth(verifier)` に渡します。

### Basic 認証（`basic_auth`）

`michi.BasicVerifier` を実装した検証サービスを渡し、HTTPS 終端済みのサーバーで使用します。

```shiki
let auth = michi.basic_auth("Admin", password_service)?
let app = michi.router().on_with("GET", "/admin", [auth], Dashboard {})
```

- 欠落・不正形式・`Ok(false)` では `WWW-Authenticate: Basic realm="Admin", charset="UTF-8"` 付きの `401` を返します。
- 検証サービスが返した `Err` は `recover_error` へ渡されるため、レート超過の `429` や `503` も表現できます。

## ブラウザ保護とアクセス制御

### CORS と動的 CORS

- **固定 CORS**: `michi.cors(http.cors_options("https://site.example"))` を `bearer_auth` 等より先に登録すると、プリフライト `OPTIONS` を認証前に処理できます。
- **動的 CORS**: テナントやパスごとに許可オリジンを切り替える場合は `michi.OriginPolicy` を実装し、`michi.dynamic_cors(policy, methods, headers, credentials)?` を認証・キャッシュの外側に登録します。資格情報あり（`credentials: true`）でのワイルドカード設定は登録時に拒否されます。

```shiki
struct TenantOrigin {}
impl michi.OriginPolicy for TenantOrigin {
  fn allows(self: Self, ctx: michi.Context, origin: String) -> Bool {
    ctx.param_opt("tenant") == Some("blue") && origin == "https://blue.example"
  }
}

let cors = michi.dynamic_cors(TenantOrigin {}, "GET, POST", "content-type", true)?
```

### Cookie 認証の CSRF 保護（`csrf`）

```shiki
let guard = michi.csrf("https://shop.example")?
let app = michi.router().on_with("POST", "/checkout", [guard], Checkout {})
```

- 通常の `GET` / `HEAD` / `OPTIONS` は対象外ですが、`Upgrade` ヘッダー付き（WebSocket など）は `GET` でも検証対象です。Cookie 認証を使う `ws_with` にも登録してください。
- 単一の `Origin` ヘッダーが指定オリジンと完全一致し、`Sec-Fetch-Site` があれば単一の `same-origin` であることを検証します。不一致・欠落時はハンドラ実行前に `403` を返します。

### セキュリティヘッダー（`secure_headers`）

`michi.secure_headers()` は通常応答・リダイレクト・エラー応答・静的ファイル・プロキシ応答に次の既定値を補います（既存ヘッダーがある場合は上書きしません）。

| ヘッダー | `SecureHeadersOptions` フィールド | 既定値 |
| --- | --- | --- |
| `X-Content-Type-Options` | `content_type_options` | `Some("nosniff")` |
| `X-Frame-Options` | `frame_options` | `Some("DENY")` |
| `Referrer-Policy` | `referrer_policy` | `Some("strict-origin-when-cross-origin")` |
| `Content-Security-Policy` | `content_security_policy` | `None`（無効） |
| `Strict-Transport-Security` | `strict_transport_security` | `None`（無効） |

```shiki
let headers = michi.secure_headers_with(michi.SecureHeadersOptions {
  content_security_policy: Some("default-src 'self'; frame-ancestors 'none'"),
  strict_transport_security: Some("max-age=31536000"),
  ..
})?
```

### IP 制限・レート制限・本文上限・署名付き Cookie

- **IP 制限 (`ip_restriction`)**: `michi.ip_restriction(["192.0.2.0/24", "2001:db8::/32"], ["192.0.2.1"])?` のように単一 IP / CIDR の許可・拒否リストを指定します（拒否優先、接続元不明やホスト名は `403`）。`Forwarded` / `X-Forwarded-For` は参照しません。
- **レート制限 (`rate_limit`)**: `await michi.rate_limit(60, 60000)?` は IP ごとの固定時間枠で制限します（既定 256 IP 保持、`rate_limit_with_capacity(max, window_ms, capacity)` で変更可能）。接続元が必要なため `serve_stream` または `fetch_from` で使います。
- **本文上限 (`body_limit`)**: `michi.body_limit(16384)?` を `use_mw` や `on_with` に登録すると、サーバー・親・グループ・ルートのうち最小の上限が適用され、超過時は `413` になります。
- **署名付き Cookie (`michi.cookie`)**: `std.session` で名前・値・期限を署名します（暗号化ではないため秘密情報は入れず、32 バイト以上の鍵で管理します）。

```shiki
import michi.cookie
import std.http

let opts = http.CookieOptions { path: "/site", same_site: "Strict", .. }
let res = cookie.set_signed(http.empty(204), "prefs", "ja", key, now + 3600, opts)?
let value = cookie.signed(req, "prefs", key, now)?
let cleared = cookie.delete(http.empty(204), "prefs", opts)?
```

## 入力検証（`michi.validation`）

`michi.check_input(source, rule)` を使うと、JSON 本文・フォーム・クエリ・パス・ヘッダー・Cookie の検証をミドルウェアとして分離し、検証済みの値を `Locals` 経由でハンドラに渡せます。

```shiki
import michi
import michi.validation as v

struct CheckId {}
impl v.Rule for CheckId {
  fn check(self: Self, fields: v.Fields, locals: michi.Locals) -> Result[michi.Locals, michi.Error] {
    let id = fields.text("id")?.to_int().ok_or(fields.invalid("id"))?
    if id < 1 {
      return Err(fields.violation("id"))
    }
    michi.set_local(locals, michi.int_key("user.id"), id)
  }
}

let app = michi.router()
  .on_with("GET", "/users/:id", [michi.check_input(v.Path, CheckId {})], ShowUser {})
```

- 入力元 (`v.Source`): `v.JsonBody`、`v.Form(max_bytes)`、`v.Query`、`v.Path`、`v.Headers`、`v.Cookies`
- `v.Fields` メソッド: `required`（単一必須）、`optional`（0〜1 件）、`many`（反復値・配列）、`text`（必須文字列）、`invalid(name)`（400 の `InvalidInput`）、`violation(name)`（422 の `InvalidInput`）

## 圧縮・ETag・公開 GET キャッシュ・JSON 整形

### 圧縮（`gzip`）と条件付き応答（`etag`）

```shiki
let app = michi.router()
  .use_mw(michi.etag())
  .use_mw(michi.gzip())
```

- 応答時は内側の `gzip` が先に圧縮し、外側の `etag` が送信表現の SHA-256 タグを付与・`If-None-Match` による `304 Not Modified` 判定を行います。
- `gzip()` の既定は 1,024 バイト以上のテキスト・JSON・JavaScript・XML・SVG の 200 応答です。認証・Cookie・`private`・`no-store`・`no-transform`・SSE は対象外です。`michi.Compression { min_bytes: 512, enabled: true }` で調整できます。
- 開発時のみ `michi.pretty_json()` を `gzip` の内側に登録すると UTF-8 JSON を 2 スペースで整形できます。

### 公開 GET の応答キャッシュ（`michi.caching`）

```shiki
import michi.caching

let cache = (await caching.memory(30000, 128)?).vary_on(["Accept"])
let app = michi.router()
  .use_mw(await michi.request_id()?)
  .use_mw(michi.logger())
  .use_mw(michi.etag())
  .use_mw(cache)
  .get("/articles", ListArticles {})
```

- `Cache-Control: public` を明示した 200 応答のみ保存します。認証・Cookie・`Set-Cookie`・`private`・`no-store`・`no-cache`・`Vary: *`・`Server-Timing` を含む応答は保存しません。
- 認証・アクセス制御・Request ID・ログ・ETag は必ずキャッシュより外側に登録します。
- キャッシュの無効化には `await cache.invalidate(req)`（該当バリアント）または `await cache.invalidate_all(req)`（全バリアント）を使います。外部ストアを使う場合は `caching.Store` を実装して `caching.shared(ttl_ms, store)` に渡します。

## 計測・ログ・タイムアウト

```shiki
let app = michi.router()
  .use_mw(await michi.request_id()?)
  .use_mw(michi.server_timing("app")?)
  .use_mw(michi.logger())
  .use_mw(michi.timeout(500, http.empty(504))?)
```

- **`request_id()` / `request_id_with(name, trust, generator)`**: `X-Request-Id` を生成・応答に付与し、`michi.trace_id(ctx)` や `logger()` の先頭で共有します。`trust: true` は信頼できるプロキシが上書きする環境でのみ指定してください。
- **`logger()`**: Request ID・接続元・メソッド（メソッド上書き時は `POST->DELETE`）・クエリを除いたパス・ステータス・経過時間を記録します。
- **`server_timing(name)?`**: 単調時計で計測したミリ秒を `Server-Timing: app;dur=1.234` 形式で追加します。
- **`timeout(ms, response)?`**: バッファ型の非同期 `Handler` 呼び出しにミリ秒期限を設けます（最短設定が優先）。直接送信する SSE・WebSocket や同期計算には適用されません。
