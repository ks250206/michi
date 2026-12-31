---
title: サーバー・WebSocket・SSG・WASI
description: HTTP サーバー起動、同一ポートの WebSocket・SSE・ストリーミング、静的ファイル配信、リバースプロキシ、SSR・静的サイト生成（SSG）、Native AOT および WASI 0.2（Wasmtime / Fermyon Spin）へのデプロイを解説します。
---

Michi のルーターは 1 つの定義をそのまま、通信なしテスト、HTTP サーバー、WebSocket・SSE を含むストリームサーバー、静的サイト生成（SSG）、Native AOT、WASI 0.2 コンポーネントとして実行できます。

## サーバー入口の選び方

| 入口 | 用途 | 接続元 (`remote_addr`) | WebSocket / ストリーム |
| --- | --- | :---: | :---: |
| `app.fetch(req)` / `fetch_from` | ソケット不要の単体テスト | `fetch_from` で指定 | WS は 426、ストリームは 501 |
| `michi.serve` / `serve_until_signal` | 通常のバッファ型 HTTP サーバー | なし | 非対応 |
| `michi.serve_stream` / `serve_stream_until_signal` | `web.listen_stream` / `listen_stream_tls` と組む統合サーバー | あり | 同一ポートで対応 |

### `ServeConfig` と graceful シャットダウン

`michi.ServeConfig` は同時実行数、接続上限、HTTP/2 ストリーム数、タイムアウト、本文上限をまとめて指定できます。

```shiki
import michi
import std.web

let config = michi.ServeConfig {
  count: 0,                        // 0 は無制限（テスト時のみ処理件数を指定）
  limit: 40,                       // 同時処理ハンドラ上限（既定 8）
  max_connections: Some(64),
  max_h2_streams: Some(32),
  response_timeout_ms: Some(15000),
  body_limit: 65536,               // 通常ルートの既定本文上限（バイト）
}

let server = await web.listen_stream("127.0.0.1:8763", web.stream_options())?
// Ctrl-C / SIGTERM で受付停止し、最大 5000ms 処理中リクエストの完了を待つ
let stopped = await michi.serve_stream_until_signal(server, app, config, 5000)?
```

- `serve_stream` の通常ルートでは、最初の `needs_body() == true` な層の直前、または全層の `before` 通過後に最大 `body_limit` バイトを読み取ります。超過時は `413`、読み取り失敗時は `400` として `recover_error` に渡されます。

## 同一ポートの WebSocket

`ws(path, handler)` / `ws_with(path, layers, handler)` で、通常 HTTP API と同じポートに WebSocket エンドポイントを登録できます。

```shiki
import michi
import std.http

struct Echo {}

impl michi.SocketHandler for Echo {
  async fn connected(self: Self, ctx: michi.Context, socket: WebSocket) -> Result[Unit, String] effects { Async, Network } {
    let room = ctx.param("room").unwrap_or("default")
    while let Some(message) = await WebSocket.recv_text(socket)? {
      await WebSocket.send_text(socket, room + ":" + message)?
    }
    Ok(())
  }
}

let app = michi.router()
  .ws_with("/ws/:room", [michi.csrf("https://site.example")?], Echo {})
```

- ミドルウェアの `prepare_locals` と `before` は**アップグレード前**に実行されるため、認証や CSRF 保護で接続を事前に拒否できます。
- 接続ハンドラ終了時に Michi がソケットを閉じます。

## SSE とストリーミング

`stream(method, path, handler)` / `stream_with(method, path, layers, handler)` で、Server-Sent Events（SSE）や大容量ストリームを扱えます。

```shiki
import michi
import std.http
import std.web

struct Feed {}

impl michi.StreamHandler for Feed {
  async fn stream(self: Self, _ctx: michi.Context, item: web.StreamIncoming) -> Result[Unit, String] effects { Async, Network } {
    await michi.events(item, [http.server_event("hello")])
  }
}
```

- 共通のエラー整形やセキュリティヘッダー・`Server-Timing` などの `after` 処理をストリーム送信前に適用したい場合は、`StreamHandler.stream_with(ctx, item, output)` を実装し、送信開始前に一度だけ `await output.render(ctx, outcome, true)` を呼び出します。
- 従来の `StreamHandler.stream` を直接実装する場合は、送信・エラー処理・終了をハンドラ側で管理します。

## 静的ファイル配信（`michi.static`）

`michi.static` は WASI コア互換性を保つため `FileSystem` 依存モジュールとして分離されています。`Files` は `StreamHandler` を実装しており、`stream` ルートとして登録します。

```shiki
import michi
import michi.static as assets

let app = michi.router()
  .use_mw(michi.secure_headers())
  .stream("GET", "/assets/*path", assets.Files {
    root: "public",
    cache_seconds: 60,
    max_bytes: 65536,
  })
```

- `root` は Shiki のファイルポリシーのルートからの相対ディレクトリです（公開専用ディレクトリのみを指定してください）。
- パストラバーサル（`..` 等）を拒否し、`ETag` / `If-None-Match`（304）、`Cache-Control`、`web.media_type` を自動で処理します。
- 送信前に `StreamOutput.render` を呼ぶため、ルーターの `recover_error` や `secure_headers`・`cors`・`server_timing` も連動します。

## リバースプロキシ（`michi.proxy`）

`proxy.upstream(address, strip, prefix, timeout_ms)?` は `Handler` と `StreamHandler` の両方を実装しているため、バッファ型（`any` / `get` 等）とストリーミング型（`stream`）のどちらにも登録できます。

```shiki
import michi
import michi.proxy

let up = proxy.upstream("127.0.0.1:18768", "/api", "/v1", 2000)?
  .with_stream_limit(8 * 1024 * 1024)?

let app = michi.router()
  .use_mw(michi.bearer_auth(Staff {}))
  .stream("GET", "/api/*rest", up)
```

