# michi（道）設計書

Shiki 言語向けの軽量・型安全な非同期 HTTP ルーター／Web フレームワーク **`michi`** の設計書。

---

## 1. 設計思想と責務の境界

`shiki-lang` 本体の標準ライブラリ（`std.http` / `std.web`）は、Go の `net/http` や Rust の `http` / `hyper` に相当する低〜中水準の堅実なプリミティブを提供する。`michi` はその上に純 Shiki パッケージとして構築し、アプリケーション開発で毎日必要になるルーティング・グループ化・ミドルウェア・入力検証・エラー整形を担う。

### 原則

1. **標準 `std.http` / `std.web` の上に薄く載せる**: 独自の HTTP パーサや独自ソケット実装は持たず、`http.Request` / `http.Response` / `web.serve_concurrent` / `web.serve_stream` をそのまま活かす。
2. **非同期ファースト＋純粋同期サポート**: Shiki の並行モデル（`async` / `await` スタックレス・コルーチン＋マルチスレッド実行器、ADR 0351 / 0352）に合わせ、基本ハンドラは `async fn` とする。一方、ヘルスチェック等の純粋処理向けに同期ハンドラ用の薄いアダプタ（`get_sync` / `sync`）も用意する。
3. **値セマンティクスと通信なしテスト**: ルーター構築は値指向のイミュータブル（またはビルダー連鎖）とし、ソケットを開かずに `await app.fetch(http.request("GET", "/..."))` で単体テストできる。
4. **マルチターゲット互換（Native / Wasmtime / Fermyon Spin）**:
   - Native AOT（`web.serve_concurrent` / `web.serve_stream`）・インタプリタ・**WASI 0.2 `wasi:http/proxy@0.2.0` ホスト（Wasmtime `wasmtime serve` / Fermyon Spin `spin up`）** のすべてで同じルーター定義を動かせることを第一級要件とする。
   - `wasi:http/proxy@0.2.0` ワールドには `FileSystem` / `Environment` が存在しないため、**コアルーター・ミドルウェア基盤は `FileSystem` / `Environment` に一切依存させない**（静的ファイル配信など `FileSystem` 依存機能は独立モジュールとして分離する）。
5. **型とエフェクトの明示性を活かす**: Shiki の `effects { ... }`・`Codec` トレイト・`invariant` / `newtype ... where ...`・網羅的 `match` を最大限に活かす。

---

## 2. ルーティング設計

### 2.1 パス構文と照合優先順位

| パターン | 意味 | 例 |
|---|---|---|
| 静的セグメント | 完全一致 | `/api/v1/users` |
| 制約付きパラメータ `:name{式}` | デコード後の1セグメント全体を正規表現で照合 | `/users/:id{[0-9]+}` |
| パスパラメータ `:name` | 単一セグメント（`/` を含まない、パーセントデコード済みを取得可） | `/users/:id/posts/:post_id` |
| 省略可能なパスパラメータ `:name?` | 末尾の1セグメントを省略可。省略時は `ctx.param_opt("name")` が `None` を返す | `/posts/:id?` |
| ワイルドカード `*name` | 末尾の残りパス全体（静的ファイル配信等に利用、パターンの末尾のみ許可） | `/static/*filepath` |

**優先順位（同一ノードの異なる正規表現は初回登録順）**:
1. 静的セグメント（`/users/me`）
2. 制約付きパラメータ（`/users/:id{[0-9]+}`）
3. パスパラメータ（`/users/:id`）
4. ワイルドカード（`/users/*rest`）

パスの形状を確定してから HTTP メソッドを照合する。例えば `GET /items/new` と `POST /items/:id` がある場合、`POST /items/new` は静的パスで `405` になり、別の形状にはフォールバックしない。

同一メソッド・同一形状での競合登録（例: `/users/:id` と `/users/:name` の重複）は構築時に検出して `Err`（または診断）で拒否する。

### 2.2 内部データ構造

