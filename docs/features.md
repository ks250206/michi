# 追加機能の使い方

ここで紹介するミドルウェアは Interpreter の `michi.router()` 用です。

## 入力検証

[実行例](../tests/validation.shiki) のように `import michi.validation as v` し、`michi.check_input(v.JsonBody, Check {})` を対象ルートに登録します。複数の入力元はルールを順番に並べます。`v.Rule.check` 内で DTO を作り、`set_local` で保存します。ハンドラは対応するキーで `get_local` し、本文を再読しません。

- JSON オブジェクト、UTF-8 のテキストフォーム（上限を指定）、Query、Path、Headers、Cookies に対応します。ヘッダー名だけ大文字小文字を区別しません。ファイルは `ctx.form` を使用してください。
- `required` は単一値、`optional` は 0〜1 件、`many` は反復値（JSON は配列、欠落時は空配列）です。JSON の null は値として扱います。`text` は必須文字列です。
- 欠落や重複、型違いは `fields.invalid(name)` で 400、制約違反は `fields.violation(name)` で 422。全体の構文エラーはフィールド名を `$` とします。`recover_error` で `InvalidInput(status, source, field)` を処理できます。
- 本文検証はバッファ型ハンドラ用です。`serve_stream` では本文が必要な段階まで認証などを先に処理し、読み込み後に残りを実行します。プリフライト用 CORS を検証より前に登録してください。
## 圧縮と条件付き応答

[テスト](../tests/representation.shiki) の登録順は `use_mw(michi.etag()).use_mw(michi.gzip())` です。応答時は gzip が先に実行され、送信する表現の SHA-256 が強いタグになります。既存タグを優先し、圧縮した場合は弱いタグにします。If-None-Match は弱い比較で、GET と HEAD で一致すると 304 です。HEAD は GET と同じ表現のヘッダーを計算して最後に本文を除きます。逆順で登録した場合も圧縮後に条件を判定し、304 の ETag と Vary を 200 と一致させます。ストリームは本文の変換対象外で、静的ファイルは独自に ETag を計算します。

gzip の既定は 1024 バイト以上のテキスト、JSON、JavaScript、XML、SVG の 200 応答です。明示的な gzip の品質値を * より優先し、identity の指定があれば比較します。非対応時は元の応答です。SSE、認証・Cookie・private・no-store・no-transform などは対象外です。機密情報を含むルートには登録しないでください。`Compression { enabled: false, .. }` でも無効化できます。

## 公開 GET のキャッシュ

`import michi.caching` で `let cache = await caching.memory(30000, 128)?` を作り、公開 GET のルートに登録します。単位はミリ秒と件数です。認証・アクセス制御、Request ID、ログ、条件付き GET は必ずキャッシュより外側に登録します。ヒット時は内側を実行しません。ユーザー、接続元や Locals に依存する処理には使用しないでください。

- 保存対象は Cache-Control に public を明示した 200 応答です。認証、Cookie、Set-Cookie、private、no-store、no-cache、Vary: *、範囲・条件付き要求などは除外します。s-maxage または max-age が短ければ TTL を短縮します。
- キーはクエリ込みのパス、Host、:authority と、Accept-Encoding、Accept-Language、Origin の値から作ります。ヘッダー名の大小や異なるフィールド間の順序は影響しません。追加の表現差には `cache.vary_on(["Accept"])` のように照合対象を指定してください。未指定の Vary や X-…-Id を含む応答は保存しません。アプリは表現を左右するヘッダーを Vary に明示し、ルートやアプリごとにストアを分けてください。
- [例](../tests/caching.shiki) の `await cache.invalidate(req)` で一致するバリアントを削除します。`await cache.invalidate_all(req)` は同一ホスト・パス・クエリの全バリアントを削除します。独自 Store では `invalidate_prefix` の実装が必要です。メモリ版は std.cache の TTL と LRU を使用します。`caching.shared(ttl, store)` では Store を差し替えられます。時刻はプロセス内の単調時計です。

## リクエスト ID と期限

[設定と並行実行の例](../tests/trace_timeout.shiki)。`use_mw(await michi.request_id()?).use_mw(michi.logger())` を最初に登録してください。ID は `michi.trace_id(ctx)`、アクセスログ先頭、X-Request-Id 応答ヘッダーで共通です。既定は時刻とインスタンス内の連番です。認証には使えません。

`request_id_with("X-Trace-Id", true, generator)` で生成器とヘッダーを設定できます。外部 ID は、信頼するプロキシが上書きする環境でのみ true にします。ASCII 英数字、ピリオド、ハイフン、アンダースコアの 1〜64 文字を 1 件だけ受け入れ、それ以外は生成し直します。

