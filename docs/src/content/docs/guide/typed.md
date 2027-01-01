---
title: 型付きルート・契約生成・拡張
description: michi.table による ADT ルーティングと共有状態、追加エフェクト向けの michi.dispatch、Native AOT 向けの型付き JSON 登録（michi_json）、OpenAPI・Shiki RPC・TypeScript SDK 生成、拡張ポイントを解説します。
---

標準の `michi.router()` に加えて、Michi は列挙型（ADT）による網羅的ルーティング、追加エフェクト（`Database` / `Random` など）を扱うディスパッチ、Native AOT 向けの型付き JSON ハンドラ登録、契約 JSON からのコード生成を備えています。

## ルートの登録方法を選ぶ

| 入口 | 向いている用途 | ハンドラのエフェクト |
| --- | --- | --- |
| `michi.router()` | ルートごとの `Handler`、グループ別 `Middleware`、WebSocket、ストリーム | `Async, Clock, Network, Console` の範囲 |
| `table.fetch` / `table.fetch_with_state` | `enum` による網羅的 `match`、型付き共有状態 `StateContext[S]`、最小エフェクト | `Async` + 任意の追加エフェクト |
| `michi.app(routes)` + `michi.dispatch` | `michi.table` の網羅性とアプリ共通 `Middleware`、DB・乱数等の追加エフェクトを併用 | `Async, Clock, Network, Console` + 任意の追加エフェクト |
| `michi_effects.router[H]()` | ハンドラごとに DB や乱数を使うバッファ型 HTTP（Shiki v0.14.3、Native AOT） | `Async, Clock, Network, Console` + `H` に指定した追加エフェクト |

## Router で State と型付き入出力を使う

`michi.with_state(router, state)` に設定やサービスをまとめて渡すと、ルート登録時にファクトリが一度だけ呼ばれます。各ハンドラには必要な値だけを持たせられます。

```shiki
import michi
import michi.extract as x
import std.http

struct Config { greeting: String }
struct Welcome { greeting: String }

async fn welcome(greeting: String, args: (String, Int)) -> Result[String, michi.Error] effects { Async } {
  Ok(greeting + ", " + args.0 + " #" + args.1.to_string())
}

impl michi.Handler for Welcome {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    await michi.invoke(ctx, self.greeting, x.pair(x.path("name"), x.query_int("n")), welcome)
  }
}

fn routes(config: Config) -> michi.Router {
  michi.with_state(michi.router(), config)
    .get("/welcome/:name", fn(c: Config) { Welcome { greeting: c.greeting } })
    .into_router()
}
```

`greeting` が `"Hello"` のとき、`GET /welcome/michi?n=2` は `Hello, michi #2` を返します。`n` が欠落、重複、整数への変換失敗のいずれかなら、`welcome` を呼ばずに `InvalidInput` を返します。既定は 400 で、`recover_error` で表示を変更できます。

- `StateRouter` は `get`、`post`、任意のメソッド用の `on` と `on_sync`、ミドルウェア用の `use_mw` を提供します。`into_router()` で通常の Router に戻ります。状態には `Send + Sync` が必要です。更新を共有する場合は `Mutex` などを渡します。
- `Extractor[T]` はリクエストごとにハンドラ内で組み立てます。`x.path`、`x.query`、`x.header`、`x.cookie`、`x.form(name, limit)` は文字列、`x.path_int` と `x.query_int` は整数を返します。`x.json[User]()` は JSON を DTO に変換します。`x.extension(key)` はミドルウェアが設定した必須のリクエストローカルを読み、未設定なら内部エラーを返します。
- `x.pair(a, b)` は左から順に読み、最初のエラーで止まります。任意項目や配列には `x.fields(source, decode)` で `validation.Fields` の `optional` や `many` が使えます。独自の読み取り処理には `michi.extractor(read)` を使います。
- `michi.invoke` は抽出結果を非同期関数に渡し、成功値を `IntoResponse` で変換します。`String` は 200 のテキスト、`http.StatusCode` は指定ステータスの空の応答、`http.Response` はそのまま返します。独自型には `michi.IntoResponse` を実装できます。同期ハンドラでも `input.extract(ctx)?` と `michi.into_response(value)` を個別に使えます。

