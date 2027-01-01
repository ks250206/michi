# michi（道）

[Shiki](https://github.com/ks250206/shiki-lang) 向けの HTTP ルーターです。ルート定義を通信なしのテスト、HTTP サーバー、同じポートの WebSocket に使えます。HTTP の解析、TLS、アップグレードの検証、ポリシーの適用は `std.http` と `std.web` が担当します。

## 試す

[Shiki v0.14.1](https://github.com/ks250206/shiki-lang/releases/tag/v0.14.1) と Edition 2026 を使用します。リリースの CLI には、Native AOT と WASI のビルドに必要なファイルも入っています。

```sh
# Linux x86_64 の例。ほかの OS の CLI はリリースのページにあります。
curl -LO https://github.com/ks250206/shiki-lang/releases/download/v0.14.1/shiki-0.14.1-x86_64-unknown-linux-gnu.zip
unzip shiki-0.14.1-x86_64-unknown-linux-gnu.zip
export PATH="$PWD/shiki-0.14.1-x86_64-unknown-linux-gnu:$PATH"
shiki test
(cd examples/loopback && shiki run --policy policy.json)
cd examples/api
shiki run --policy policy.json
```

別の端末から試せます。Ctrl-C または SIGTERM で受付を止め、最大5秒間、処理中のリクエストを待ちます。

```sh
curl -i http://127.0.0.1:8763/health
curl -i --json '{"text":"こんにちは"}' http://127.0.0.1:8763/v1/messages
curl -i --json '{}' http://127.0.0.1:8763/v1/messages
```

同じポートの `ws://127.0.0.1:8763/v1/echo` は受信したテキストを返します。[実装例](examples/api/src/main.shiki)と[許可ポリシー](examples/api/policy.json)を参照してください。自分のプロジェクトでは `shiki add michi --path ../michi` で取り込めます。

## DB や乱数を使うハンドラー

[追加パッケージ `michi_effects`](docs/extensions.md#ハンドラーから-db-や乱数を使う) を使うと、`impl fx.Handler[Database] for Read` の中から直接 `Db.query` を呼べます。Shiki v0.14.3 の Native AOT 用です。従来の `michi.router()` と基本パッケージは v0.14.1 のまま利用できます。

## ルートを作る

```shiki
import michi
import std.http

struct Hello {}

impl michi.Handler for Hello {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    let name = ctx.param_opt("name").unwrap_or("world")
    ctx.text(http.StatusOk, "Hello, " + name)
  }
}

@test async fn hello() effects { Async, Network, Clock, Console } {
  let app = michi.router().get("/hello/:name?", Hello {})
  assert app.check().is_ok()
  assert (await app.fetch(http.get("/hello"))).status == 200
  let res = await app.fetch(http.get("/hello/michi"))
  assert res.status == 200
}
```

各ルートには `Handler` の実装を渡します。設定や共有状態はその値に持たせます。並行処理のために `Send + Sync` が必要です。同期版は `SyncHandler.respond` と `get_sync` などを使います。

- `get`、`post`、`put`、`patch`、`delete`、`head`、`options`、`any` と各 `*_sync`、任意のメソッド用の `on` を提供します。
- セグメントごとに静的パス、正規表現付きの `:name{式}`、通常の `:name`、末尾の `*path` の順に探索し、パス確定後にメソッドを選びます。末尾のスラッシュは区別します。パスを分割してから一度だけデコードし、不正なエスケープと区切り文字の混入は 400 で拒否します。
- 末尾の `:id?` は省略できます。`/posts/:id?` は `/posts` と `/posts/42` に一致し、`/posts/` には一致しません。`ctx.param_opt("id")` は省略時に `None`、指定時に `Some("42")` を返します。`ctx.param("id")` は省略時に従来どおりエラーになります。
- 省略可能なルートは両方のパスを登録するため、同じメソッドの `/posts` や `/posts/:slug` と併用すると登録順にかかわらず重複エラーになります。`/posts/new` は併用でき、静的パスが優先されます。
- 同じメソッドで `/:id` と `/:name` を重ねるなどの登録エラーは `app.check()` で取得できます。サーバーは受付前に検査します。無効なルーターの `fetch` は 500 を返します。
- 未登録パスは 404、メソッドが合わない場合はソート済みの Allow ヘッダー付き 405 です。GET から HEAD を補い、HEAD の本文を除きます。未登録の OPTIONS には Allow 付き 204 を返します。
- `group(prefix, sub)` と `nest` は子の `/` を prefix 自身に割り当てます。`use_mw` はそのルーター全体に適用されます。before は外から内、after は内から外へ進みます。途中で応答やエラーを返すと、その手前まで通過した層の after が実行されます。

[HTTP ルーターの追加機能](docs/http-options.md) に、外部アプリの `mount`、グループ別の `scope`、末尾スラッシュ、Method Override、言語と表現の選択、Server-Timing、開発用 JSON 整形の設定例があります。

[HTTP とアプリケーションの接続](docs/extensions.md) では、SQLite・乱数を使う型付き dispatch、認可条件の合成、グループ別の本文上限を説明しています。

### ルート単位のミドルウェア

`michi.router()` の `on_with(method, path, layers, handler)` は、指定したメソッドとパスだけに配列の順でミドルウェアを適用します。例えば次の構成では一覧は公開し、作成時だけ認証と入力検証を行います。

```shiki
let app = michi.router()
  .get("/users", ListUsers {})
  .on_with("POST", "/users", [michi.bearer_auth(Staff {}), Validate {}], CreateUser {})
```

- 同期ハンドラは `on_sync_with`、WebSocket は `ws_with(path, layers, handler)`、ストリームは `stream_with(method, path, layers, handler)` を使います。WebSocket の認証はアップグレード前に実行します。
- 親、グループ、ルートの順で各層の `prepare_locals` と `before` を実行します。`after` は通過した層だけを逆順にたどります。
- GET から補完した HEAD は GET の層を通ります。自動 OPTIONS は `Access-Control-Request-Method` があれば指定メソッドの層とパス引数を使い、なければルート固有の層を実行しません。明示的に登録した HEAD / OPTIONS はそのルートの層を使います。

### 正規表現でパラメータを絞り込む

`:名前{正規表現}` を使うと、1セグメント全体が式に一致したときだけルートが選ばれます。`michi.router()` と `michi.table` の両方で使えます。

| パターン | 一致する例 | 一致しない例 |
|---|---|---|
| `/posts/:id{[0-9]+}` | `/posts/42`、`/posts/%34%32` | `/posts/42a` |
| `/photos/:file{.+[.](jpg\|png)}` | `/photos/雪.png` | `/photos/dir/a.jpg` |
| `/archive/:year{[0-9]{4}}?` | `/archive`、`/archive/2026` | `/archive/`、`/archive/26` |

- 値は `ctx.param("id")` で取得します。正規表現内の括弧は追加パラメータを作りません。省略指定の `?` は末尾の閉じ波括弧の後に書きます。
- リクエストはクエリを除き、`/` で分割し、各部分を一度だけパーセントデコードしてから照合します。空のセグメントには一致しません。式の中にパス区切りの `/` は書けません。エンコードされた区切り文字（`%2F`、`%5C`）は 400 です。複数セグメントをまとめる場合は末尾の `*path` を使います。
- 同じ位置の異なる式は、その位置に初めて登録された順に試します。同じ式は名前やメソッドが違っても同じ枝を共有します。続くパスが一致しなければ次の候補を試します。パスが確定した後でメソッドが合わない場合は、別の枝へ移らず通常の 405 処理に進みます。
- 式は Shiki の `std.regex` に従い、全体一致用の `\A(?:…)\z` を含めて UTF-8 で 1,024 バイトまで、各ノードで異なる式を16個まで登録できます。空の式、構文エラー、登録上限超過は `check()` で確認できます。
- 1リクエストの照合は正規表現128回まで、照合対象の合計は65,536バイトまでです。同じ値を複数の式で試す場合は毎回加算します。超過時は 400 を返し、制約の緩いルートには進みません。静的パスで確定する場合、同じ位置の正規表現は実行しません。

### ホスト別ルーティング

`host(名前, 子ルーター)` で、同じパスをホストごとに別の処理へ割り当てられます。`michi.router()` と `michi.table` で共通です。

```shiki
let api = michi.router().get("/", Api {})
let admin = michi.router()
  .use_mw(michi.bearer_auth(Staff {}))
  .get("/", Dashboard {})
let app = michi.router()
  .host("api.example", api)
  .host("admin.example", admin)
app.check()?
```

- 先にホストを確定し、その中だけでパス、メソッドを選びます。登録済みホストで 404 や 405 になっても親のルートには戻りません。自動 HEAD、OPTIONS、Allow も選択したホストの範囲内です。
- 未登録のホストには親に直接登録したルートだけを使います。上の例では 404 です。`app.get("/", Landing {})` を追加すると未登録ホストの `/` だけに応答できます。ホスト登録がないアプリでは従来どおり Host は不要です。
- 親の `use_mw`、`not_found`、`recover_error` は全体に適用します。`group` と同様、子からは各ルートとそのミドルウェアを引き継ぎます。子に `not_found` または `recover_error` を設定して `group`・`nest`・`host` に渡すと `check()` でエラーになります。ホスト専用のエラー処理には `host("api.example", michi.router().scope("/", api))` を使います。ホストの入れ子や、正規化後に同一になるホストの重複は `check()` でエラーになります。
- 登録名はポートなしの ASCII ホスト名（国際化ドメインは Punycode）または `[2001:db8::1]` のような角括弧付き IPv6 です。英字の大小と DNS 名末尾のドット1つは区別せず、IPv6 はアドレス値で比較します。ワイルドカードは使えません。リクエストのポートは十進数1〜5桁で 1〜65535 を許可し、ルート選択では無視します。
- ホスト別ルーティングでは `Host` と `:authority` の両方がない場合、どちらかが重複・不正な場合は 400 です。両方ある場合は正規化した名前とポート（省略の有無を含む）が一致する必要があります。`Forwarded` と `X-Forwarded-Host` は参照しません。ホスト名はクライアントが指定できるため、管理用ルートには別途認証が必要です。
- HTTP/2 の `:authority` を取得できるアダプターは [WASI の例](examples/wasi/src/main.shiki) のように `req.with_header(":authority", authority)` で渡します。Shiki の `std.web` は HTTP/2 の疑似ヘッダーを公開しないため、通常の `Host` だけを確認できます。`:authority` しかないリクエストはこの入口では 400 になります。

## アプリの設定やサービスを型付きで渡す

### Router で State と型付き入出力を使う

`michi.with_state(router, state)` はルート登録時にファクトリへ設定やサービスを渡します。`into_router()` で通常の Router に戻ります。リクエスト処理時には、たとえば次の一行でパスとクエリを抽出し、非同期関数の成功値を HTTP 応答に変換できます。

```shiki
await michi.invoke(ctx, self.greeting, x.pair(x.path("name"), x.query_int("n")), welcome)
```

`import michi.extract as x` を使います。入力が不正なときは `welcome` を呼ばず、`recover_error` にエラーを渡します。[型付き入出力のガイド](docs/src/content/docs/guide/typed.md) と [実行例](examples/wasi/src/main.shiki) を参照してください。

### table で State を使う

`michi.table` では、ルートを組み立てた後で `table.with_state(routes, config)` を呼びます。設定の型が `Config`、ルートの型が `Page` なら、戻り値は `table.App[Config, Page]` です。グループやホストの中でも同じ設定が使えます。

```shiki
import michi.table
import std.http

struct Config { greeting: String }
enum Page { Hello }

async fn dispatch(_page: Page, ctx: table.StateContext[Config]) -> Result[http.Response, table.Error] effects { Async } {
  let name = ctx.request.param("name")?
  ctx.request.text(http.StatusOk, ctx.state.greeting + ", " + name)
}

@test async fn greeting() effects { Async } {
  let hello = table.routes[Page]().on("GET", "/:name", Hello)
  let routes = table.routes[Page]().group("/hello", hello)
  let app = table.with_state(routes, Config { greeting: "Hello" })
  assert app.check().is_ok()
  let res = await table.fetch_with_state(app, http.get("/hello/michi"), None, dispatch)
  assert res.status == 200
}
```

- `ctx.state` はアプリに渡した設定や依存サービスです。`with_state` は並行処理のために `Send + Sync` を要求します。更新を共有するカウンターには `Mutex[Int]` などを使います。[並行リクエストのテスト](tests/state.shiki)も参照してください。
- `ctx.request` はリクエストごとに作る従来の `Context` です。パス引数や接続元はここから取得します。認証済みユーザーなどリクエスト固有の情報を共有状態に保存しないでください。
- 同じアプリを使い回す間は設定を共有できます。[Native の例](examples/native/src/main.shiki)ではサーバー起動時にアプリを作ります。[WASI の例](examples/wasi/src/main.shiki)では `handle` を呼ぶたびに作るため、呼び出し間で状態の保持は保証されません。
- 状態が不要な場合、既存の `michi.router()`、`michi.Context`、`table.fetch` に変更は必要ありません。移行する場合は `table.fetch` を `table.fetch_with_state` に、ハンドラの引数を `table.Context` から `table.StateContext[Config]` に変更し、以前の `ctx.param(...)` などは `ctx.request.param(...)` と書きます。ハンドラが異なる状態型を要求すると `shiki check` でエラーになります。
- ストリームを直接扱う場合、`app.select(req, peer)` はハンドラを呼ぶときに `Ok((target, ctx))` を返します。自動 OPTIONS や 404 など、送信できる応答が確定した場合は `Err(reply)` を返します。

## リクエスト単位で値を共有する

`michi.router()` のミドルウェアで `prepare_locals` を実装すると、親グループで設定した値を子ルートのミドルウェア、ハンドラ、エラーハンドラ、通過済みの層の `after` から参照できます。例えば、接続元を一度取り出して同じリクエスト内で使えます。

```shiki
import michi
import std.http

fn peer_key() -> michi.LocalKey[String] { michi.string_key("transport.peer") }

struct CapturePeer {}
impl michi.Middleware for CapturePeer {
  async fn prepare_locals(self: Self, ctx: michi.Context) -> Result[michi.Locals, michi.Error] effects { Async } {
    let Some(peer) = ctx.remote_addr else { return Ok(ctx.locals) }
    michi.set_local(ctx.locals, peer_key(), peer)
  }
}

struct Peer {}
impl michi.Handler for Peer {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async } {
    let peer = michi.get_local(ctx.locals, peer_key())?
    ctx.text(http.StatusOk, peer.unwrap_or("unknown"))
  }
}

@test async fn local_peer() effects { Async, Clock, Network, Console } {
  let app = michi.router().use_mw(CapturePeer {}).get("/", Peer {})
  let res = await app.fetch_from(http.get("/"), Some("127.0.0.1:80"))
  assert res.status == 200
}
```

- `ctx.locals` はリクエストごとに空から始まります。`set_local` は値を追加した新しい `Locals` を返します。複数の値を渡すときは直前の戻り値に追加してください。`get_local` は未設定なら `Ok(None)`、設定済みなら `Ok(Some(value))` を返します。
- キーは名前で識別します。機能ごとに名前を分け、同じキーの生成関数を読み書きに使ってください。同じ名前への二重書き込みと変換失敗は `Internal` エラーです。キーの型と書き込む値の型が違う場合はコンパイル時に検出します。
- `String`、`Int`、`Bool` 用のキーはそれぞれ `string_key`、`int_key`、`bool_key` で作ります。独自の型が `Codec` を満たす場合に `michi.json_key[User]("auth.user")` で JSON 変換を任せられます。独自形式には従来の `michi.local_key("auth.user", encode_user, decode_user)` を使えます。[ユーザー情報と並行リクエストの例](tests/locals.shiki)を参照してください。
- 各層で `prepare_locals`、`before` の順に実行します。`before` が早期応答やエラーを返した場合も、その層で設定済みの値は外側の `after` から読めます。`prepare_locals` が失敗した場合は直前の層までの値を保ちます。どちらも処理を止めた層自身の `after` は呼びません。
- 既存のミドルウェアは変更不要です。`Context` を直接生成する場合は `michi.Context { req, params: [], remote_addr: None, .. }` のように末尾の `..` で `locals` を初期化します。`michi.table` でも同じキーと読み書き関数が使えます。こちらは `dispatch` 内で明示的に値を渡します。

## 入力とエラー

`Context` は `req`、`params`、`remote_addr`、一致したルートの登録パターン `route`（例: `Some("/users/:id")`。一致しなければ `None`）と、`param_int`、`query_param`、`header`、`cookie`、`bearer_token`、`text_body`、`form` を提供します。応答には `ctx.text`、`ctx.html`、`ctx.redirect`、`ctx.empty`、`michi.json` を使えます。

Codec の型情報を受け取れるトップレベル関数で JSON を変換します。`michi.json_body[Input](ctx)?` または `await michi.with_json[Input](ctx, create_user)` を POST、PUT、PATCH などのハンドラ内で使えます。DTO とフィールドを公開してください。[型付き入力のテスト](tests/middleware.shiki)も参照できます。

- Content-Type、UTF-8、JSON、DTO の変換失敗は 400 です。ドメイン制約は `michi.validate(result)?` で 422 に変換します。
- `michi.Internal` の詳細は既定の応答に含めません。ルートルーターの `recover_error` と `not_found` でエラー表示を変更できます。
- `cors(http.cors_options(origin))` を `bearer_auth(verifier)` より先に登録すると、プリフライトを認証前に処理できます。`logger()` は接続元、メソッド、クエリを除いたパス、ステータス、経過時間を記録します。
- `await michi.rate_limit(60, 60000)?` は IP ごとの固定時間枠を使います。ポートや転送ヘッダーはキーに含めません。既定では直近の 256 IP を保持し、`rate_limit_with_capacity(60, 60000, 4096)` で容量を指定できます。IPv6 は角括弧とポートの有無にかかわらず正規化します。容量に達すると最も長く使われていない IP を追い出すため、追い出された IP のカウントはリセットされます。送信元の種類が多い場合は容量を調整してください。接続元のない要求は 500 になります。テストでは `fetch_from(req, Some("127.0.0.1:1234"))` を使えます。

### 型付き JSON の直接登録（Native AOT）

[拡張パッケージ](typed/src/lib.shiki) は `michi` と一緒に使います。[サンプルの shiki.toml](examples/typed/shiki.toml) のように `michi_json` の依存先をこのリポジトリの `typed` ディレクトリに設定します。

```shiki
import michi
import michi_json as typed
import std.http

pub struct Input { pub name: String }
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

[直接登録の例](examples/typed/src/main.shiki) では、`check_input` でパスの ID を検証し、Locals の値と JSON 本文を組み合わせます。不正な整数には 400、正でない整数には 422 を返します。

従来の `await michi.with_json[Input](ctx, create)` を呼ぶラッパーは省けます。処理を `handle_json` に移し、DTO と実装型を順に指定します。`put_json` と `patch_json` も同じ形です。DTO は `Codec + Send + Sync`、実装は `JsonHandler[Input] + Send + Sync` が必要です。デコード失敗はハンドラを呼ぶ前に 400 とし、入力制約とエラー処理は通常のルートと共有します。

公式配布版の CLI で[直接登録の例](examples/typed/src/main.shiki) を実行できます。

```sh
(cd examples/typed && shiki build --target native -o ../../target-native && ../../target-native)
```

直接登録には Stage 2 と Native AOT を使用してください。ポリシーを指定する場合も `shiki run --target native --policy FILE` で実行できます。v0.14.1 の Core VM はこのルーターのタスク起動に、WASI はこの総称メソッドの JSON デコードに対応していません。インタプリタでは基本パッケージの `with_json` または [契約からの生成](docs/features.md) を利用できます。

## 認証とブラウザ向け保護

[IP 制限、署名付き Cookie、動的 CORS の設定例](docs/features.md#接続元の制限) も参照してください。

### JWT

`jwt_auth` は `std.jwt` で Bearer トークンを検証します。鍵はサーバー側で管理し、ルートごとに検証方式を固定します。

```shiki
let policy = michi.JwtOptions { issuer: "https://issuer.example", audience: "api", .. }
let auth = michi.jwt_auth(michi.Ed25519Key(public_key), policy)
let app = michi.router().on_with("GET", "/account", [auth], Account {})
```

- `Hs256Key(secret)`（32バイト以上）、`Ed25519Key(public_key)`、`Rs256Key(n, e)`、`Es256Key(public_key)` の鍵材料はバイト列です。トークンの `alg` に応じて方式を切り替えることはありません。
- `iss` と `aud` は必須です。現在の UTC 時刻と `exp`、指定されていれば `nbf` を比較します。`require_exp` は既定で true、`leeway_secs` は既定で 0 秒です。
- ハンドラから `michi.verified_claims(ctx)?` で `Option[jwt.Claims]` を取得できます。未適用のルートでは `None` です。`michi.jwt.claims` は内部用のキー名です。
- 認証情報が欠落・重複・無効の場合は 401 です。応答に検証の詳細を含めません。Authorization、トークン、鍵、クレームをログに出さないでください。[検証例](tests/jwt.shiki)ではテスト専用の鍵を使用しています。

### Basic 認証

TLS を終端するサーバーで、`BasicVerifier.verify(username, password)` を実装した検証サービスを渡します。次の例では HTTPS の管理画面だけを保護します。

```shiki
let auth = michi.basic_auth("Admin", password_service)?
let app = michi.router().on_with("GET", "/admin", [auth], Dashboard {})
```

- `realm` は空でない印字可能な ASCII です。資格情報は標準 Base64 の UTF-8 とし、最初のコロンで区切ります。ユーザー名は空にできません。パスワードにはコロンや日本語を使えます。
- 欠落、重複、不正形式、`Ok(false)` は 401 と `WWW-Authenticate: Basic realm="Admin", charset="UTF-8"` を返します。検証サービスが返した `Err` は `recover_error` に渡すため、429 や 503 も返せます。非公開の失敗理由には `Internal` を使い、外部に返すメッセージに資格情報を含めないでください。
- Base64 では通信内容を秘匿できません。必ず HTTPS で運用し、リバースプロキシとアプリのログから Authorization、ユーザー名、パスワードを除外してください。検証には既存のパスワード検証サービスを利用してください。

### Cookie 認証の CSRF 保護

```shiki
let guard = michi.csrf("https://shop.example")?
let app = michi.router().on_with("POST", "/checkout", [guard], Checkout {})
```

- 通常の GET、HEAD、OPTIONS は対象外です。WebSocket など Upgrade ヘッダー付きの要求は GET でも Origin と Sec-Fetch-Site の検証対象です。Cookie 認証を使う `ws_with` にもこの保護を登録してください。これらのメソッドで状態を変更しないでください。CORS プリフライトは通常どおり処理されます。
- それ以外はフォーム、JSON、Content-Type なしを含む全リクエストで、単一の Origin が設定した値に完全一致する必要があります。`Sec-Fetch-Site` があれば、単一の `same-origin` だけを許可します。欠落した Origin、`null`、重複、矛盾はハンドラ実行前に 403 になります。
- リバースプロキシ配下でも、公開側のオリジンを末尾スラッシュや既定ポートなしで指定します。Host、Forwarded、X-Forwarded-Host からの推測は行いません。
- Origin を送らない非ブラウザクライアントも拒否します。必要なら Cookie を使わない API に別の認証方式を設定してください。CSRF 保護はユーザー認証と組み合わせて使います。

### セキュリティヘッダー

`michi.router().use_mw(michi.secure_headers())` で通常応答、リダイレクト、エラー応答に次の既定値を補います。認証や CSRF 保護による早期応答にも適用するには、それらより先に登録してください。

| ヘッダー | 設定フィールド | 既定値 |
| --- | --- | --- |
| X-Content-Type-Options | `content_type_options` | `nosniff` |
| X-Frame-Options | `frame_options` | `DENY` |
| Referrer-Policy | `referrer_policy` | `strict-origin-when-cross-origin` |
| Content-Security-Policy | `content_security_policy` | 無効 |
| Strict-Transport-Security | `strict_transport_security` | 無効 |

各フィールドは `Some(value)` で既定値を変更し、`None` で追加を無効にします。ヘッダー名は大文字小文字を区別せず、ハンドラや内側のミドルウェアが設定済みの値を優先します。`None` でも既存の値は削除しません。静的ファイルとストリーミングプロキシでも送信前に適用します。低水準の `stream` で直接送信する場合は送信側で設定してください。

次は HTTPS で公開するサイトの例です。接続方式は自動判定しないため、HSTS は対象ホストを継続して HTTPS で運用できる場合だけ有効にしてください。

```shiki
let headers = michi.secure_headers_with(michi.SecureHeadersOptions {
  content_security_policy: Some("default-src 'self'; frame-ancestors 'none'"),
  strict_transport_security: Some("max-age=31536000"),
  ..
})?
let app = michi.router().use_mw(headers).get_sync("/", Page {})
```

## サーバーの選択

| 入口 | 用途 |
|---|---|
| `app.fetch(req)` | ソケット不要の HTTP テスト。WebSocket は 426、ストリーム専用ルートは 501 |
| `michi.serve` | 通常の HTTP 用。標準の `web.serve_concurrent` が渡す Request には接続元情報がありません |
| `michi.serve_stream` | `web.listen_stream` または `web.listen_stream_tls` と組み合わせ、接続元、HTTP、WebSocket、SSE、ファイルを同じポートで扱います |
| `serve_until_signal`、`serve_stream_until_signal` | シグナルを受けて停止する各サーバーのバリエーション |

`ServeConfig` の count、limit、max_connections、max_h2_streams、response_timeout_ms はそのまま `web.ServeOptions` に渡します。上限はホストのポリシーに従います。ストリームサーバー上の通常ルートでは、最初の needs_body が true の層の直前、または全層の before を通過した時点で、最大 body_limit バイト（既定 65536）を読みます。本文を使う層では needs_body を実装してください。この層はバッファ型ハンドラにだけ適用され、既定の 404、405、自動 OPTIONS、WebSocket、ストリームでは前後とも実行しません。これらのルートに必要な認証は本文に依存しない層に置いてください。上限を超えた要求は 413、その他の本文読み取り失敗は 400 として recover_error に渡します。

`ws` はアップグレード前にミドルウェアを実行します。接続が終わると michi がソケットを閉じます。

静的ファイルの root はファイルポリシーのルートからの相対ディレクトリです。空文字列はそのルートを指し、先頭と末尾のスラッシュは無視します。公開専用のディレクトリだけを指定してください。負の cache_seconds は設定エラーです。

`static.Files` と `proxy.Upstream` は送信前に `StreamOutput.render` を呼び、エラー整形とヘッダー用の after を実行します。Logger の経過時間はヘッダー送信前までです。独自ハンドラで同じ流れを使う場合は `StreamHandler.stream_with` を実装し、送信前に一度だけ `await output.render(ctx, outcome, true)` を呼びます。従来の `StreamHandler.stream` による直接送信では、送信・エラー処理・終了をハンドラが管理します。[ループバック例](examples/loopback/src/main.shiki)は SSE、認証による拒否、WebSocket、`michi.static.Files` の ETag とパス検査を実通信で確認します。

## Native AOT と WASI 0.2

[共通のアプリ](examples/wasi/src/main.shiki) は `michi.router()` に非同期 Handler と Middleware を登録します。認証、型付きのリクエスト内データ、エラー応答を同じコードで扱えます。既存の `michi.table` も利用できます。[互換性と移行](docs/compatibility.md) に実行先ごとの制限をまとめています。

- Wasmtime 51 または Spin 4.4.0 と curl があれば下記のスクリプトでビルド、起動、200 と 404 の検査、停止まで実行できます。
  - `std.regex` のプロバイダーを含むモジュールは線形メモリを2つ使います。既定のプールでは1つまでのため、スクリプトでは Wasmtime に `-O pooling-allocator=n`、Spin に `--disable-pooling` を指定しています。
- [Native の例](examples/native/src/main.shiki)は `app.select` で照合し、`web.StreamIncoming` から接続元と WebSocket を扱います。ストリームの応答と終了は呼び出し側が管理します。

```sh
examples/wasi/smoke.sh wasmtime
examples/wasi/smoke.sh spin
(cd examples/native && shiki build --target native -o ../../target-native && ../../target-native --policy policy.json)
```

Native のビルドには C コンパイラも必要です。

[設計書](DESIGN.md)は当初の構想とロードマップです。現在の API はこの README とテストを参照してください。

## 追加機能

[入力検証、HTTP ミドルウェア、開発ツールとページ生成](docs/features.md)

[互換性、ターゲット別の対応範囲と移行手順](docs/compatibility.md) ・ [性能測定](docs/performance.md)

## License

[MIT](LICENSE) ・ [変更履歴](CHANGELOG.md)
