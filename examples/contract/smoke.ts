import {create, read, replace, rename, remove, Options} from "./sdk"

function check(value: boolean) {
  if (!value) throw new Error("unexpected API result")
}

async function run() {
  const options: Options = {
    baseURL: "http://127.0.0.1:18770/",
    authorization: "Bearer example",
    fetch: async (input, init) => {
      check(new Headers(init?.headers).get("Authorization") === "Bearer example")
      return fetch(input, init)
    },
  }
  if (false) {
    // @ts-expect-error Missing path parameter
    await read(options, {tag: ["x"], client: "ts"})
    // @ts-expect-error Invalid enum
    await create(options, {body: {displayName: "X", kind: "wrong"}})
  }
  const note = {displayName: "日本語", kind: "memo" as const}
  const made = await create(options, {body: note})
  check(made.status === 201 && made.body.displayName === note.displayName)
  const conflict = await create(options, {body: {...note, displayName: "taken"}})
  check(conflict.status === 409 && conflict.body.message === "duplicate")
  const input = {id: "a +日本", tag: ["x+y", "a&b", "two words"], client: "ts"}
  const found = await read(options, input)
  check(found.status === 200 && found.body.displayName === input.id + "ts" &&
        JSON.stringify(found.body.tags) === JSON.stringify(input.tag))
  const missing = await read(options, {...input, id: "missing"})
  check(missing.status === 404 && missing.body.message === "missing")
  check((await replace(options, {id: "1", body: note})).body.kind === "memo")
  check((await rename(options, {id: "1", body: {name: "new"}})).body.name === "new")
  const empty = await remove(options, {id: "1"})
  check(empty.status === 204 && !("body" in empty))
  console.log("TypeScript SDK OK")
}

run()
