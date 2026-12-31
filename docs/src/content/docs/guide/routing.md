---
title: ルーティング
description: Michi のパス構文、照合優先順位、正規表現パラメータ制約、ホスト分岐、group / nest / scope / mount、末尾スラッシュ、メソッド上書き、ネゴシエーション、開発用検査を解説します。
---

Michi のルーターは純 Shiki で実装されたセグメント単位のプレフィックス木（Segment Trie）を使い、パス形状の優先順位と重複登録の検証を一貫して行います。

## HTTP メソッドの登録

`michi.router()` は非同期ハンドラ（`Handler`）と同期ハンドラ（`SyncHandler`）の両方を受け取ります。

| 用途 | 非同期 (`Handler`) | 同期 (`SyncHandler`) |
| --- | --- | --- |
| 標準メソッド | `get` / `post` / `put` / `patch` / `delete` / `head` / `options` | `get_sync` / `post_sync` / `put_sync` / `patch_sync` / `delete_sync` / `head_sync` / `options_sync` |
| 全メソッド一致 | `any(path, handler)` | `any_sync(path, handler)` |
| 任意メソッド指定 | `on(method, path, handler)` | — |
| ルート単位の層付き | `on_with(method, path, layers, handler)` | `on_sync_with(method, path, layers, handler)` |

WebSocket 用の `ws` / `ws_with`、ストリーミング用の `stream` / `stream_with` も同じルーターに登録できます（詳細は[サーバー・WebSocket・SSG・WASI](../runtime/)を参照）。

### 自動応答と重複チェック

- **起動前検査 (`app.check()`)**: 同一メソッドで `/:id` と `/:name` を重ねるような競合、不正なパス構文、正規表現の上限超過などを `Result[Unit, String]` として検出します。サーバー起動時には自動で検査され、無効なルーターで `fetch` を呼ぶと 500 を返します。
- **404 / 405**: 未登録パスは `404 Not Found`、パス一致後にメソッドが合わない場合はソート済み `Allow` ヘッダー付きの `405 Method Not Allowed` を返します。
- **自動 HEAD / OPTIONS**: `GET` のみ登録されたパスへの `HEAD` は `GET` ハンドラの結果から本文を除いて応答します。未登録の `OPTIONS` には `Allow` ヘッダー付きの `204 No Content` を返します。

## パス構文と照合優先順位

セグメントごとに次の優先順位で探索し、パス形状を確定してからメソッドを選びます。

| 優先順 | パターン | 意味 | 例 |
| :---: | --- | --- | --- |
| 1 | 静的セグメント | 完全一致 | `/users/me` |
| 2 | 制約付き `:name{式}` | デコード後の 1 セグメント全体を正規表現で照合 | `/posts/:id{[0-9]+}` |
| 3 | パスパラメータ `:name` | 単一セグメント（`/` を含まない） | `/users/:id/posts/:post_id` |
| 4 | ワイルドカード `*name` | 末尾の残りパス全体（末尾セグメントのみ許可） | `/assets/*filepath` |

- **パス確定優先**: たとえば `GET /items/new` と `POST /items/:id` がある場合、`POST /items/new` は静的パス `/items/new` に確定して `405` となり、`:id` にはフォールバックしません。
- **デコードと安全性**: リクエストパスはクエリを除いて `/` で分割してから一度だけパーセントデコードします。不正なエスケープやエンコードされた区切り文字（`%2F`、`%5C`）は `400 Bad Request` で拒否します。
- **一致パターンの参照**: `ctx.route` で登録パターン（例: `Some("/users/:id")`、未一致時は `None`）を取得できます。

### 省略可能な末尾パラメータ `:name?`

末尾セグメントに `?` を付けると省略可能になります。

- `/posts/:id?` は `/posts` と `/posts/42` に一致し、`/posts/` には一致しません。
- `ctx.param_opt("id")` は省略時に `None`、指定時に `Some("42")` を返します（`ctx.param("id")` は省略時にエラーになります）。
- 省略可能ルートは省略時と指定時の両方を登録するため、同一メソッドの `/posts` や `/posts/:slug` と併用すると重複エラーになります。静的パス `/posts/new` とは併用でき、静的パスが優先されます。

### 正規表現によるパラメータ制約 `:name{式}`

