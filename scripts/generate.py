"""Compile a michi API contract into server bindings, RPC, OpenAPI and TS."""
import argparse
import json
from pathlib import Path
import re
import subprocess

TYPES = {"String": ("string", "string"), "Int": ("integer", "number"),
         "Bool": ("boolean", "boolean"), "F64": ("number", "number")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ident(name):
    require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", name), f"invalid name {name}")
    return name


def wire(name):
    require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", name), f"invalid field {name}")
    return name


def schema(t):
    if t.endswith("[]"):
        return {"type": "array", "items": schema(t[:-2])}
    require(t in TYPES, f"unsupported type {t}")
    return {"type": TYPES[t][0]}


def dto(name, fields):
    ident(name)
    props, required = {}, []
    for key, f in fields.items():
        name = wire(f.get("wire", ident(key)))
        require(name not in props, f"duplicate field {name}")
        props[name] = schema(f["type"])
        if not f.get("optional"):
            required.append(name)
        for rule in ("minLength", "enum"):
            if rule in f:
                require(f["type"] == "String" and not f.get("optional"), "constraint requires String")
                if rule == "enum":
                    require(f[rule] and all(wire(v) for v in f[rule]), "empty enum")
                else:
                    require(isinstance(f[rule], int) and f[rule] >= 0, "invalid length")
                props[name][rule] = f[rule]
    return {"type": "object", "properties": props, "additionalProperties": False,
            "required": required}


def compile_spec(api):
    models = {name: dto(name, fields) for name, fields in api["models"].items()}

    def content(model):
        require(model in models, f"unknown DTO {model}")
        return {"application/json": {"schema": {"$ref": "#/components/schemas/" + model}}}

    paths, routes, names = {}, [], set()
    for group in api["groups"]:
        for op in group["routes"]:
            name = ident(op["name"])
            require(name not in names, f"duplicate operation {name}")
            names.add(name)
            method = op["method"]
            require(method in ("GET", "POST", "PUT", "PATCH", "DELETE"), method)
            path = group["prefix"].rstrip("/") + op["path"]
            require(re.fullmatch(r"/(?:[a-zA-Z0-9_-]+|:[a-zA-Z][a-zA-Z0-9_]*)(?:/(?:[a-zA-Z0-9_-]+|:[a-zA-Z][a-zA-Z0-9_]*))*|/", path), path)
            template = re.sub(r":(\w+)", r"{\1}", path)
            params = []
            for key in re.findall(r":(\w+)", path):
                params.append(("path", key, key, "String"))
            for key, t in op.get("query", {}).items():
                require(t in ("String", "String[]"), f"unsupported query {t}")
                params.append(("query", ident(key), key, t))
            for key, external in op.get("headers", {}).items():
                params.append(("header", ident(key), wire(external), "String"))
            ids = [p[1] for p in params]
            require(len(set(ids)) == len(ids) and "body" not in ids, "duplicate parameter")
            result = {"operationId": name, "responses": {}, "parameters": [
                {"name": ext, "in": loc, "required": True, "schema": schema(t)}
                for loc, key, ext, t in params]}
            if op.get("body"):
                require(method not in ("GET", "DELETE"), "unexpected request body")
                result["requestBody"] = {"required": True, "content": content(op["body"])}
            for status, model in op["responses"].items():
                require(re.fullmatch("[2-5][0-9]{2}", status) and status != "304", status)
                if status == "204":
                    require(model is None, "204 must have a null response type")
                    result["responses"][status] = {"description": "No Content"}
                else:
                    result["responses"][status] = {"description": model, "content": content(model)}
            require(result["responses"], "missing responses")
            for code in ("400", "422"):
                result["responses"].setdefault(code, {"description": "Invalid input"})
            methods = paths.setdefault(template, {})
            require(method.lower() not in methods, f"duplicate route {method} {path}")
            methods[method.lower()] = result
            routes.append(dict(op, full=path, params=params, cap=name[0].upper()+name[1:]))
    return {"openapi": "3.1.0", "info": {k: api[k] for k in ("title", "version")},
            "paths": paths, "components": {"schemas": models}}, routes


def shiki(t):
    return "Array[" + shiki(t[:-2]) + "]" if t.endswith("[]") else t


def declarations(models):
    for name, fields in models.items():
        yield f"@serde(deny_unknown_fields)\npub struct {name} {{"
        for key, f in fields.items():
            attrs = []
            t = shiki(f["type"])
            if "wire" in f:
                attrs.append(f'rename = "{f["wire"]}"')
            if f.get("optional"):
                attrs.append("skip_if_none")
                t = f"Option[{t}]"
            prefix = "@serde(" + ", ".join(attrs) + ") " if attrs else ""
            yield f"  {prefix}pub {key}: {t},"
        yield "}\n"


EFFECTS = "effects { Async,Clock,Network,Console }"


def binding(op, models):
    cap, name, body = op["cap"], op["name"], op.get("body")
    params = op["params"]
    yield f"pub struct {cap}Input {{"
    for loc, key, ext, t in params:
        yield f"  pub {key}: {shiki(t)},"
    if body:
        yield f"  pub body: {body},"
    yield "}"
    yield f"pub enum {cap}Reply {{"
    for code, model in op["responses"].items():
        payload = "" if code == "204" else f"({model})"
        yield f"  {cap}{code}{payload},"
    yield "}"
    yield f"""pub trait {cap}Handler {{
  async fn {name}(self: Self, ctx: michi.Context, input: {cap}Input) -> Result[{cap}Reply,michi.Error] {EFFECTS}
}}
struct {cap}Route {{ service: dyn {cap}Handler + Send + Sync }}
impl michi.Handler for {cap}Route {{
  async fn handle(self: Self, ctx: michi.Context) -> Result[http.Response,michi.Error] {EFFECTS} {{"""
    for loc, key, ext, t in params:
        source = {"path":"Path", "query":"Query", "header":"Headers"}[loc]
        if t == "String[]":
            yield f'    let mut {key}: Array[String] = []'
            yield f'    for value in v.read(ctx,v.{source})?.many("{ext}")? {{ {key} = {key}.push(value.as_string().unwrap()) }}'
            yield f'    if {key}.is_empty() {{ return Err(michi.InvalidInput(400,"{loc}","{ext}")) }}'
        else:
            yield f'    let {key} = v.read(ctx,v.{source})?.text("{ext}")?'
    fields = [p[1] for p in params]
    if body:
        fields.append("body")
        yield f'    let body = michi.json_body[{body}](ctx)?'
        for k, f in models[body].items():
            if "enum" in f or "minLength" in f:
                test = []
                if "enum" in f:
                    test.append(f'!{json.dumps(f["enum"])}.contains(body.{k})')
                if "minLength" in f:
                    test.append(f'body.{k}.len() < {f["minLength"]}')
                yield f'    if {" || ".join(test)} {{ return Err(michi.InvalidInput(422,"json","{f.get("wire",k)}")) }}'
    yield f"""    let service = self.service
    let input = {cap}Input {{ {", ".join(fields)} }}
    match await service.{name}(ctx,input)? {{"""
    for code in op["responses"]:
        if code == "204":
            yield f'      {cap}204 => Ok(http.empty(204)),'
        else:
            yield f'      {cap}{code}(value) => michi.json(http.StatusCustom({code}),value),'
    yield f"""    }}
  }}
}}
pub fn register_{name}(app: michi.Router, service: dyn {cap}Handler + Send + Sync) -> michi.Router {{
  app.on("{op["method"]}","{op["full"]}",{cap}Route {{ service }})
}}
"""


def client(op):
    cap, name = op["cap"], op["name"]
    yield f'fn build_{name}(input: {cap}Input) -> Result[http.Request,String] {{'
    parts = ['rpc.segment(input.' + s[1:] + ')?' if s.startswith(":") else json.dumps(s)
             for s in op["full"].split("/")]
    yield f'  let path = [{", ".join(parts)}].join("/")'
    qmut = "mut " if op.get("query") else ""
    hmut = "mut " if op.get("headers") else ""
    yield f'  let {qmut}query: Array[(String,String)] = []'
    for loc, key, ext, t in op["params"]:
        if loc == "query":
            if t == "String[]":
                yield f'  if input.{key}.is_empty() {{ return Err("empty {key}") }}'
                yield f'  for val in input.{key} {{ query = query.push(("{ext}",val)) }}'
            else:
                yield f'  query = query.push(("{ext}",input.{key}))'
    yield f'  let {hmut}req = http.request("{op["method"]}", if query.is_empty() {{ path }} else {{ path + "?" + url.build_query(query)? }})'
    for loc, key, ext, t in op["params"]:
        if loc == "header":
            yield f'  req = req.with_header("{ext}",input.{key})'
    yield '  req.with_json_body(Json.encode(input.body)?)' if op.get("body") else '  Ok(req)'
    yield f"""}}
pub async fn {name}(transport: dyn rpc.Transport + Send + Sync, input: {cap}Input) -> Result[{cap}Reply,rpc.Failure] {EFFECTS} {{
  let req = match build_{name}(input) {{
    Ok(r) => r,
    Err(e) => {{ return Err(rpc.Encode(e)) }},
  }}
  let res = match await transport.send(req) {{
    Ok(r) => r,
    Err(e) => {{ return Err(rpc.TransportError(e)) }},
  }}
  match res.status {{"""
    for code, model in op["responses"].items():
        if code == "204":
            yield f"    204 => Ok({cap}204),"
            continue
        yield f"""    {code} => {{
      let raw = bytes.from_utf8(res.body).ok().ok_or(rpc.Decode("invalid UTF-8"))?
      let parsed: Result[{model},String] = Json.decode(raw)
      match parsed {{
        Ok(value) => Ok({cap}{code}(value)),
        Err(e) => Err(rpc.Decode(e)),
      }}
    }},"""
    yield '    _ => Err(rpc.Unexpected(res)),\n  }\n}\n'


def ts(t):
    return ts(t[:-2]) + "[]" if t.endswith("[]") else TYPES[t][1]


def sdk(api, routes):
    yield """// Generated by michi. Do not edit.
export type Options = { baseURL: string; authorization?: string; fetch?: typeof fetch }
function segment(value: string) {
  if (!value || value === '.' || value === '..' || /[\\\\/]/.test(value)) throw new Error('invalid path segment')
  return encodeURIComponent(value)
}"""
    for model, fields in api["models"].items():
        yield f'export type {model} = {{'
        for k, f in fields.items():
            typ = " | ".join(map(json.dumps, f["enum"])) if "enum" in f else ts(f["type"])
            yield f'  "{f.get("wire", k)}"{"?" if f.get("optional") else ""}: {typ}'
        yield "}"
    for op in routes:
        cap = op["cap"]
        yield f'export type {cap}Input = {{'
        for loc, k, ext, t in op["params"]:
            yield f'  {k}: {ts(t)}'
        if op.get("body"):
            yield f'  body: {op["body"]}'
        yield "}"
        yield f'export type {cap}Reply ='
        for code, model in op["responses"].items():
            member = "" if code == "204" else f"; body: {model}"
            yield f'  | {{status: {code}{member}}}'
        yield f'export async function {op["name"]}(options: Options, input: {cap}Input): Promise<{cap}Reply> {{'
        path = re.sub(r":(\w+)", lambda m: "$"+"{segment(input."+m[1]+")}", op["full"])
        yield '  const url = new URL(options.baseURL.replace(/\\/$/, "") + '+chr(96)+path+chr(96)+')'
        yield '  const headers = new Headers()'
        yield '  if (options.authorization) headers.set("authorization", options.authorization)'
        for loc, k, ext, t in op["params"]:
            if loc == "header":
                yield f'  headers.set("{ext}", input.{k})'
            if loc == "query":
                if t == "String[]":
                    yield f'  if (!input.{k}.length) throw new Error("empty {k}")'
                    yield f'  for (const v of input.{k}) url.searchParams.append("{ext}", v)'
                else:
                    yield f'  url.searchParams.append("{ext}", input.{k})'
        body = ""
        if op.get("body"):
            yield '  headers.set("content-type", "application/json")'
            body = ', body: JSON.stringify(input.body)'
        yield f'  const response = await (options.fetch ?? fetch)(url, {{method: "{op["method"]}", headers{body}}})'
        yield '  switch (response.status) {'
        for code in op["responses"]:
            value = "" if code == "204" else ", body: await response.json()"
            yield f'    case {code}: return {{status: {code}{value}}}'
        yield '    default: throw response\n  }\n}'


def generate(src, out):
    api = json.loads(src.read_text(encoding="utf-8"))
    spec, routes = compile_spec(api)
    code = ["module generated", "", "import michi", "import michi.validation as v",
            "import michi.rpc", "import std.http", "import std.url", "import std.bytes", ""]
    code.extend(declarations(api["models"]))
    for op in routes:
        code.extend(binding(op, api["models"]))
        code.extend(client(op))
    (out / "src").mkdir(parents=True, exist_ok=True)
    target = out / "src/generated.shiki"
    target.write_text("\n".join(code), encoding="utf-8")
    subprocess.run(["shiki", "fmt", str(target)], check=True)
    (out / "openapi.json").write_text(json.dumps(spec, indent=2, sort_keys=True)+"\n")
    (out / "sdk.ts").write_text("\n".join(sdk(api, routes))+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.source, args.out)
