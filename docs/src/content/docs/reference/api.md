---
title: API リファレンス
description: Michi（v0.2.0）および同梱拡張パッケージ michi_json の公開モジュール、型、トレイト、関数シグネチャの完全なリファレンスです。
---

このページは Michi v0.2.0 の公開 API（`docs/public-api.json` および `src/`・`typed/src/lib.shiki` 基準）をモジュール別にまとめています。`michi` ルートモジュールから再エクスポートされている項目は `import michi` のみで利用できます。

---

## トップレベル再エクスポート（`michi`）

`import michi` で直接利用できる主要な記号は次のとおりです。

- **コンテキスト・ローカル値・エラー**: `Context`, `Locals`, `LocalKey`, `local_key`, `json_key`, `string_key`, `int_key`, `bool_key`, `set_local`, `get_local`, `Error`, `BadRequest`, `Unauthorized`, `Forbidden`, `NotFound`, `MethodNotAllowed`, `PayloadTooLarge`, `UnprocessableEntity`, `InvalidInput`, `Internal`, `HttpError`, `default_error`, `validate`, `json`, `json_body`, `with_json`
- **ルーター・ハンドラ・拡張**: `Router`, `router`, `App`, `app`, `dispatch`, `HttpApp`, `Handler`, `SyncHandler`, `Middleware`, `ErrorHandler`, `SocketHandler`, `StreamHandler`, `StreamOutput`, `RouteInfo`, `BodyLimit`, `body_limit`, `Deadline`, `timeout`
- **型付き入出力と共有状態**　`Extractor`, `extractor`, `invoke`, `IntoResponse`, `into_response`, `StateRouter`, `with_state`
- **サーバー**: `ServeConfig`, `serve`, `serve_until_signal`, `serve_stream`, `serve_stream_until_signal`, `incoming`, `events`
- **ミドルウェア・認証・セキュリティ**: `cors`, `logger`, `bearer_auth`, `Verifier`, `rate_limit`, `rate_limit_with_capacity`, `IpRestriction`, `ip_restriction`, `OriginPolicy`, `DynamicCors`, `dynamic_cors`, `SlashMode`, `AddSlash`, `RemoveSlash`, `TrailingSlash`, `trailing_slash`, `JwtKey`, `Hs256Key`, `Ed25519Key`, `Rs256Key`, `Es256Key`, `JwtOptions`, `JwtAuth`, `jwt_auth`, `verified_claims`, `BasicVerifier`, `BasicAuth`, `basic_auth`, `Csrf`, `csrf`, `SecureHeadersOptions`, `SecureHeaders`, `secure_headers`, `secure_headers_with`
- **入力検証・表現・計測**: `check_input`, `gzip`, `Compression`, `etag`, `Etag`, `PrettyJson`, `pretty_json`, `IdGenerator`, `request_id`, `request_id_with`, `trace_id`, `ServerTiming`, `server_timing`

---

## `michi.extract`

| 関数 | 抽出する値 |
| --- | --- |
| `path`, `query`, `header`, `cookie`, `form` | 指定した名前の必須文字列。フォームにはサイズ上限も指定 |
| `path_int`, `query_int` | 必須の整数 |
| `json[T]()` | JSON 本文をデコードした `T` |
| `extension(key)` | `LocalKey[T]` に対応する値 |
| `fields(source, decode)` | `validation.Fields` から組み立てた値 |
| `pair(a, b)` | 2 つの抽出結果のタプル |

## `michi.router`

### トレイト

```shiki
pub trait Handler {
  async fn handle(self: Self, ctx: Context) -> Result[http.Response, Error]
    effects { Async, Clock, Network, Console }
}

pub trait SyncHandler {
  fn respond(self: Self, ctx: Context) -> Result[http.Response, Error]
}

pub trait HttpApp {
  async fn fetch(self: Self, req: http.Request) -> Result[http.Response, Error]
    effects { Async, Clock, Network, Console }
}

pub trait ErrorHandler {
  fn render(self: Self, ctx: Context, err: Error) -> http.Response
}

pub trait SocketHandler {
  async fn connected(self: Self, ctx: Context, socket: WebSocket) -> Result[Unit, String]
    effects { Async, Clock, Network, Console }
}

pub trait StreamHandler {
  async fn stream_with(self: Self, ctx: Context, item: web.StreamIncoming, output: StreamOutput) -> Result[Unit, String]
    effects { Async, Clock, Network, Console, FileSystem }
  async fn stream(self: Self, ctx: Context, item: web.StreamIncoming) -> Result[Unit, String]
    effects { Async, Clock, Network, Console, FileSystem }
}

pub trait Middleware {
  fn request_limit(self: Self) -> Option[Int] { None }
  fn label(self: Self) -> String { "custom" }
  fn deadline(self: Self) -> Option[Deadline] { None }
  fn needs_response_body(self: Self) -> Bool { false }
  fn finish_body(self: Self, _ctx: Context, res: http.Response) -> http.Response { res }
  fn needs_body(self: Self) -> Bool { false }
  async fn prepare_locals(self: Self, ctx: Context) -> Result[Locals, Error]
    effects { Async, Clock, Network, Console }
  async fn before(self: Self, ctx: Context) -> Result[Option[http.Response], Error]
    effects { Async, Clock, Network, Console }
  async fn after(self: Self, ctx: Context, res: http.Response, elapsed_ns: Int) -> http.Response
    effects { Async, Clock, Network, Console }
}
```