`:name{正規表現}` は `michi.router()` と `michi.table` の両方で利用できます。

| パターン | 一致する例 | 一致しない例 |
| --- | --- | --- |
| `/posts/:id{[0-9]+}` | `/posts/42`、`/posts/%34%32` | `/posts/42a` |
| `/photos/:file{.+[.](jpg\|png)}` | `/photos/雪.png` | `/photos/dir/a.jpg` |
| `/archive/:year{[0-9]{4}}?` | `/archive`、`/archive/2026` | `/archive/`、`/archive/26` |

- 正規表現内の括弧は追加のキャプチャパラメータを作りません。省略指定の `?` は閉じ波括弧 `}` の直後に書きます。
- 同じ位置に異なる式を登録した場合は初回登録順に試行し、後続パスが一致しなければ次の候補へ戻ります。
- 式は `std.regex` に従い、全体一致用の `\A(?:…)\z` を含めて UTF-8 で 1,024 バイト以内、各ノード最大 16 種類まで登録できます。
- ReDoS や過剰評価を防ぐため、1 リクエストの正規表現照合は 128 回・合計 65,536 バイトまでに制限され、超過時は `400` を返します。

## グループ化・スコープ・外部アプリのマウント

### `group` と `nest`

`group(prefix, sub)`（`nest` も同等）は、子ルーターの全ルートに `prefix` を結合します。子ルーターの `/` は `prefix` 自身に割り当てられ、子に登録された `use_mw` はその配下だけに適用されます。

```shiki
let users = michi.router()
  .use_mw(michi.bearer_auth(Staff {}))
  .get("/", ListUsers {})
  .get("/:id", GetUser {})

let app = michi.router()
  .use_mw(michi.logger())
  .get_sync("/health", Health {})
  .group("/v1/users", users)
```

### `scope`（グループごとのエラー・404 処理）

`group` や `nest` では子ルーターに `not_found` や `recover_error` を設定すると `check()` でエラーになります。範囲ごとに 404 やエラー整形を切り替えたい場合は `scope(prefix, sub)` を使います。

```shiki
let api = michi.router()
  .not_found(ApiMissing {})
  .recover_error(ApiError {})
  .get("/items/:id", ReadItem {})

let app = michi.router()
  .recover_error(SiteError {})
  .scope("/api", api)
```

- 各設定は最も内側の `scope` が優先され、省略した設定は親、最終的に既定処理へフォールバックします。
- 404 や 405 でも対象 `scope` のミドルウェアが実行され、エラー変換後に通過済みの層の `after` が子から親へ呼ばれます。
- 兄弟パスや `/api2` のような別プレフィックスには `/api` の設定は適用されません。

### `mount`（外部 `HttpApp` の接続）

`michi.HttpApp` トレイトを実装した別アプリをプレフィックス配下に委譲できます。

```shiki
struct Legacy {}

impl michi.HttpApp for Legacy {
  async fn fetch(self: Self, req: http.Request) -> Result[http.Response, michi.Error] effects { Async } {
    Ok(http.text(200, req.method + " " + req.path).unwrap())
  }
}

let app = michi.router()
  .mount("/legacy", true, Legacy {})   // /legacy/a -> /a に変換して渡す
  .mount("/keep", false, Legacy {})    // 元のパス /keep/a を保持して渡す
```

- 第 2 引数 `strip` が `true` の場合、`/legacy` は `/`、`/legacy/a%20b?x=1` は `/a%20b?x=1` として委譲されます。
- 親のミドルウェアと本文上限が適用され、委譲先が返した `Err` は親の `recover_error` に渡されます。
- `mount` と `scope` のプレフィックスには `/` または `/api/v1` のような静的パスのみ指定できます（末尾スラッシュやパラメータは不可）。

## ルート単位のミドルウェア

特定のメソッドとパスだけにミドルウェアを適用するには `on_with` / `on_sync_with` / `ws_with` / `stream_with` を使います。

```shiki
let app = michi.router()
  .get("/users", ListUsers {})
  .on_with("POST", "/users", [michi.bearer_auth(Staff {}), Validate {}], CreateUser {})
```

