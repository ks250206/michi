# アプリケーションと HTTP の接続

## 入口を選ぶ

| 入口 | 使いどころ | コールバックの効果 |
| --- | --- | --- |
| `michi.router()` | ルートごとの Handler、グループ別 Middleware、WS、ストリーム | Handler は Async・Clock・Network・Console の範囲 |
| `michi_effects.router[H]()` | DB や乱数を使うハンドラーを直接登録するバッファ型 HTTP | Handler の型に指定した追加効果。Shiki v0.14.3 の Native AOT で検証 |
| `table.fetch` / `table.fetch_with_state` | 型付きのルート値や共有設定を使い、アプリ側で処理を制御する | Async とコールバックの追加効果 |
| `michi.app(routes)` / `michi.dispatch`（実験的） | 型付きのルート値とアプリ共通の Middleware を併用する | Async・Clock・Network・Console とコールバックの追加効果 |

最後の入口では、既存の `michi.table` に通常どおりグループやホストを登録します。照合結果の値と Context は名前付き関数に一度だけ渡します。関数をテーブルに格納しないので、DB を使うアプリだけが Database 効果を宣言できます。アプリ起動時に `check()` を呼んでください。

```shiki
let routes = table.routes[Route]().on("GET", "/draw", Draw).on("GET", "/items/:id", Read)
let api = michi.app(routes).use_mw(michi.secure_headers())
api.check()?
let response = await michi.dispatch(api, request, None, run)
```

[サンプル](../examples/dispatch/src/main.shiki) は SQLite の名前付きクエリと乱数を実際に使います。リポジトリ直下で次のコマンドを実行します。スクリプトが一時 DB を用意し、終了時に削除します。

```sh
SHIKI_FRONTEND=stage0 sh examples/dispatch/run.sh
```

第3引数は信頼できる接続元がある場合だけ `Some(peer)` を指定します。追加効果は呼出側の型とホストのポリシーの両方で許可してください。[負例](../scripts/fixtures/wrong-effect/src/main.shiki) は Random の宣言を省くため型検査に失敗します。

この入口の CI 検証対象はホストインタプリタ上のバッファ済み HTTP です。WS・ストリームは従来の Router、最小の効果で動かす場合は table.fetch を使います。通常 Router の4環境比較と、追加効果を使う新しい入口の試験は別です。

## ハンドラーから DB や乱数を使う

基本パッケージと [`effects/`](../effects) を同じリビジョンから参照します。[サンプルの shiki.toml](../effects/example/shiki.toml) ではそれぞれを `michi` と `michi_effects` として読み込んでいます。追加の実行時ライブラリは不要です。

```shiki
import michi
import michi.extract as x
import michi_effects as fx
import std.http

pub struct Record { pub id: Int }

async fn lookup(db: String, id: Int) -> Result[String, michi.Error] effects { Async, Database } {
  let rows: Result[Array[Record], String] = await Db.query(db, "echo", id)
  let data = rows.ok().ok_or(michi.Internal("query failed"))?
  let row = data.get(0).ok_or(michi.NotFound("missing row"))?
  Ok(row.id.to_string())
}

struct Read { db: String }
impl fx.Handler[Database] for Read {
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async, Database } {
    await michi.invoke(ctx, self.db, x.path_int("id"), lookup)
  }
}

async fn example() -> http.Response effects { Async, Clock, Network, Console, Database } {
  let app = fx.router[Read]().get("/items/:id", Read { db: "sample" }).use_mw(michi.secure_headers())
  await fx.fetch(app, http.get("/items/42"), None)
}
```

`michi.invoke` はパスの `id` を整数に変換できた場合だけ `lookup` を呼びます。成功した文字列は `IntoResponse` で 200 の応答になり、不正な入力は既定で 400 になります。

異なるハンドラーを混在させる場合は、使う追加効果の和集合を型に指定します。[実行例](../effects/example/src/main.shiki) では DB を読む GET、乱数を使う POST、追加効果を使わないヘルスチェックを同じサーバーで処理します。

```shiki
let api = fx.router[dyn fx.Handler[Database, Random] + Send + Sync]()
  .get("/health", Health {}).post("/draw", Draw {}).get("/items/:id", Read { db: "sample" })
  .use_mw(michi.secure_headers())
await fx.serve(server, api, michi.ServeConfig { .. })
```

- `fx.Handler` の基本効果は Async、Clock、Network、Console です。型に追加した効果は `fx.fetch` と `fx.serve` の呼び出し元にも必要です。DB を使わないルーターには Database を要求しません。ホスト側のアクセス権は引き続きポリシーで許可します。
- `fx.router[H]()` は `michi.App[H]` を返します。`on`、HTTP メソッド別の登録、`any`、`check`、共通の `use_mw` と `recover_error` が使えます。グループやホストを組み立てる場合は `table.routes[H]()` で作ったテーブルを `michi.app` に渡してから `fx.fetch` または `fx.serve` を呼びます。アプリ側の dispatch 関数や Channel は不要です。
- `fx.serve` は `std.web.serve_concurrent` と `ServeConfig` を使います。接続元アドレスは取得できません。`fx.fetch` の第 3 引数には信頼できる接続元か `None` を渡してください。
- 追加効果を指定できるのは `fx.Handler` です。通常の `michi.Handler` や `michi.Middleware` の効果は変わりません。ルートごとのミドルウェア、WebSocket、ストリーミングには通常の Router を使います。