### 型

- `pub struct Router` — イミュータブルビルダー型の HTTP / WS / ストリームルーター
- `pub struct App[T]` — `michi.table.Table[T]` にミドルウェアとエラーハンドラを組み合わせるアプリ型
- `pub struct RouteInfo { pub host: String, pub method: String, pub path: String, pub kind: String, pub middleware: Array[String] }`
- `pub struct StreamOutput { pub body_limit: Int = 65536, ... }`
- `pub struct BodyLimit` / `pub struct Deadline`
- `pub enum Action { Call(dyn Handler + Send + Sync), SyncCall(dyn SyncHandler + Send + Sync), Upgrade(dyn SocketHandler + Send + Sync), Streaming(dyn StreamHandler + Send + Sync), Failure(Error), Reply(http.Response) }`
- `pub struct Plan { pub ctx: Context, pub action: Action, pub layers: Array[dyn Middleware + Send + Sync], pub entered: Int, pub start: Int, pub errors: Option[dyn ErrorHandler + Send + Sync] = None }`

### `Router` メソッド

| メソッド | シグネチャ |
| --- | --- |
| ルート登録（非同期） | `get` / `post` / `put` / `patch` / `delete` / `head` / `options` / `any(self, path: String, handler: dyn Handler + Send + Sync) -> Self` |
| ルート登録（同期） | `get_sync` / `post_sync` / `put_sync` / `patch_sync` / `delete_sync` / `head_sync` / `options_sync` / `any_sync(self, path: String, handler: dyn SyncHandler + Send + Sync) -> Self` |
| 任意メソッド・層付き | `on(self, method: String, path: String, handler: dyn Handler + Send + Sync) -> Self` |
| | `on_with(self, method: String, path: String, layers: Array[dyn Middleware + Send + Sync], handler: dyn Handler + Send + Sync) -> Self` |
| | `on_sync_with(self, method: String, path: String, layers: Array[dyn Middleware + Send + Sync], handler: dyn SyncHandler + Send + Sync) -> Self` |
| WebSocket / ストリーム | `ws(self, path: String, handler: dyn SocketHandler + Send + Sync) -> Self` |
| | `ws_with(self, path: String, layers: Array[dyn Middleware + Send + Sync], handler: dyn SocketHandler + Send + Sync) -> Self` |
| | `stream(self, method: String, path: String, handler: dyn StreamHandler + Send + Sync) -> Self` |
| | `stream_with(self, method: String, path: String, layers: Array[dyn Middleware + Send + Sync], handler: dyn StreamHandler + Send + Sync) -> Self` |
| 構成・合成 | `use_mw(self, layer: dyn Middleware + Send + Sync) -> Self` |
| | `group(self, prefix: String, sub: Router) -> Self` / `nest(self, prefix: String, sub: Router) -> Self` |
| | `scope(self, prefix: String, sub: Router) -> Self` |
| | `host(self, name: String, sub: Router) -> Self` |
| | `mount(self, prefix: String, strip: Bool, target: dyn HttpApp + Send + Sync) -> Self` |
| | `method_override(self) -> Self` |
| エラー・404 | `not_found(self, handler: dyn Handler + Send + Sync) -> Self` |
| | `recover_error(self, handler: dyn ErrorHandler + Send + Sync) -> Self` |
| 検査・実行 | `check(self) -> Result[Unit, String]` |
| | `async fn fetch(self, req: http.Request) -> http.Response` |
| | `async fn fetch_from(self, req: http.Request, peer: Option[String]) -> http.Response` |
| 開発用診断 | `routes_info(self) -> Array[RouteInfo]` / `show_routes(self) -> String` / `explain(self, req: http.Request) -> String` |