- 親 → グループ → ルートの順で `prepare_locals` と `before` を実行し、`after` は通過済みの層だけを逆順に実行します。
- `GET` から補完された `HEAD` は `GET` の層を通ります。自動 `OPTIONS` は `Access-Control-Request-Method` がある場合のみ指定メソッドの層とパス引数を使います。

## ホスト別ルーティング

`host(name, sub)` で同じパスをホストごとに別ルーターへ分岐できます（`michi.router()` と `michi.table` で共通）。

```shiki
let api = michi.router().get("/", Api {})
let admin = michi.router()
  .use_mw(michi.bearer_auth(Staff {}))
  .get("/", Dashboard {})

let app = michi.router()
  .host("api.example", api)
  .host("admin.example", admin)
```

- 先にホストを確定し、そのホスト内だけでパス・メソッド・自動 HEAD / OPTIONS / Allow を解決します。登録済みホストで 404 / 405 になっても親のルートにはフォールバックしません。
- 未登録ホストに対しては親に直接登録したルートのみが対象になります。
- ホスト全体で独自のエラー処理を使うには `host("api.example", michi.router().scope("/", api))` とします。ホストの入れ子や正規化後の重複は `check()` でエラーになります。
- 登録名はポートなしの ASCII ホスト名（IDN は Punycode）または `[2001:db8::1]` 形式の IPv6 です。ワイルドカードは使用できません。
- `Host` と `:authority` の両方が欠落している場合、重複・不正、または両者の不一致は `400` です。`Forwarded` / `X-Forwarded-Host` は参照しません。WASI など HTTP/2 `:authority` を渡せる環境では `req.with_header(":authority", authority)` を使用します。

## 末尾スラッシュとメソッド上書き

```shiki
let app = michi.router()
  .method_override()
  .use_mw(michi.trailing_slash(michi.RemoveSlash))
  .delete("/items/:id", Remove {})
```

- **`trailing_slash(AddSlash | RemoveSlash)`**: 既定では末尾スラッシュを区別します。このミドルウェアを有効にすると通常の `GET` / `HEAD` に対してクエリを保持した `308 Permanent Redirect` を返します（`/`、連続スラッシュ、Upgrade、その他のメソッドは対象外）。
- **`method_override()`**: ルートルーターでのみ有効化できます。`POST` リクエストの `X-HTTP-Method-Override` ヘッダーから `PUT`・`PATCH`・`DELETE` の単一値のみを受け入れ、照合前に `ctx.req.method` を上書きします（重複や不正値は `400`）。変換時は `ctx.overridden_from` が `Some("POST")` になり、`logger()` は `POST->DELETE` のように記録します。

## 表現と言語のネゴシエーション

`michi.negotiation` を使うと `Accept` / `Accept-Language` ヘッダーから最適な表現を選択できます。

```shiki
import michi.negotiation as n

let media = n.media(ctx.req, ["text/plain", "text/html"])?
let locale = n.locale(ctx.req, ["ja-JP", "en-US"])?
let text = if locale.language == "ja" { "こんにちは" } else { "Hello" }
let res = if media == "text/html" {
  ctx.html(http.StatusOk, text)?
} else {
  ctx.text(http.StatusOk, text)?
}
Ok(n.vary(n.vary(res, "Accept"), "Accept-Language").with_header("content-language", locale.tag))
```

- ヘッダーがない場合は先頭候補が選ばれます。候補が空または受け入れ可能な候補がない場合は `406` エラーを返します。
- `n.language(req, candidates)` は言語タグ文字列を、`n.locale(req, candidates)` は `std.i18n.Locale` を返します。
- `n.vary(res, header_name)` は既存の `Vary` ヘッダーや `*` を壊さずに項目を追加します。

## 開発用のルート一覧と診断

登録済みルートとミドルウェア構成、特定リクエストの照合結果を開発時に確認できます。

- `app.routes_info() -> Array[RouteInfo]`: ホスト・メソッド・パス・種別・ミドルウェア名の配列を返します。
- `app.show_routes() -> String`: 次のような読みやすい一覧文字列を返します。

```text
a.example GET /api/files/*name sync [Logger, Etag, Compression]
```

- `app.explain(req) -> String`: 実際のルーティング規則に従って照合結果（例: `HEAD via GET /api/files/*name`、404 の不一致理由、405 の許可メソッド）を返します。ハンドラや認証は実行せず、パラメータ値や本文は出力しません。
