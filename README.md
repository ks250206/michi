# michi（道）

Lightweight, type-safe async HTTP router and web framework for the [Shiki](https://github.com/ks250206/shiki-lang) programming language.

> **Status**: Design phase — see [DESIGN.md](./DESIGN.md) for the full architecture and roadmap.

## Goals

- Built cleanly on top of Shiki's standard `std.http` and `std.web` (HTTP/1.1, HTTP/2, TLS, streaming bodies, SSE, WASI 0.2).
- Expressive routing: method helpers (`get`, `post`, `put`, `patch`, `delete`), path parameters (`:id`), wildcard (`*path`), route groups (`group("/api/v1", ...)`), nested routers, and automatic `405 Method Not Allowed` with `Allow` headers.
- Async-first handlers (`async fn`) matching Shiki's stackless coroutine + multithreaded executor model, plus thin helpers for pure synchronous handlers.
- Composable middleware (`use`, group-scoped middleware, CORS, logging, error handling, auth).
- Type-safe JSON / DTO validation leveraging Shiki's `@serde` (`Codec` trait), `invariant`, and `newtype ... where ...`.
- Zero-socket unit testing (`await app.fetch(req)`), plus first-class deployment to Native AOT (`web.serve_concurrent` / `web.serve_stream`), **Wasmtime** (`wasmtime serve`), and **Fermyon Spin** (`spin up`) via standard `wasi:http/proxy@0.2.0`.

## Planned API Preview

```shiki
import std.http
import std.web
import michi

@serde(rename_all = "camelCase", deny_unknown_fields)
struct CreateUserInput {
  name: String,
  age: Int,
}

async fn get_user(ctx: michi.Context) -> Result[http.Response, michi.Error] effects { Async, Database } {
  let id = ctx.param("id")?
  ctx.json(http.StatusOk, User { id, name: "Alice" })
}

async fn create_user(ctx: michi.Context, input: CreateUserInput) -> Result[http.Response, michi.Error] effects { Async, Database } {
  ctx.json(http.StatusCreated, input)
}

fn build_app() -> michi.Router {
  let api = michi.router()
    .get("/users/:id", get_user)
    .post_json[CreateUserInput]("/users", create_user)

  michi.router()
    .get_sync("/health", fn(ctx) { ctx.text(http.StatusOk, "ok") })
    .group("/api/v1", api)
}
```

## Planned Installation

```bash
shiki add michi --git https://github.com/ks250206/michi.git --tag v0.1.0
```

## Deployment Targets

- **Native AOT**: `shiki build --target native` (`web.serve_concurrent` / `web.serve_stream`, full `FileSystem` / `Database` / WebSocket support)
- **Wasmtime (`wasi:http/proxy@0.2.0`)**: `shiki build --target wasip2 -o handler.wasm && wasmtime serve -S cli=n --addr 127.0.0.1:8080 handler.wasm`
- **Fermyon Spin (`wasi:http/proxy@0.2.0`)**: mount `handler.wasm` as a `trigger.http` component (`route = "/..."`) and run `spin up`

## Documentation

- [DESIGN.md](./DESIGN.md) — Architecture, routing semantics, effect strategy, middleware, validation, and phased roadmap (Japanese)

## Related Issues in `shiki-lang`

- [ks250206/shiki-lang#763](https://github.com/ks250206/shiki-lang/issues/763) — HTTP server primitives (same-port WebSocket upgrade, `remote_addr`, configurable concurrency limits, configurable response timeout)
- [ks250206/shiki-lang#730](https://github.com/ks250206/shiki-lang/issues/730) — Generic effects & effect groups (Phase 17.4a)

## License

MIT