### `App[T]`・`StreamOutput` メソッドと関数

- `App.on(self, method: String, path: String, handler: T) -> Self`
- `App.get(self, path: String, handler: T) -> Self` と同じ引数で `post`、`put`、`patch`、`delete`、`head`、`options`、`any` を利用できます。
- `App.use_mw(self, layer: dyn Middleware + Send + Sync) -> Self`
- `App.recover_error(self, handler: dyn ErrorHandler + Send + Sync) -> Self`
- `App.check(self) -> Result[Unit, String]`
- `StreamOutput.render(self, ctx: Context, outcome: Result[http.Response, Error], streaming: Bool) -> http.Response`
- `router() -> Router`
- `app[T](routes: table.Table[T]) -> App[T]`
- `async fn dispatch[T](app: App[T], req: http.Request, peer: Option[String], handle: async fn(T, Context) -> Result[http.Response, Error] effects { Async | e }) -> http.Response effects { Async, Clock, Network, Console | e }`
- `body_limit(bytes: Int) -> Result[BodyLimit, String]`
- `timeout(ms: Int, response: http.Response) -> Result[Deadline, String]`
- 低水準パイプライン: `prepare`, `prepare_head`, `resume`, `finish`, `output`, `direct_output`

---

## `michi.context`

### 型

```shiki
pub struct Context {
  pub req: http.Request,
  pub params: Array[(String, String)],
  pub remote_addr: Option[String],
  pub route: Option[String] = None,
  pub overridden_from: Option[String] = None,
  pub locals: Locals = Locals { values: Map.new() },
}

pub enum Error {
  BadRequest(String),
  Unauthorized(String),
  Forbidden(String),
  NotFound(String),
  MethodNotAllowed(Array[String]),
  PayloadTooLarge(String),
  UnprocessableEntity(String),
  InvalidInput(Int, String, String),
  Internal(String),
  HttpError(Int, String),
}
```

- `pub struct Locals` / `pub struct LocalKey[T]`

### `Context` メソッド

| メソッド | 戻り値 |
| --- | --- |
| `param(self, name: String)` | `Result[String, Error]` |
| `param_opt(self, name: String)` | `Option[String]` |
| `param_int(self, name: String)` | `Result[Int, Error]` |
| `query(self)` | `Result[Array[(String, String)], Error]` |
| `query_param(self, name: String)` | `Option[String]` |
| `header(self, name: String)` | `Option[String]` |
| `bearer_token(self)` | `Option[String]` |
| `cookies(self)` | `Result[Array[(String, String)], Error]` |
| `cookie(self, name: String)` | `Option[String]` |
| `text_body(self)` | `Result[String, Error]` |
| `form(self, limit: Int)` | `Result[Array[http.Part], Error]` |
| `text(self, status: http.StatusCode, body: String)` | `Result[http.Response, Error]` |
| `html(self, status: http.StatusCode, body: String)` | `Result[http.Response, Error]` |
| `empty(self, status: http.StatusCode)` | `Result[http.Response, Error]` |
| `redirect(self, status: http.StatusCode, location: String)` | `Result[http.Response, Error]` |

### 関数

- `json[T: Codec](status: http.StatusCode, value: T) -> Result[http.Response, Error]`
- `json_body[T: Codec](ctx: Context) -> Result[T, Error]`
- `async fn with_json[T: Codec](ctx: Context, handler: async fn(Context, T) -> Result[http.Response, Error] effects { Async | e }) -> Result[http.Response, Error] effects { Async | e }`
- `validate[T](result: Result[T, String]) -> Result[T, Error]`
- `default_error(error: Error) -> http.Response`
- `read_error(message: String) -> Error`
- `string_key(name: String) -> LocalKey[String]` / `int_key(name: String) -> LocalKey[Int]` / `bool_key(name: String) -> LocalKey[Bool]`
- `json_key[T: Codec](name: String) -> LocalKey[T]`
- `local_key[T](name: String, encode: fn(T) -> Result[String, String], decode: fn(String) -> Result[T, String]) -> LocalKey[T]`
- `set_local[T](locals: Locals, key: LocalKey[T], value: T) -> Result[Locals, Error]`
- `get_local[T](locals: Locals, key: LocalKey[T]) -> Result[Option[T], Error]`

---

## `michi.table`

