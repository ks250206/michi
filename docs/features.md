# 追加機能の使い方

ここで紹介するミドルウェアは Interpreter の `michi.router()` 用です。

## 入力検証

[実行例](../tests/validation.shiki) のように `import michi.validation as v` し、`michi.check_input(v.JsonBody, Check {})` を対象ルートに登録します。複数の入力元はルールを順番に並べます。`v.Rule.check` 内で DTO を作り、`set_local` で保存します。ハンドラは対応するキーで `get_local` し、本文を再読しません。

- JSON オブジェクト、UTF-8 のテキストフォーム（上限を指定）、Query、Path、Headers、Cookies に対応します。ヘッダー名だけ大文字小文字を区別しません。ファイルは `ctx.form` を使用してください。
- `required` は単一値、`optional` は 0〜1 件、`many` は反復値（JSON は配列、欠落時は空配列）です。JSON の null は値として扱います。`text` は必須文字列です。
- 欠落や重複、型違いは `fields.invalid(name)` で 400、制約違反は `fields.violation(name)` で 422。全体の構文エラーはフィールド名を `$` とします。`recover_error` で `InvalidInput(status, source, field)` を処理できます。
- 本文検証はバッファ型ハンドラ用です。`serve_stream` では本文が必要な段階まで認証などを先に処理し、読み込み後に残りを実行します。プリフライト用 CORS を検証より前に登録してください。
## 圧縮と条件付き応答

[テスト](../tests/representation.shiki) の登録順は `use_mw(michi.etag()).use_mw(michi.gzip())` です。応答時は gzip が先に実行され、送信する表現の SHA-256 が強いタグになります。既存タグを優先し、圧縮した場合は弱いタグにします。If-None-Match は弱い比較で、GET と HEAD で一致すると 304 です。HEAD は GET と同じ表現のヘッダーを計算して最後に本文を除きます。ストリームと静的ファイル配信は独自に送信します。

gzip の既定は 1024 バイト以上のテキスト、JSON、JavaScript、XML、SVG の 200 応答です。明示的な gzip の品質値を * より優先し、identity の指定があれば比較します。非対応時は元の応答です。SSE、認証・Cookie・private・no-store・no-transform などは対象外です。機密情報を含むルートには登録しないでください。`Compression { enabled: false, .. }` でも無効化できます。