- セグメント単位の **プレフィックス木（Radix / Segment Trie）** を純 Shiki で構成し、静的パスを優先して探索する。候補が複数あれば後続パスの不一致時に戻り、正規表現の評価には [照合上限](README.md#正規表現でパラメータを絞り込む) を設ける。
- 各ノードは HTTP メソッド（`GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS` 等）ごとのハンドラ表を持つ。
- [ホスト別ルーティング](README.md#ホスト別ルーティング) では、正規化したホスト名から専用の木とルート一覧を選ぶ。親の木は未登録ホスト専用で、選択後はホストをまたいで再探索しない。

### 2.3 自動 `404` / `405` / `HEAD` / `OPTIONS`

- **パス一致なし**: `404 Not Found`（カスタム `not_found` ハンドラ差し替え可）
- **パス一致あり・メソッド不一致**: 自動で **`405 Method Not Allowed`** を返し、許可メソッド一覧を昇順・重複なしで **`Allow`** ヘッダに付与する（例: `Allow: GET, HEAD, POST`）
- **`HEAD` 自動補完**: `GET` のみ登録されているパスに `HEAD` が来た場合、`GET` ハンドラのヘッダ／ステータスを保ちつつ本文を空にして返すオプションを既定有効にする
- **末尾スラッシュ方針**: 既定は厳格一致（`/users` と `/users/` を区別）。必要に応じて正規化ミドルウェアを提供

### 2.4 ルートグループ（`group` / `nest`）

```shiki
let v1_users = michi.router()
  .use_mw(require_auth)
  .get("/", list_users)
  .get("/:id", get_user)
  .post("/", create_user)

let app = michi.router()
  .use_mw(request_logger)
  .get_sync("/health", health_check)
  .group("/api/v1/users", v1_users)
```

- `group(prefix, sub_router)` は `sub_router` の全ルートに `prefix` を結合し、`sub_router` に登録されたグループ専用ミドルウェアをその配下のルートだけに適用する。
- 多段ネスト（`/api` → `/v1` → `/users`）に対応し、ミドルウェアは**外側（ルート）→ 内側（グループ）→ ハンドラ → 内側 → 外側**のオニオン順で実行される。
- `prefix` は先頭 `/` 正規化・重複 `/` 除去を行い、`sub_router` 側の `/` は `prefix` 自身にマップする。

---

## 3. `Context` とレスポンス構築

### 3.1 `Context` の構成

アプリ全体の状態が必要な場合は [`table.StateContext[S]`](README.md#アプリの設定やサービスを型付きで渡す) を使う。`state` にアプリ固有の型 `S`、`request` に以下のリクエスト単位の `Context` を持たせる。

```shiki
pub struct Context {
  pub req: http.Request,
  pub params: Array[(String, String)],
  pub remote_addr: Option[String],
  pub route: Option[String] = None,
  pub locals: Locals, // リクエストごとに初期化
}
```

[リクエスト単位の共有値](README.md#リクエスト単位で値を共有する) は各層の `prepare_locals` で更新し、同一リクエストの後続処理と `after` に渡す。

主なメソッド:
- **パラメータ**: `ctx.param("id") -> Result[String, Error]`、`ctx.param_int("id") -> Result[Int, Error]`
- **クエリ**: `ctx.query() -> Result[Array[(String, String)], Error]`、`ctx.query_param("page") -> Option[String]`
- **ヘッダ／認証**: `ctx.header("x-request-id") -> Option[String]`、`ctx.bearer_token() -> Option[String]`
- **Cookie**: `ctx.cookies() -> Result[Array[(String, String)], Error]`、`ctx.cookie("session") -> Option[String]`
- **ボディ**: `ctx.text_body() -> Result[String, Error]`、`ctx.json_body[T: Codec]() -> Result[T, Error]`、`ctx.form(limit) -> Result[Array[http.Part], Error]`
- **レスポンス生成**:
  - `ctx.text(status, body)`
  - `ctx.json[T: Codec](status, value)`
  - `ctx.html(status, body)`
  - `ctx.empty(status)`
  - `ctx.redirect(status, location)`

### 3.2 エラー表現（`michi.Error`）

```shiki
pub enum Error {
  BadRequest(String),
  Unauthorized(String),
  Forbidden(String),
  NotFound(String),
  MethodNotAllowed(Array[String]),
  PayloadTooLarge(String),
  UnprocessableEntity(String),
  Internal(String),
  Http(http.StatusCode, String),
}
```

- ハンドラ内で `?` で返された `Error` は、既定のエラーハンドラ（差し替え可能）により適切な HTTP ステータスとレスポンスへ変換される。
- `Internal` の詳細メッセージはセキュリティ上、既定ではクライアントへ露出せず汎用 500 本文を返す（サーバー側ログフックに渡す）。

---

## 4. ミドルウェアと Shiki の `effects` 設計

### 4.1 エフェクト集合の制約と現実的な解

Shiki では異なる `effects { ... }` を持つ非同期クロージャを同一の `Array[Route]` にそのまま混在させることはできない。これに対して `michi` は次の二段構えを取る：

1. **アプリ層でのエフェクト統一（標準 `Router`）**:
   - **v0.10.0 時点**: よく使うエフェクト構成ごとに型エイリアス／ハンドラシグネチャを揃えるか、アプリ固有の `Router` エフェクト集合で扱う。
   - **v0.11.0 以降（[`shiki-lang#730`](https://github.com/ks250206/shiki-lang/issues/730) エフェクトグループ導入後）**:
     アプリ側でエフェクトグループを定義し、ルーター全体で簡潔に共有できるようにする。
2. **行多相（`effects { Async | e }`）を保つ関数合成ヘルパー**:
   - `michi.compose_group(prefix, mw, handler)` のような関数合成 API も併設し、最小限のエフェクトだけを使いたい小規模サービスや WASI 0.2 ハンドラでは行多相のままゼロ摩擦で書けるようにする。

### 4.2 ミドルウェアの形

```shiki
// before / after / 早期返却（オニオンモデル）
// 認証失敗などで次を呼ばず即 Err / Response を返せる
```

標準同梱予定の組み込みミドルウェア:
- **`cors(http.CorsOptions)`**: プリフライト `OPTIONS` 応答＋レスポンスヘッダ付与
- **`logger(...)`**: メソッド・パス・ステータス・処理時間（`Clock.monotonic_nanos`）の計測と記録
- **`recover_error(on_error)`**: `michi.Error` → JSON / テキストエラー応答への統一変換
- **`bearer_auth(verify)`**: `Authorization: Bearer <token>` の抽出・検証
- **`static_files(root, options)`**: `web.media_type` ＋パストラバーサル拒否＋ `Cache-Control` / `ETag`

---

## 5. Serde / Zod 的バリデーションと型付きハンドラ

Shiki の `@serde(...)`（`Codec` トレイト）・`invariant`・`newtype ... where ...` を活かし、ボイラープレートの少ない入力検証フローを提供する。

### 5.1 2 段検証パターン（DTO → ドメイン型）

```shiki
@serde(rename_all = "camelCase", deny_unknown_fields)
struct CreateUserDto {
  name: String,
  age: Int,
}

struct CreateUser {
  name: String,
  age: Int,
  invariant !name.is_empty() && age >= 0 && age <= 150
}
```

1. `michi` の `post_json[CreateUserDto]`（または `ctx.json_body[CreateUserDto]()`）が JSON 構文・型・必須フィールド・未知フィールドを検査（失敗時は自動で `400 Bad Request` / `422 Unprocessable Entity`）。
2. ドメイン制約がある場合は `CreateUser.try_from(...)` で不変条件を検証（失敗時は `422` へマップするヘルパーを提供）。

### 5.2 ADT ルーティングとの共存

小〜中規模 API や網羅性検査を重視する場面向けに、パス照合結果をユーザー定義 `enum`（ADT）へ変換し、`match` で全ルートを漏れなく捌くヘルパーも検討対象とする。

---

## 6. サーバー接続・ストリーミング・WebSocket

### 6.1 サーバー起動と WASI 0.2（Wasmtime / Fermyon Spin）対応

- **Native AOT / インタプリタ**:
  - 通常サーバー: `michi.serve(server, app, options)` → 内部で `web.serve_concurrent`（および `web.serve_until_signal`）を駆動。
  - ストリーミング／SSE（`shiki-lang#705` / ADR 0383）: `michi.serve_stream(server, app, options)` で大容量アップロード／ダウンロード・SSE（`web.respond_events` / `web.send_event`）に対応。
- **Wasmtime（`wasmtime serve`）および Fermyon Spin（`spin up`）**:
  - `shiki build --target wasip2 -o handler.wasm` が標準 `wasi:http/proxy@0.2.0`（`export wasi:http/incoming-handler@0.2.0`）コンポーネントを出力する。
  - ゲスト側は `pub fn handle(req: http.Request) -> http.Response`（または `pub async fn handle(req: http.Request) -> Result[http.Response, String] effects { Async, ... }`）から `michi` のルーターを 1 行呼ぶだけでそのまま動作する。
  - **Wasmtime**: `wasmtime serve -S cli=n --addr 127.0.0.1:8080 handler.wasm`
  - **Fermyon Spin**: `spin.toml` で `[[trigger.http]] route = "/..."` に `source = "handler.wasm"` を割り当てて `spin up` で起動する（外向き通信を使う場合は `allowed_outbound_hosts` で許可）。
  - **モジュール分離要件**: `wasi:http/proxy@0.2.0` には `FileSystem` / `Environment` が存在しない（`shiki-lang` ADR 0337 / ADR 0373）ため、`michi` コア（ルーター・グループ・ミドルウェア・JSON/Serde・認証・CORS 等）は `FileSystem` / `Environment` 非依存で構築し、`static_files` などの FS 依存機能はオプトインの別モジュール（例: `michi.static`）に分離する。

### 6.2 `shiki-lang` v0.11.0 拡張（`#763`）との連携

[`ks250206/shiki-lang#763`](https://github.com/ks250206/shiki-lang/issues/763) に基づく統合内容は以下の通りです。
1. **同一ポート WebSocket ルート**: `router.ws("/ws/chat", ws_handler)`（`Upgrade: websocket` をルート単位で承諾し、認証ミドルウェアも共用）
2. **接続元 IP**: `ctx.remote_addr` をアクセスログ・IP レート制限ミドルウェアへ連携
3. **高並列設定**: `michi.ServeConfig` から同時接続数・HTTP/2 ストリーム数・並列ハンドラ数・応答タイムアウトを一括指定

---

## 7. テスト戦略

- **通信なし単体テスト（主軸）**: `await app.fetch(http.get("/api/v1/users/42").with_header("authorization", "Bearer ..."))` で全ルート・グループ・ミドルウェア・`404`/`405`・バリデーションをミリ秒単位で検証。
- **結合テスト**: ローカルループバック `127.0.0.1:0` で `Http.listen` + `web.request` を使った実送受信テスト（`tests/` 配下、`shiki-lang#739` の Stage 2 テスト探索にも対応）。

---

## 8. 実装ロードマップ

上のコードは設計時の構文案です。実際の登録方法は [README](README.md) と [実行例](examples/) を参照してください。v0.14.1 ではインタプリタとコンパイル先で Handler を共有できます。enum を直接登録する `michi.table` も維持します。

### Phase 1 — コアルーター（MVP）
- [x] `shiki.toml` と基本モジュール構成（`src/lib.shiki`, `src/router.shiki`, `src/table.shiki`, `src/trie.shiki`, `src/context.shiki`）
- [x] Segment Trie ルーター（静的 / `:param` / `*wildcard`、優先順位・重複検出）
- [x] HTTP メソッド登録（`get` / `post` / `put` / `patch` / `delete` / `any`）＋同期ヘルパー（`*_sync`）
- [x] `group(prefix, sub)`・多段ネスト
- [x] 自動 `404` / `405`（`Allow` ヘッダ付き）/ `HEAD` 補完
- [x] ミドルウェア（オニオン実行、`cors` / `logger` / `recover_error` / `bearer_auth`）
- [x] 通信なしテスト API（`app.fetch(req)`）＋ `web.serve_concurrent` アダプタ

### Phase 2 — 型付きハンドラ・ストリーミング・実用機能
- [x] `Codec` ベースの `json_body` / `with_json` と `422` 変換ヘルパー
- [x] `post_json` / `put_json` / `patch_json` の直接登録（Native AOT の [michi_json](typed/src/lib.shiki)）
- [x] `web.serve_stream` 連携・SSE ヘルパー（`#705` / ADR 0383）
- [x] 静的ファイル配信ハンドラ（トラバーサル防止・`ETag`・`Cache-Control`、コアとは別モジュール `michi.static` に分離して WASI 0.2 コア互換を維持）
- [x] WASI 0.2（`wasmtime serve`）および Fermyon Spin（`spin.toml` ＋ `spin up`）テンプレート・動作検証テストの追加

### Phase 3 — `shiki-lang` v0.11.0 連携
- [x] 同一ポート WebSocket ルート `router.ws(...)`（`#763`）
- [x] `ctx.remote_addr` と IP レート制限ミドルウェア（`#763`）
- [x] 同時接続上限・応答タイムアウト設定の公開（`#763`）
- [ ] エフェクトグループを活用したルーター API の簡潔化（`#730`）