ADT（列挙型）ベースのルートテーブルと型付き共有状態を提供します。`Context`、`Error`、`Locals` 系・`json` 系関数も再エクスポートします。

### 型

- `pub struct Table[T] { pub entries: Array[Entry[T]], pub problem: Option[String], ... }`
- `pub struct Entry[T] { pub method: String, pub path: String, pub target: T }`
- `pub struct App[S, T]`
- `pub struct StateContext[S] { pub state: S, pub request: Context }`
- `pub enum Selection[T] { Found(T, Context), Missing, Rejected(Error), Automatic(http.Response, Option[T]) }`

### 関数・メソッド

- `routes[T]() -> Table[T]`
- `Table.on(self, method: String, path: String, target: T) -> Self`
- `Table.group(self, prefix: String, sub: Self) -> Self`
- `Table.host(self, name: String, sub: Self) -> Self`
- `Table.has_hosts(self) -> Bool`
- `Table.reject(self, reason: String) -> Self`
- `Table.check(self) -> Result[Unit, String]`
- `Table.select(self, req: http.Request, peer: Option[String]) -> Selection[T]`
- `Table.select_with_context(self, req: http.Request, peer: Option[String]) -> (Selection[T], Context)`
- `Table.sites(self) -> Array[(String, Array[Entry[T]])]`
- `with_state[S: Send + Sync, T](routes: Table[T], state: S) -> App[S, T]`
- `App.check(self) -> Result[Unit, String]`
- `App.select(self, req: http.Request, peer: Option[String]) -> Result[(T, StateContext[S]), http.Response]`
- `async fn fetch[T](app: Table[T], req: http.Request, peer: Option[String], handle: async fn(T, Context) -> Result[http.Response, Error] effects { Async | e }) -> http.Response effects { Async | e }`
- `async fn fetch_with_state[S, T](app: App[S, T], req: http.Request, peer: Option[String], handle: async fn(T, StateContext[S]) -> Result[http.Response, Error] effects { Async | e }) -> http.Response effects { Async | e }`

---

## `michi.server` / `michi.transport`

```shiki
pub struct ServeConfig {
  pub count: Int = 0,
  pub limit: Int = 8,
  pub max_connections: Option[Int] = None,
  pub max_h2_streams: Option[Int] = None,
  pub response_timeout_ms: Option[Int] = None,
  pub body_limit: Int = 65536,
}
```

- `ServeConfig.options(self) -> web.ServeOptions`
- `async fn serve(server: HttpServer, app: Router, config: ServeConfig) -> Result[Unit, String]`
- `async fn serve_until_signal(server: HttpServer, app: Router, config: ServeConfig, grace_ms: Int) -> Result[Option[String], String]`
- `async fn serve_stream(server: HttpServer, app: Router, config: ServeConfig) -> Result[Unit, String]`
- `async fn serve_stream_until_signal(server: HttpServer, app: Router, config: ServeConfig, grace_ms: Int) -> Result[Option[String], String]`
- `async fn incoming(app: Router, item: web.StreamIncoming, limit: Int) -> Result[Unit, String]`
- `async fn events(item: web.StreamIncoming, messages: Array[http.ServerEvent]) -> Result[Unit, String]`
- `transport.request(item: web.StreamIncoming) -> http.Request`

---

## `michi.middleware` / `michi.origin`

- `pub trait Verifier { async fn verify(self: Self, token: String) -> Result[Bool, Error] effects { Async, Network, Clock } }`
- `pub trait OriginPolicy { fn allows(self: Self, ctx: Context, origin: String) -> Bool }`
- `pub enum SlashMode { AddSlash, RemoveSlash }`
- `cors(options: http.CorsOptions) -> Cors`
- `dynamic_cors(policy: dyn OriginPolicy + Send + Sync, methods: String, headers: String, credentials: Bool) -> Result[DynamicCors, String]`
- `logger() -> Logger`
- `bearer_auth(verifier: dyn Verifier + Send + Sync) -> Bearer`
- `async fn rate_limit(max_requests: Int, window_ms: Int) -> Result[RateLimit, String] effects { Async }`
- `async fn rate_limit_with_capacity(max_requests: Int, window_ms: Int, capacity: Int) -> Result[RateLimit, String] effects { Async }`
- `ip_restriction(allow: Array[String], deny: Array[String]) -> Result[IpRestriction, String]`
- `trailing_slash(mode: SlashMode) -> TrailingSlash`

---

## `michi.auth` / `michi.security` / `michi.guard`