[JSON の応答、並行リクエスト、同期ハンドラのテスト](https://github.com/ks250206/michi/blob/main/tests/endpoints.shiki) と [WASI の実装例](https://github.com/ks250206/michi/blob/main/examples/wasi/src/main.shiki) も参照してください。

## `michi.table` と型付き共有状態

`michi.table` はルートをユーザー定義の `enum` 値に割り当て、コンパイラの網羅性検査を活かしたルーティングを実現します。アプリ全体で共有する設定やサービスは `table.with_state(routes, state)` で型付きに注入できます（`Send + Sync` が必要）。

```shiki
import michi.table
import std.http

struct Config { greeting: String }
enum Page { Hello }

async fn handle(page: Page, ctx: table.StateContext[Config]) -> Result[http.Response, table.Error] effects { Async } {
  match page {
    Hello => {
      let name = ctx.request.param("name")?
      ctx.request.text(http.StatusOk, ctx.state.greeting + ", " + name)
    },
  }
}

@test async fn greeting() effects { Async } {
  let hello = table.routes[Page]().on("GET", "/:name", Hello)
  let routes = table.routes[Page]().group("/hello", hello)
  let app = table.with_state(routes, Config { greeting: "Hello" })
  assert app.check().is_ok()

  let res = await table.fetch_with_state(app, http.get("/hello/michi"), None, handle)
  assert res.status == 200
}
```

- `ctx.state` には共有設定・依存サービス、`ctx.request` にはリクエスト単位の `Context` が入ります。共有状態の更新が必要なカウンターなどには `Mutex[Int]` を使い、リクエスト固有情報は `Locals` に保持してください。
- ストリームを直接制御する場合は `app.select(req, peer)` を使います。一致時は `Ok((target, state_ctx))`、自動 OPTIONS や 404 など即時応答が確定した場合は `Err(reply)` を返します。

## 追加エフェクトとミドルウェアの併用（`michi.dispatch`）

`Database` や `Random` など `Handler` トレイト外の追加エフェクトを使いつつ、`secure_headers` や `logger` などの共通ミドルウェアも適用したい場合は `michi.app(routes)` と `michi.dispatch` を使います（実験的 API）。

```shiki
import michi
import michi.table
import std.http

enum Route { Draw, Read }

async fn run(route: Route, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async, Random, Database } {
  match route {
    Draw => {
      let Ok(data) = await Random.bytes(8) else { return Err(michi.Internal("random unavailable")) }
      ctx.text(http.StatusOk, data.len().to_string())
    },
    Read => {
      let id = ctx.param_int("id")?
      ctx.text(http.StatusOk, id.to_string())
    },
  }
}

let routes = table.routes[Route]()
  .on("GET", "/draw", Draw)
  .on("GET", "/items/:id", Read)

let api = michi.app(routes).use_mw(michi.secure_headers())
api.check()?
let res = await michi.dispatch(api, req, None, run)
```

ハンドラ関数をテーブルに格納せず呼び出し時に渡す設計のため、DB を使うアプリだけが `Database` エフェクトを宣言できます。

## DB や乱数を使うハンドラの直接登録（`michi_effects`）

Shiki v0.14.3 の Native AOT では、[サンプルの依存関係](https://github.com/ks250206/michi/blob/main/effects/example/shiki.toml) のように同じリビジョンの `michi` と `michi_effects` を指定します。`import michi_effects as fx` を追加し、各ハンドラが必要とする効果を `fx.Handler` に指定してください。

```shiki
struct Read { db: String }
impl fx.Handler[Database] for Read {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async, Database } {
    await michi.invoke(ctx, self.db, x.path_int("id"), lookup)
  }
}
```

[実行例](https://github.com/ks250206/michi/blob/main/effects/example/src/main.shiki) の `lookup` は DB 名と整数を受け取り、SQLite の結果を文字列で返します。`x` は `michi.extract` です。不正な ID はクエリを実行する前に 400 になります。

```shiki
let api = fx.router[dyn fx.Handler[Database, Random] + Send + Sync]()
  .get("/items/:id", Read { db: "sample" })
  .post("/draw", Draw {})
  .get("/health", Health {})
  .use_mw(michi.secure_headers())
let res = await fx.fetch(api, http.get("/items/42"), None)
```

`fx.fetch` と `fx.serve` の呼び出し元には、ルーターで使う効果の宣言が必要です。ホスト側でも [ポリシー](https://github.com/ks250206/michi/blob/main/effects/example/policy.json) でアクセスを許可してください。追加効果を使えるのはハンドラです。共通のミドルウェアは従来の効果の範囲で動作します。WebSocket とストリーミングには通常の Router を使います。

## 型付き JSON の直接登録（`michi_json` / Native AOT）

同梱の拡張パッケージ `michi_json`（リポジトリ内の `typed/`）を併用すると、`michi.with_json[T]` のラッパーを書かずに DTO を直接受け取るルートを登録できます。

```toml
[dependencies]
michi = { path = "../michi" }
michi_json = { path = "../michi/typed" }
```

```shiki
import michi
import michi_json as typed
import std.http

@serde(deny_unknown_fields)
pub struct Input {
  pub name: String,
}

struct Create {}

impl typed.JsonHandler[Input] for Create {
  async fn handle_json(self: Self, ctx: michi.Context, value: Input) -> Result[http.Response, michi.Error] effects { Async } {
    if value.name.trim().is_empty() {
      return Err(michi.InvalidInput(422, "json", "name"))
    }
    ctx.text(http.StatusCreated, value.name)
  }
}

fn routes() -> michi.Router {
  typed.post_json[Input, Create](michi.router(), "/users", Create {})
}
```

- `typed.post_json`・`typed.put_json`・`typed.patch_json` を提供します。
- DTO には `Codec + Send + Sync`、ハンドラには `JsonHandler[T] + Send + Sync` が必要です。デコード失敗はハンドラ実行前に `400` になります。
- **対応ターゲットの注意**: `michi_json` は **Stage 2 + Native AOT**（`shiki build --target native` / `shiki run --target native --policy FILE`）向けです。Shiki v0.14.1 では Core VM および WASI の総称 `Codec` メソッドに制限があるため、インタプリタや WASI では `michi.json_body` / `michi.with_json` または契約からの生成を利用してください。

## 契約からの OpenAPI・RPC・TypeScript SDK 生成

`api.json` にモデルとルートを定義すると、付属ジェネレータ `scripts/generate.py` が以下を一括生成します。

- **サーバー登録コード & 型付き Shiki RPC クライアント**（`src/generated.shiki`）
- **OpenAPI 3.1 仕様書**（`openapi.json`）
- **TypeScript SDK**（`sdk.ts`）

```json
{
  "title": "Notes",
  "version": "1.0.0",
  "models": {
    "Note": {
      "display_name": { "type": "String", "wire": "displayName", "minLength": 1 },
      "kind": { "type": "String", "enum": ["memo", "todo"] },
      "tags": { "type": "String[]", "optional": true }
    },
    "Problem": { "message": { "type": "String" } }
  },
  "groups": [
    {
      "prefix": "/v1",
      "routes": [
        {
          "name": "create",
          "method": "POST",
          "path": "/notes",
          "body": "Note",
          "responses": { "201": "Note", "409": "Problem" }
        },
        {
          "name": "remove",
          "method": "DELETE",
          "path": "/notes/:id",
          "responses": { "204": null }
        }
      ]
    }
  ]
}
```

```sh
python3 scripts/generate.py examples/contract/api.json examples/contract
```

生成されたハンドラトレイトを実装すると、入力デコードと `minLength` / `enum` の検証が完了した `input` を受け取れます。

```shiki
import generated as api
import michi
import michi.rpc

struct Notes {}
impl api.CreateHandler for Notes {
  async fn create(self: Self, _ctx: michi.Context, input: api.CreateInput) -> Result[api.CreateReply, michi.Error] effects { Async } {
    Ok(api.Create201(input.body))
  }
}

let routes = api.register_create(michi.router(), Notes {})

// 同じクライアント API を通信なし（rpc.Local）と HTTP（rpc.Remote）の両方で利用可能
let reply = await api.create(rpc.Local { app: routes }, api.CreateInput { body: note })
```

- Shiki クライアントの失敗は `rpc.Failure`（`Encode` / `TransportError` / `Unexpected` / `Decode`）で区別できます。HTTPS や独自認証を使う場合は `rpc.Transport` トレイトを実装します。
- Shiki コード自体から API 契約を記述したい場合は、エコシステムライブラリの [Keiyaku（契約）](https://ks250206.github.io/keiyaku/) も併せて検討してください。

## 拡張ポイントと設計の取り決め

Michi は用途別の公開トレイトを通じて拡張できます。

| トレイト | モジュール | 拡張用途 |
| --- | --- | --- |
| `Handler` / `SyncHandler` | `michi` | 非同期 / 同期ルートハンドラ |
| `Middleware` | `michi` | 共通の前処理・後処理・`Locals` 注入・本文変換・上限・期限 |
| `ErrorHandler` | `michi` | `michi.Error` → `http.Response` の統一変換 |
| `HttpApp` | `michi` | `mount` で接続する外部 HTTP アプリ |
| `SocketHandler` / `StreamHandler` | `michi` | WebSocket / SSE・大容量ストリームハンドラ |
| `Guard` | `michi.guard` | `every` / `some` / `when` / `except` で合成する認可条件 |
| `Verifier` / `BasicVerifier` | `michi` | Bearer / Basic 認証の検証バックエンド |
| `OriginPolicy` | `michi` | 動的 CORS のオリジン許可判定 |
| `Rule` | `michi.validation` | `check_input` で使う入力検証ルール |
| `Store` | `michi.caching` | 公開 GET キャッシュの外部ストア差し替え |
| `IdGenerator` | `michi` | `request_id_with` のカスタム ID 生成器 |
| `Layout` / `View` | `michi.pages` | SSR / SSG ページの共通レイアウトとビュー |
| `Transport` | `michi.rpc` | 生成 RPC クライアントの送信トランスポート |
| `JsonHandler[T]` | `michi_json` | Native AOT 向け型付き JSON ハンドラ |

### 互換性と安定度（0.x）

- 現行の `0.2.x` は開発版であり、v1.0 に向けた安定化対象は `michi.table` の基本 API、`Context` の取得系メソッド、標準エラーの HTTP ステータス、照合優先順位および自動 HEAD / OPTIONS の挙動です。
- 公開トレイト群、`michi.pages`、`michi.proxy`、`michi.dispatch`、コード生成、コンパイル先での動的ディスパッチは実験的位置づけです。
- 公開 API 全体は `python3 scripts/api_check.py` でスナップショット検査されており、破壊的変更はマイナー更新時に移行手順とともに案内されます。
