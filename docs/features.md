# 追加機能の使い方

ここで紹介するミドルウェアは Interpreter の `michi.router()` 用です。

## 入力検証

[実行例](../tests/validation.shiki) のように `import michi.validation as v` し、`michi.check_input(v.JsonBody, Check {})` を対象ルートに登録します。複数の入力元はルールを順番に並べます。`v.Rule.check` 内で DTO を作り、`set_local` で保存します。ハンドラは対応するキーで `get_local` し、本文を再読しません。

- JSON オブジェクト、UTF-8 のテキストフォーム（上限を指定）、Query、Path、Headers、Cookies に対応します。ヘッダー名だけ大文字小文字を区別しません。ファイルは `ctx.form` を使用してください。
- `required` は単一値、`optional` は 0〜1 件、`many` は反復値（JSON は配列、欠落時は空配列）です。JSON の null は値として扱います。`text` は必須文字列です。
- 欠落や重複、型違いは `fields.invalid(name)` で 400、制約違反は `fields.violation(name)` で 422。全体の構文エラーはフィールド名を `$` とします。`recover_error` で `InvalidInput(status, source, field)` を処理できます。
- 本文検証はバッファ型ハンドラ用です。`serve_stream` では本文が必要な段階まで認証などを先に処理し、読み込み後に残りを実行します。プリフライト用 CORS を検証より前に登録してください。