[Shiki v0.14.3](https://github.com/ks250206/shiki-lang/releases/tag/v0.14.3) の配布版でリポジトリ直下から `scripts/test_effects.sh` を実行します。Database の宣言漏れを拒否することを調べ、Native AOT で一時 SQLite DB とループバック HTTP を使うテストを実行します。

効果パラメータは Stage 2 専用です。従来のタイムアウト時の非同期後処理を維持するため、拡張だけを別パッケージにしています（[Shiki #1233](https://github.com/ks250206/shiki-lang/issues/1233)）。

### Linux で SQLite を Native AOT から使う場合

Shiki v0.14.1 の Linux x86_64 配布版では、SQLite を使うバイナリが `Db.query` で異常終了する環境があります。Debian 13（GNU ld 2.44）では michi に依存しない小さなプログラムでも再現しました。[Shiki #1064](https://github.com/ks250206/shiki-lang/issues/1064#issuecomment-8206220049) にあるように、CC 経由で `-Wl,--no-relax` を指定して再ビルドすると、このサンプルは SQLite と乱数の両方で成功しました。上記のインタプリタ実行にはこの指定は不要です。

## 拡張の取り決め

- `Handler` は HTTP 応答または `michi.Error` を返します。リクエスト固有の値は `LocalKey` で識別し、`prepare_locals` で設定します。共有状態はアプリの寿命、Locals は一つのリクエストの寿命です。
- Middleware は登録順で `prepare_locals`、`before` の順に進みます。拒否・短絡した層の手前までを逆順で `after` に戻します。ヘッダーだけで拒否できる層を、本文を必要とする層より前に登録してください。
- `recover_error` の `ErrorHandler` は送信前に失敗を HTTP 応答へ変換します。自動 OPTIONS やアプリが直接返す応答には適用しません。HEAD の本文はヘッダー処理後に除去します。
- `StreamHandler.stream_with` はヘッダー送信前に `StreamOutput.render` を一度呼びます。送信開始後のエラーでは送信を中断して資源を閉じます。本文を変換する層はストリーミング時には実行しません。

公開トレイトと上記の実験的 API の安定度は [互換性ガイド](compatibility.md) を参照してください。

## 本文上限

`michi.body_limit(16384)?` を `use_mw` や `on_with` に登録します。単位はバイトで、0 以下は設定エラーです。サーバー、親、グループ、ルートのうち一番小さい上限が有効です。追加の制限を持つ Middleware は `request_limit()` で正の値を返せます。設定は本文を読む前に決めるため、ルートの後方に登録した上限も全体に適用されます。

- `fetch` と `dispatch` は受領済みの本文の長さを検査します。`serve` でもホストのバッファリング後に検査します。メモリ使用量を制限する場合はホスト側の設定も必要です。
- `serve_stream` の通常ルートでは `web.read_request` へ上限を渡します。Content-Length に依存しません。上限と同じ長さは許可し、超過は最初の本文検証またはハンドラより前に 413 とします。認証など先に処理する層は短絡できます。
- 管理対象のストリームは `output.body_limit` を読み取り時に使います。生の `stream` で独自に読む場合は実装側が制限します。WS フレームや応答本文の上限とは別です。

[境界値・優先順位](../tests/body_limit.shiki) と [実通信](../examples/loopback/src/main.shiki) を参照してください。

## 認可条件の合成

`import michi.guard` で利用できます。`guard.Guard.allows` は許可なら `Ok(true)`、不許可なら `Ok(false)`、処理不能なら `Err` を返します。

```shiki
let access = guard.every([SignedIn {}, guard.some([Owner {}, Admin {}])])
let app = michi.router().use_mw(guard.except(["/health", "/public/*path"], access)?)
```

- `guard.require(access)` は条件を Middleware に変換し、不許可なら 403 を返します。`every` は最初の不許可、`some` は最初の許可で打ち切ります。両方とも空配列は不許可です。評価中のエラーはその場で伝播します。
- `guard.when(condition, access)` は条件成立時だけ検査します。`except` は元のリクエストのフルパスを Router と同じ規則で照合し、全メソッドに対して除外します。パスの登録エラーは起動時に処理してください。
- 条件付き適用の結果は Middleware です。`some` の内側で「検査を省略した」を「許可」として扱うことを防ぎます。任意の Middleware の副作用を取り消す仕組みはありません。[テスト](../tests/guards.shiki) に合成例があります。

## 外部パッケージの検査

`python3 scripts/ecosystem.py` は一時ディレクトリに依存先を取得し、現在の michi のソースをローカル依存として使います。Python 3.11 以上、Git、Shiki と GitHub への接続が必要です。keiyaku・sekisho・observe_michi の単体検査に加えて、これらと kensa・shazo・observe を一緒に使う room-booking API を検査します。各パッケージで lock・型検査・単体テストを実行します。DB を使うブラウザ E2E は含みません。

PR は固定リビジョンで検査します。毎週のジョブと `--latest` は各依存先の既定ブランチを使います。再現するにはログの git rev-parse HEAD の値をスクリプトの REVISIONS に設定して通常モードを実行します。