`michi.timeout(500, http.empty(504))?` はバッファ型の非同期 Handler 呼び出しに対するミリ秒の期限です。最短の設定が優先され、同値なら外側を採用します。Task.timeout がタスクをキャンセルし、応答は通常の after を通ります。リソース解放は defer に置き、完了した外部書き込みは個別に扱ってください。同期計算の強制停止、本文受信やミドルウェアの時間制限には使えません。サーバー側の response_timeout_ms は要求全体の独立した上限で、先に切れる場合はカスタム応答を保証できません。送信開始後の二重応答を防ぐため、直接送信する SSE、WebSocket は対象外です。

## 開発用の表示

[ホストとネストの例](../tests/inspect.shiki) で `app.routes_info()` は RouteInfo の配列、`app.show_routes()` は次の形式の文字列を返します。層は実行順です。自作ミドルウェアの label には固定の公開可能な名前を返してください。既定は custom です。

```text
a.example GET /api/files/*name sync [Logger, Etag, Compression]
```

`app.explain(req)` は同じ選択ロジックを使い、例えば `HEAD via GET /api/files/*name`、404 のパス不一致、405 の許可メソッドを表示します。ハンドラも認証も実行しません。実際のパラメータ、クエリや本文は表示しません。開発環境で使用してください。
## テンプレート、SSR、静的出力

[ページの例](../examples/pages/src/main.shiki) と [テスト](../tests/pages.shiki) を参照してください。`michi.pages` の text は動的テキストをエスケープし、element は引用符付き属性を別途エスケープします。子要素は Html 型で連結します。タグと属性は許可リスト制で、リンクはサイト内の絶対パスに制限します。unsafe_raw は信頼できる静的マークアップだけに使います。

site に共通 Layout を渡し、View ごとに型付き Page を作ります。アプリ全体には site の app を使い、グループには `router().group("/blog", blog.app)` として組み込みます。missing はルートルーターで指定します。描画エラーは recover_error に渡されます。

```sh
(cd examples/pages && shiki run) | python3 scripts/ssg.py dist
```

ホスト別ルーティングでは `await p.snapshots_for_host(app, "site.example", paths)?` で Host を指定します。snapshots は列挙した URL をソケットなしで GET し、非成功応答や HTML 以外で失敗します。公開ページだけを列挙してください。Python 3.10 以降で未作成の出力先を指定します。/ は index.html、/people/mika は people/mika/index.html（--flat なら people/mika.html）です。重複、危険なパス、既存出力はエラーになります。

## リバースプロキシ

[ローカルの上流と疎通する例](../examples/proxy/src/main.shiki) のように `proxy.upstream("127.0.0.1:18768", "/api", "/v1", 2000)?` を認証の内側で使います。アドレスはアプリ側で固定し、Shiki ポリシーの network に必要な宛先だけを列挙します。平文 HTTP のため信頼できる内部接続に限定してください。リダイレクトは追跡しません。

- パスの先頭をセグメント単位で置換します。空のプレフィックスは置換なしです。クエリ、メソッド、本文は保持します。転送する要求ヘッダーは Accept、Accept-Language、Accept-Encoding、Content-Type、Content-Encoding、If-None-Match、If-Modified-Since のみです。Host、認証情報、Cookie、Forwarded 系は転送しません。
- 両方向で Connection 指定とホップ単位のヘッダーを除外し、Content-Length は通信層に任せます。上流応答の複数 Set-Cookie は保持します。Cookie のスコープは上流側で調整してください。
- stream の要求本文上限は `ServeConfig.body_limit` です。上流への要求開始から本文転送完了まで同じ時間枠を使います。応答上限は既定で 8 MiB、`upstream.with_stream_limit(bytes)?` で変更できます。Shiki ホストの上限も適用されます。送信前の接続失敗・既知のサイズ超過は 502、期限超過は 504 として recover_error に渡し、ヘッダー用の after を実行します。送信開始後のエラー・期限超過・切断は、別の応答を返さずに転送を中断します。

## 契約からの生成

[api.json](../examples/contract/api.json) を編集して、次のコマンドで [登録処理と RPC](../examples/contract/src/generated.shiki)、[OpenAPI 3.1](../examples/contract/openapi.json)、[TypeScript SDK](../examples/contract/sdk.ts) を再生成します。プロジェクト管理下の信頼できる定義を入力し、生成物もコミットしてください。