### `michi.auth`

- `pub enum JwtKey { Hs256Key(Array[Int]), Ed25519Key(Array[Int]), Rs256Key(Array[Int], Array[Int]), Es256Key(Array[Int]) }`
- `pub struct JwtOptions { pub issuer: String, pub audience: String, pub leeway_secs: Int = 0, pub require_exp: Bool = true }`
- `pub trait BasicVerifier { async fn verify(self: Self, username: String, password: String) -> Result[Bool, Error] effects { Async, Network, Clock } }`
- `jwt_auth(key: JwtKey, options: JwtOptions) -> JwtAuth`
- `verified_claims(ctx: Context) -> Result[Option[jwt.Claims], Error]`
- `basic_auth(realm: String, verifier: dyn BasicVerifier + Send + Sync) -> Result[BasicAuth, String]`

### `michi.security`

- `pub struct SecureHeadersOptions { pub content_type_options: Option[String] = Some("nosniff"), pub frame_options: Option[String] = Some("DENY"), pub referrer_policy: Option[String] = Some("strict-origin-when-cross-origin"), pub content_security_policy: Option[String] = None, pub strict_transport_security: Option[String] = None }`
- `csrf(origin: String) -> Result[Csrf, String]`
- `secure_headers() -> SecureHeaders`
- `secure_headers_with(opts: SecureHeadersOptions) -> Result[SecureHeaders, String]`

### `michi.guard`

- `pub trait Guard { async fn allows(self: Self, ctx: Context) -> Result[Bool, Error] effects { Async, Clock, Network, Console } }`
- `require(check: dyn Guard + Send + Sync) -> Require`
- `every(checks: Array[dyn Guard + Send + Sync]) -> Group`
- `some(checks: Array[dyn Guard + Send + Sync]) -> Group`
- `when(condition: dyn Guard + Send + Sync, check: dyn Guard + Send + Sync) -> Require`
- `except(paths: Array[String], check: dyn Guard + Send + Sync) -> Result[Require, String]`

---

## `michi.validation` / `michi.cookie` / `michi.negotiation`

### `michi.validation`

- `pub enum Source { JsonBody, Form(Int), Query, Path, Headers, Cookies }`
- `pub trait Rule { fn check(self: Self, fields: Fields, locals: Locals) -> Result[Locals, Error] }`
- `check_input(source: Source, rule: dyn Rule + Send + Sync) -> Validator`
- `read(ctx: Context, source: Source) -> Result[Fields, Error]`
- `Fields`: `required(name)`, `optional(name)`, `many(name)`, `text(name)`, `invalid(name)`, `violation(name)`

### `michi.cookie`

- `set_signed(res: http.Response, name: String, value: String, key: Array[Int], expires_at: Int, options: http.CookieOptions) -> Result[http.Response, String]`
- `signed(req: http.Request, name: String, key: Array[Int], now: Int) -> Result[Option[String], String]`
- `delete(res: http.Response, name: String, options: http.CookieOptions) -> Result[http.Response, String]`

### `michi.negotiation`

- `media(req: http.Request, candidates: Array[String]) -> Result[String, Error]`
- `language(req: http.Request, candidates: Array[String]) -> Result[String, Error]`
- `locale(req: http.Request, candidates: Array[String]) -> Result[i18n.Locale, Error]`
- `accepts_gzip(req: http.Request) -> Bool`
- `vary(res: http.Response, name: String) -> http.Response`

---

## `michi.representation` / `michi.caching` / `michi.tracing`

### `michi.representation`

- `pub struct Compression { pub min_bytes: Int = 1024, pub enabled: Bool = true }`
- `pub struct Etag {}` / `pub struct PrettyJson {}`
- `gzip() -> Compression` / `etag() -> Etag` / `pretty_json() -> PrettyJson`

### `michi.caching`

- `pub trait Store { async fn lookup(self, key: String, now: Int) -> Option[http.Response]; async fn save(self, key: String, res: http.Response, ttl: Int, now: Int); async fn invalidate(self, key: String) -> Result[Unit, String]; async fn invalidate_prefix(self, _prefix: String) -> Result[Unit, String] }`
- `async fn memory(ttl_ms: Int, capacity: Int) -> Result[Shared, String] effects { Async }`
- `shared(ttl_ms: Int, store: dyn Store + Send + Sync) -> Result[Shared, String]`
- `Shared.vary_on(self, extra: Array[String]) -> Self`
- `Shared.invalidate(self, req: http.Request) -> Result[Unit, String]`
- `Shared.invalidate_all(self, req: http.Request) -> Result[Unit, String]`

