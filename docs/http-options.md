# HTTP ルーターの追加機能

すべて明示的に有効にする機能です。登録後は `app.check()?` で衝突や不正な設定を検出できます。

## 別の HTTP アプリを接続する

`HttpApp.fetch` は通常の `std.http.Request` を受け取ります。外部パッケージを使う場合は、接続するアプリ側にこのアダプターを置けます。

```shiki
import michi
import std.http

struct Legacy {}
impl michi.HttpApp for Legacy {
  async fn fetch(self: Self, req: http.Request) -> Result[http.Response, michi.Error] effects { Async } {
    Ok(http.text(200, req.method + " " + req.path).unwrap())
  }
}

fn routes() -> michi.Router {
  michi.router().mount("/legacy", true, Legacy {}).mount("/keep", false, Legacy {})
}
```

- 第 2 引数が `true` なら `/legacy` は `/`、`/legacy/a%20b?x=1` は `/a%20b?x=1` として渡します。`false` は元のパスを保持します。メソッド、ヘッダー、本文も引き継ぎます。
- `/legacy2` は対象外です。プレフィックス自身と末尾ワイルドカードを全メソッドで登録します。具体的なパスがあれば通常のルーターの優先順位に従います。
- 親のミドルウェアと本文上限が適用されます。委譲先が返した 404 はそのまま返し、`Err` は親のエラー処理に渡します。バッファ型の HTTP 用です。
- 親の `ctx.route` は、委譲先のパスによらず `/legacy` のようなプレフィックスになります。委譲先のルートごとに計測するには、委譲先のアプリにも計測用のミドルウェアを登録します。

## グループごとにエラーを返す

```shiki
let api = michi.router().not_found(ApiMissing {}).recover_error(ApiError {})
  .scope("/v1", v1)
let site = michi.router().scope("/api", api)
let app = michi.router().recover_error(SiteError {}).host("example.org", site)
```

`scope` は子のルートを展開し、子の `not_found` と `recover_error` を個別に引き継ぎます。各設定は最も内側の指定が優先され、省略したものは親、最後にルートの既定処理を使います。親に後から追加した設定も有効です。

| 要求 | 適用範囲 |
| --- | --- |
| 登録ルートでエラー | そのルートを登録した scope の `recover_error` |
| パスが未登録 | 選択したホストで最も深いプレフィックスの `not_found`。指定がなければ `NotFound` をエラー処理へ |
| メソッド不一致 | 最も深いプレフィックスの `recover_error` に `MethodNotAllowed` を渡す。既定は Allow 付き 405 |
| 別ホスト、兄弟、`/api2` | `/api` の設定は適用しない |

404 や 405 でも対象 scope のミドルウェアを実行します。エラーを応答に変換した後、通過した層の `after` を子から親へ実行します。ホスト全体に適用する場合は `host("example.org", michi.router().scope("/", site))` とします。既存の `group`・`nest`・`host` は子へ直接指定したエラー処理を引き続き拒否します。

`mount` と `scope` のプレフィックスには `/` または `/api/v1` のような静的パスを使います。末尾のスラッシュ、空の中間セグメント、ドットセグメント、エスケープ、パラメーターは指定できません。

## 末尾スラッシュとメソッド

```shiki
let app = michi.router().method_override()
  .use_mw(michi.trailing_slash(michi.RemoveSlash))
  .delete("/items/:id", Remove {})
```

- 既定は末尾スラッシュを区別します。`AddSlash` と `RemoveSlash` は通常の GET・HEAD に 308 を返し、クエリを保持します。ルート `/`、連続スラッシュ、既に正規化済みのパス、Upgrade、その他のメソッドはリダイレクトしません。未登録パスにも適用するにはルートまたは `scope` の `use_mw` に置きます。
- `method_override()` はルートルーターでのみ有効化できます。POST の `X-HTTP-Method-Override` を照合前に読み、PUT・PATCH・DELETE のいずれか 1 値だけを許可します。重複や不正な指定は 400 です。クエリとフォーム本文は読みません。
- ルーティング、認可、CSRF、ハンドラーが見る `ctx.req.method` は適用後の値です。`ctx.overridden_from` は変換時だけ `Some("POST")` になり、標準ロガーは `POST->DELETE` のように表示します。Allow は実際の登録メソッドから作ります。

## 表現と言語を選ぶ

```shiki
import michi.negotiation as n

// Handler 内でアプリが対応する候補を優先順に渡す
let media = n.media(ctx.req, ["text/plain", "text/html"])?
let locale = n.locale(ctx.req, ["ja-JP", "en-US"])?
let text = if locale.language == "ja" { "こんにちは" } else { "Hello" }
let res = if media == "text/html" { ctx.html(http.StatusOk, text)? } else { ctx.text(http.StatusOk, text)? }
Ok(n.vary(n.vary(res, "Accept"), "Accept-Language").with_header("content-language", locale.tag))
```

`media` はパラメーターなしのメディア型、`language` は言語タグを返します。`locale` は選択したタグを `std.i18n.locale` に渡すため、同モジュールが対応する候補を指定します。ヘッダーがなければ先頭候補を使います。候補が空、または許容できる候補がない場合は 406 です。

各候補に最も具体的な範囲の品質値を適用します。`text/*;q=1, text/plain;q=0` では text/plain を除外し、言語の `en` は en-US にも一致します。品質値が同じなら候補の順を優先します。`vary` は既存の値と `*` を維持します。gzip の `Accept-Encoding` と併用できます。共有キャッシュでメディア型を分ける場合は `cache.vary_on(["Accept"])` を使います。

## 計測と開発用の JSON 整形

```shiki
let app = michi.router()
  .use_mw(michi.server_timing("app")?)
  .use_mw(michi.etag())
  .use_mw(michi.gzip())
  .use_mw(michi.pretty_json())
```

- `server_timing` は既存の値を残して `Server-Timing: app;dur=1.234` のようにミリ秒を追加します。名前は半角英数字と `._-` で 1〜64 文字です。最初の層の開始からこの層の `after` までを単調時計で測ります。早期応答やエラーも測るには最初に登録します。管理対象ストリームはヘッダー確定までが対象です。送信時間や応答を直接書き込むハンドラーは含みません。共有キャッシュより外側に置くとヒット時も計測できます。
- `pretty_json` は開発時だけ登録してください。UTF-8 の JSON と `+json` を 2 スペースで整形します。無効な JSON、別の文字コード、エンコード済みの本文、部分応答、no-transform、ストリームは変更しません。本文が変わったら古い ETag とダイジェストを取り除き、Content-Length を更新します。上記の順で登録すると整形、圧縮、ETag の計算の順に応答を処理します。

[ルーティングのテスト](../tests/routing_options.shiki) · [応答のテスト](../tests/response_options.shiki) · [WASI の例](../examples/wasi/src/main.shiki)
