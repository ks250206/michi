---
title: 導入と最初のルーター
description: Michi（道）を Shiki プロジェクトに追加し、最小のハンドラ定義、JSON 入出力、通信なしの単体テストを実行する手順です。
---

**Michi（道）** は [Shiki](https://ks250206.github.io/shiki-lang/) 向けの軽量・型安全な HTTP ルーターです。HTTP の解析、TLS、WebSocket アップグレードの検証、セキュリティポリシーの適用は標準ライブラリ `std.http` と `std.web` に委ね、Michi はルーティング・グループ化・ミドルウェア・入力検証・エラー整形を担います。

## 動作環境

- **Shiki v0.15.2** 以降（Edition 2026）
- Native AOT のビルドには C コンパイラが必要です
- WASI 0.2 の動作確認には Wasmtime 51 または Fermyon Spin 4.4.0 を利用できます

## 依存関係の追加

自分の Shiki プロジェクトの `shiki.toml` に `michi` を追加します。ローカルにクローン済みのリポジトリを参照する場合は `shiki add` コマンドも利用できます。

```sh
shiki add michi --path ../michi
```

`shiki.toml` の記述例は次のとおりです。

```toml
[package]
name = "my_api"
version = "0.1.0"
edition = "2026"

[dependencies]
michi = { path = "../michi" }
```

## 最小のルーターと通信なしテスト

Michi では各ルートに `michi.Handler`（非同期）または `michi.SyncHandler`（同期）を実装した構造体・列挙型を渡します。設定や共有状態はその値に持たせ、並行処理のため `Send + Sync` を満たす必要があります。

構築したルーターは `app.check()` でパス競合や正規表現エラーを起動前に検査でき、`await app.fetch(req)` を使うとソケットを開かずにテストできます。

```shiki
import michi
import std.http
import std.bytes

struct Health {}

impl michi.SyncHandler for Health {
  fn respond(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] {
    ctx.text(http.StatusOk, "ok")
  }
}

struct Hello {}

impl michi.Handler for Hello {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    let name = ctx.param_opt("name").unwrap_or("world")
    ctx.text(http.StatusOk, "Hello, " + name)
  }
}

@test async fn hello() effects { Async, Network, Clock, Console } {
  let app = michi.router()
    .get_sync("/health", Health {})
    .get("/hello/:name?", Hello {})

  assert app.check().is_ok()

  let health = await app.fetch(http.get("/health"))
  assert health.status == 200

  let default_res = await app.fetch(http.get("/hello"))
  assert default_res.status == 200
  assert bytes.from_utf8(default_res.body) == Ok("Hello, world")

  let named_res = await app.fetch(http.get("/hello/michi"))
  assert named_res.status == 200
  assert bytes.from_utf8(named_res.body) == Ok("Hello, michi")
}
```

接続元 IP を指定してテストしたい場合（レート制限や IP 制限、ロガーの検証など）は `app.fetch_from(req, Some("127.0.0.1:1234"))` を使います。

## リクエスト読み取りと JSON 応答

`michi.Context` はリクエスト本体 `req`、パスパラメータ `params`、接続元 `remote_addr`、一致したルートパターン `route`、リクエスト単位の共有領域 `locals` を持ちます。

| 用途 | メソッド / 関数 |
| --- | --- |
| パスパラメータ | `ctx.param("id")`、`ctx.param_opt("id")`、`ctx.param_int("id")` |
| クエリ・ヘッダー・Cookie | `ctx.query()`、`ctx.query_param("page")`、`ctx.header("x-id")`、`ctx.bearer_token()`、`ctx.cookies()`、`ctx.cookie("session")` |
| 本文の読み取り | `ctx.text_body()`、`ctx.form(limit)`、`michi.json_body[T](ctx)`、`await michi.with_json[T](ctx, handler)` |
| レスポンス生成 | `ctx.text(status, body)`、`ctx.html(status, body)`、`ctx.redirect(status, location)`、`ctx.empty(status)`、`michi.json(status, value)` |

JSON を送受信する DTO には `pub` な構造体とフィールドを定義し、必要に応じて `@serde(...)` を付与します。

```shiki
import michi
import std.http

@serde(deny_unknown_fields)
pub struct Message {
  pub text: String,
}

struct CreateMessage {}

impl michi.Handler for CreateMessage {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    let msg = michi.json_body[Message](ctx)?
    if msg.text.trim().is_empty() {
      return Err(michi.UnprocessableEntity("text must not be empty"))
    }
    michi.json(http.StatusCreated, msg)
  }
}
```

- `Content-Type`・UTF-8・JSON 構文・DTO デコードの失敗は自動的に **400 Bad Request** になります。
- ドメイン制約の検査結果（`Result[T, String]`）は `michi.validate(result)?` で **422 Unprocessable Entity** に変換できます。
- 既定では `michi.Internal` の内部メッセージはクライアントへ露出せず、汎用の 500 応答を返します。

## エラー応答のカスタマイズ

ルートルーター（または後述の `scope`）に `recover_error` と `not_found` を設定すると、エラーや 404 の応答形式をアプリ全体で統一できます。

```shiki
struct ApiErrors {}

impl michi.ErrorHandler for ApiErrors {
  fn render(self: Self, _ctx: michi.Context, err: michi.Error) -> http.Response {
    match err {
      michi.InvalidInput(status, source, field) => {
        http.text(status, source + "." + field).unwrap()
      },
      _ => michi.default_error(err),
    }
  }
}

let app = michi.router()
  .recover_error(ApiErrors {})
  .post("/v1/messages", CreateMessage {})
```

## サーバーとして起動する

テストしたルーターは、そのまま `michi.serve` や `michi.serve_stream_until_signal` に渡して HTTP / WebSocket サーバーとして起動できます。

```shiki
import michi
import std.web

async fn main() -> Result[Unit, String] effects { Async, Console, Clock, FileSystem, Network, Process } {
  let app = michi.router()
    .use_mw(michi.logger())
    .get_sync("/health", Health {})
    .post("/v1/messages", CreateMessage {})

  let config = michi.ServeConfig { limit: 40, response_timeout_ms: Some(15000), .. }
  let server = await web.listen_stream("127.0.0.1:8763", web.stream_options())?
  let stopped = await michi.serve_stream_until_signal(server, app, config, 5000)?
  println(stopped)
  Ok(())
}
```

## 次のステップ

- [ルーティング](../routing/) でパス制約、ホスト分岐、`group` / `scope` / `mount` を学ぶ
- [ミドルウェアとセキュリティ](../middleware/) で認証・ガード・入力検証・キャッシュを組み合わせる
- [サーバー・WebSocket・SSG・WASI](../runtime/) で実運用向けの実行形態を選ぶ