### `michi.tracing`

- `pub trait IdGenerator { async fn generate(self: Self) -> Result[String, String] effects { Async, Clock } }`
- `async fn request_id() -> Result[RequestId, String] effects { Async }`
- `request_id_with(name: String, trust: Bool, generator: dyn IdGenerator + Send + Sync) -> Result[RequestId, String]`
- `trace_id(ctx: Context) -> Option[String]`
- `server_timing(name: String) -> Result[ServerTiming, String]`

---

## `michi.static` / `michi.proxy` / `michi.pages` / `michi.rpc`

### `michi.static`

- `pub struct Files { pub root: String, pub cache_seconds: Int = 0, pub max_bytes: Int = 65536 }`（`StreamHandler` 実装済み）
- `async fn file(files: Files, ctx: Context) -> Result[http.Response, String] effects { Async, FileSystem }`

### `michi.proxy`

- `upstream(address: String, strip: String, prefix: String, timeout_ms: Int) -> Result[Upstream, String]`（`Handler`・`StreamHandler` 実装済み）
- `Upstream.rewrite(self, req: http.Request) -> Result[http.Request, Error]`
- `Upstream.with_stream_limit(self, bytes: Int) -> Result[Self, String]`

### `michi.pages`

- `pub struct Html` / `pub struct Page { pub title: String, pub body: Html, pub status: Int = 200, pub headers: Array[(String, String)] = [] }`
- `pub struct Site { pub app: Router, ... }` / `pub struct Snapshot { pub path: String, pub html: String }`
- `pub trait Layout { fn render(self: Self, ctx: Context, data: Page) -> Result[Html, Error] }`
- `pub trait View { fn page(self: Self, ctx: Context) -> Result[Page, Error] }`
- `site(layout: dyn Layout + Send + Sync) -> Site`
- `Site.page(self, path: String, view: dyn View + Send + Sync) -> Self` / `Site.missing(self, view: dyn View + Send + Sync) -> Self`
- `element(tag: String, attrs: Array[(String, String)], children: Array[Html]) -> Result[Html, Error]`
- `text(value: String) -> Html` / `join(parts: Array[Html]) -> Html` / `unsafe_raw(markup: String) -> Html`
- `async fn snapshots(app: Router, paths: Array[String]) -> Result[String, String]`
- `async fn snapshots_for_host(app: Router, authority: String, paths: Array[String]) -> Result[String, String]`

### `michi.rpc`

- `pub enum Failure { Encode(String), TransportError(String), Unexpected(http.Response), Decode(String) }`
- `pub struct Local { pub app: Router }` / `pub struct Remote { pub address: String }`
- `pub trait Transport { async fn send(self: Self, req: http.Request) -> Result[http.Response, String] effects { Async, Clock, Network, Console } }`
- `segment(value: String) -> Result[String, String]`

---

## 低水準モジュール（`michi.host` / `michi.trie`）

- `host.registration(name: String) -> Result[String, String]`
- `host.request(req: http.Request) -> Result[String, String]`
- `trie.empty() -> Trie`
- `trie.insert(tree: Trie, method: String, path: String, index: Int) -> Result[Trie, String]`
- `trie.lookup(tree: Trie, parts: Array[String]) -> Option[Map[String, Int]]`
- `trie.try_lookup(tree: Trie, parts: Array[String]) -> Result[Option[Map[String, Int]], String]`
- `trie.captures(pattern: String, parts: Array[String]) -> Array[(String, String)]`
- `trie.decode(path: String) -> Result[Array[String], String]`
- `trie.mount(prefix: String, path: String) -> String`

---

## 拡張パッケージ `michi_json`（`typed/`）

Native AOT（Stage 2）向けの型付き JSON ルート登録パッケージです。

```shiki
pub trait JsonHandler[T] {
  async fn handle_json(self: Self, ctx: Context, value: T) -> Result[http.Response, Error]
    effects { Async, Clock, Network, Console }
}

pub fn post_json[T: Codec + Send + Sync, H: JsonHandler[T] + Send + Sync](app: Router, path: String, handler: H) -> Router
pub fn put_json[T: Codec + Send + Sync, H: JsonHandler[T] + Send + Sync](app: Router, path: String, handler: H) -> Router
pub fn patch_json[T: Codec + Send + Sync, H: JsonHandler[T] + Send + Sync](app: Router, path: String, handler: H) -> Router
```