- パス先頭の `strip` をセグメント単位で `prefix` に置換します（空文字列なら置換なし）。
- 転送する要求ヘッダーは `Accept`、`Accept-Language`、`Accept-Encoding`、`Content-Type`、`Content-Encoding`、`If-None-Match`、`If-Modified-Since` に限定され、`Host`・認証情報・`Cookie`・`Forwarded` 系は転送しません。
- 上流への接続失敗や既知のサイズ超過は `502`、タイムアウトは `504` として `recover_error` に渡されます（平文 HTTP のため信頼できる内部通信先のみ許可してください）。

## テンプレート・SSR・静的サイト生成（SSG）

`michi.pages` は許可リスト制の安全な HTML ビルダー、共通レイアウトによる SSR、およびソケット不要のスナップショット出力（SSG）を提供します。

```shiki
import michi
import michi.pages as p

struct Frame {}
impl p.Layout for Frame {
  fn render(self: Self, _ctx: michi.Context, data: p.Page) -> Result[p.Html, michi.Error] {
    let head = p.element("head", [], [p.element("title", [], [p.text(data.title)])?])?
    let body = p.element("body", [], [data.body])?
    Ok(p.join([p.unsafe_raw("<!doctype html>"), p.element("html", [("lang", "ja")], [head, body])?]))
  }
}

struct Profile {}
impl p.View for Profile {
  fn page(self: Self, ctx: michi.Context) -> Result[p.Page, michi.Error] {
    let name = ctx.param_opt("name").unwrap_or("一覧")
    Ok(p.Page { title: name, body: p.element("h1", [], [p.text(name)])?, .. })
  }
}

async fn main() -> Result[Unit, String] effects { Async, Clock, Network, Console } {
  let site = p.site(Frame {})
    .page("/", Profile {})
    .page("/people/:name", Profile {})
  let output = await p.snapshots(site.app, ["/", "/people/mika", "/people/taro"])?
  println(output)
  Ok(())
}
```

- `p.text` は動的テキストをエスケープし、`p.element` は許可リストに含まれるタグ・属性のみを受け付けます（リンクはサイト内絶対パスに制限）。信頼できる静的マークアップのみ `p.unsafe_raw` を使います。
- 出力されたスナップショット JSON を付属の `scripts/ssg.py` にパイプすると、静的 HTML ファイル群を生成できます（ホスト別ルーティング時は `p.snapshots_for_host(app, "site.example", paths)` を使用）。

```sh
(cd examples/pages && shiki run) | python3 scripts/ssg.py dist
```

- `/` は `dist/index.html`、`/people/mika` は `dist/people/mika/index.html`（`--flat` 指定時は `dist/people/mika.html`）として書き出されます。

## Native AOT と WASI 0.2（Wasmtime / Fermyon Spin）

Michi のコア（`michi.router()`・`michi.table`・ミドルウェア・`Locals`・認証・エラー処理）は `FileSystem` や `Environment` に依存しないため、同じルーター定義を Interpreter・Native AOT・WASI 0.2 で共用できます。

### WASI 0.2 ハンドラ（`wasi:http/proxy@0.2.0`）

WASI 向けには `pub async fn handle(req: http.Request, _scheme: String, authority: String)` を公開し、`:authority` ヘッダーを補って `app.fetch` を呼びます。

```shiki
import michi
import std.http

pub async fn handle(req: http.Request, _scheme: String, authority: String) -> Result[http.Response, String] effects { Async, Clock, Network, Console } {
  let app = michi.router()
    .get("/hello/:name?", Hello {})
    .get("/items/:id{[0-9]+}", Item {})
  app.check()?
  Ok(await app.fetch(req.with_header(":authority", authority)))
}
```

Fermyon Spin の `spin.toml` 設定例:

```toml
spin_manifest_version = 2

[application]
name = "michi"
version = "0.1.0"

[[trigger.http]]
route = "/..."
component = "api"

[component.api]
source = "handler.wasm"
allowed_outbound_hosts = []

[component.api.build]
command = "shiki build --target wasip2 -o handler.wasm"
```

ビルドと実行（`std.regex` を含むモジュールは線形メモリを 2 つ使うためプーリングを無効化します）:

```sh
# WASI 0.2 ビルド
shiki build --target wasip2 -o handler.wasm

# Wasmtime 51 で実行
wasmtime serve -O pooling-allocator=n -S cli=n --addr 127.0.0.1:8080 handler.wasm

# Fermyon Spin 4.4.0 で実行
spin up --disable-pooling --listen 127.0.0.1:8080

# Native AOT ビルドと実行
shiki build --target native -o ./target-native
./target-native --policy policy.json
```

### ターゲット別の対応範囲

| 機能 | Interpreter | Native AOT | WASI 0.2 |
| --- | --- | --- | --- |
| `table` と名前付き `dispatch` | 対応 | 対応 | Wasmtime / Spin |
| `router`、非同期 `Handler`、`Middleware`、標準エラー | 対応 | 対応 | Wasmtime / Spin |
| 独自型の `LocalKey`（`json_key` / `local_key`） | 対応 | 対応 | 対応 |
| `michi_json` の直接登録 | Core VM に制限あり | 対応（Stage 2） | JSON デコード未対応 |
| 契約からの生成アダプタ | 対応 | 未検証 | 未検証 |
| 接続元・WebSocket | `serve_stream` | `transport` + `std.web` | ホスト依存（保証外） |
| 静的ファイル / SSG | 静的配信・SSG | ホスト権限に依存 | ホスト側で SSG 実行 |