```sh
python3 scripts/generate.py examples/contract/api.json examples/contract
python3 scripts/test_contract.py
```

- DTO とルートは明示的に定義します。任意の Shiki ソースのリフレクションは行いません。models は String、Int、F64、Bool とそれらの配列、optional と wire を扱います。必須文字列には enum と minLength を指定できます。未知の型は生成時にエラーにします。パスは固定セグメントと必須の :name、クエリは必須文字列・非空の反復文字列、ヘッダーは必須文字列です。groups.prefix はパスに展開します。
- 以前の `await michi.with_json[Note](ctx, create)` の代わりに [Notes](../examples/contract/src/main.shiki) のように CreateHandler を実装して `api.register_create(app, Notes {})` で登録します。生成コードが入力の変換・制約チェック後に input.body を渡します。DTO ごとの手書き Handler は不要です。生成しないルートでは with_json を引き続き利用できます。Native AOT では [michi_json による直接登録](../examples/typed/src/main.shiki) も選べます。
- Shiki クライアントは api.read に rpc.Local または rpc.Remote と ReadInput を渡します。既知の JSON 応答をステータス別の列挙型で返します。エンコード、通信、未定義のステータス、デコード失敗は rpc.Failure で区別します。Remote は内部 HTTP 向けで、HTTPS や独自認証には rpc.Transport を実装してください。
- [SDK の例](../examples/contract/smoke.ts) は baseURL、authorization、fetch を指定できます。未定義ステータスは Response を投げます。型はコンパイル時の保証であり、JSON 応答の実行時スキーマ検証は含みません。本文なしの 204 は `"responses": {"204": null}` と定義します。生成したクライアントはこの応答を JSON として読みません。minLength は Unicode コードポイント単位でサーバーが検証します。入力エラー 400・422 は既定では別処理です。
- テスト環境は Python 3.12、openapi-spec-validator 0.9.0、Node.js 24、TypeScript 5.9.3 です。生成差分、OpenAPI の適合性、型違いの拒否、両クライアントのローカル HTTP 疎通を検査します。

## 接続元の制限

`michi.ip_restriction(["192.0.2.0/24", "2001:db8::/32"], ["192.0.2.1"])?` は許可リストと拒否リストを起動時に解析します。単一 IP と CIDR が使えます。拒否を優先し、空の許可リストでは拒否対象以外の有効な IP を許可します。IPv4 射影 IPv6 は両方の規則に照合します。

接続元を取得できる `serve_stream` または信頼できるピアを指定した `fetch_from` で使います。接続元が不明、不正、あるいはホスト名の場合は 403 です。Forwarded や X-Forwarded-For は参照しません。プロキシ配下では直近のプロキシの IP が対象です。

## 署名付き Cookie

`import michi.cookie` で使えます。値と名前、期限を `std.session` で署名します。署名は暗号化を提供しません。機密情報はサーバー側に保管し、32 バイト以上の秘密鍵をアプリ側で管理します。

```shiki
let opts = http.CookieOptions { path: "/site", same_site: "Strict", .. }
let res = cookie.set_signed(http.empty(204), "prefs", "ja", key, now + 3600, opts)?
let value = cookie.signed(req, "prefs", key, now)?
let cleared = cookie.delete(http.empty(204), "prefs", opts)?
```

`now` と期限は同じ単位の絶対時刻です。上の例は Unix 秒を使います。CookieOptions の max_age はブラウザでの保存期間として別に設定できます。未設定の Cookie は Ok(None)、同名の重複・署名不正・期限切れは Err です。削除には発行時と同じパスを指定します。

## 動的 CORS

`michi.OriginPolicy` の `allows(ctx, origin)` で照合済みのパスやテナントごとに許可するオリジンを決めます。`michi.dynamic_cors(Site {}, "GET, POST", "content-type", true)?` を認証やキャッシュの外側で登録します。最後の引数は資格情報の使用許可です。固定 CORS と併用せず、同一オリジンのブラウザ要求に必要な Origin も許可してください。

通常の要求とプリフライトには同じメソッド・オリジン判定を適用します。Origin は正規形の HTTP(S) オリジン 1 件が必要です。プリフライトでは要求ヘッダーも照合します。資格情報ありのワイルドカード設定は登録時に拒否します。許可したオリジンだけを反映し、既存の Vary に Origin を加えます。Origin のない通常要求は CORS の許可ヘッダーを付けずに通すため、認証と CSRF 対策は別途設定してください。

[実行可能なテスト](../tests/http_tools.shiki) に3機能の例があります。
