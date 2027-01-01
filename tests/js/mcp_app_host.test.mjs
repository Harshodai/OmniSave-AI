// The library page inside a chat, against the official MCP Apps host code.
//
// Starts the real OmniSave MCP server over stdio on a made-up library, connects the official
// MCP client and the official MCP Apps host bridge (AppBridge from @modelcontextprotocol/ext-apps),
// and runs apps/omnisave-web/mcp-app.js as the view, with two stand-in windows passing messages.
// Then checks what the page relies on: the handshake, every data file loading in parts, the search
// the model asked for, answers through the host, a question handed to the chat, downloads, links.
//
//   cd tests/js && npm ci && node mcp_app_host.test.mjs
import { spawnSync } from "node:child_process";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/client";
import { StdioClientTransport } from "@modelcontextprotocol/client/stdio";
import { AppBridge, PostMessageTransport, getToolUiResourceUri, isToolVisibilityAppOnly } from "@modelcontextprotocol/ext-apps/app-bridge";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const PY = process.env.PYTHON || "python3";
const UI = "ui://omnisave/library";
let passed = 0;
console.debug = () => {};                             // the SDK logs every message at debug level
const ok = (name) => { passed++; console.log("ok - " + name); };

// ---------- a made-up library, with one big article so a file comes in several parts ----------
const home = fs.mkdtempSync(path.join(os.tmpdir(), "omnisave-app-"));
const data = path.join(home, ".omnisave-demo");   // where `omnisave demo` puts its made-up saves
const r = spawnSync(PY, ["omnisave", "demo"], { cwd: ROOT, env: { ...process.env, HOME: home, OMNISAVE_DATA: data }, encoding: "utf8" });
assert.equal(r.status, 0, r.stderr);
const ft = JSON.parse(fs.readFileSync(path.join(data, "fulltext.json"), "utf8"));
let big = "";
for (let i = 0; i < 60000; i++) big += Math.random().toString(36).slice(2, 7) + " ";   // ~360 KB that gzip can't shrink much
const firstKey = Object.keys(ft).find((k) => k !== "_pv");
ft[firstKey] = big;
fs.writeFileSync(path.join(data, "fulltext.json"), JSON.stringify(ft));

// ---------- two stand-in windows: the host page and the app's iframe ----------
class Win extends EventTarget {
  postMessage(msg) {                                  // the message lands on this window, sent by its peer
    const ev = new Event("message");
    Object.defineProperties(ev, { data: { value: structuredClone(msg) }, source: { value: this.peer } });
    setTimeout(() => this.dispatchEvent(ev), 0);
  }
}
const hostWin = new Win(), viewWin = new Win();
hostWin.peer = viewWin; viewWin.peer = hostWin;
globalThis.window = hostWin;                          // PostMessageTransport listens on the global window

// ---------- the host: official MCP client + official AppBridge ----------
const client = new Client({ name: "omnisave-test-host", version: "1.0.0" },
  { capabilities: { extensions: { "io.modelcontextprotocol/ui": { mimeTypes: ["text/html;profile=mcp-app"] } } } });
await client.connect(new StdioClientTransport({ command: PY, args: ["tools/omnisave/mcp_server.py"], cwd: ROOT,
  env: { ...process.env, HOME: home, OMNISAVE_DATA: data }, stderr: "ignore" }));

const { tools } = await client.listTools();
const openT = tools.find((t) => t.name === "open_library"), fileT = tools.find((t) => t.name === "library_file");
assert.ok(openT && fileT, "open_library and library_file are listed for a host that shows pages");
assert.equal(getToolUiResourceUri(openT), UI);
assert.ok(isToolVisibilityAppOnly(fileT), "library_file is for the page only, hidden from the model");
assert.equal(tools.filter((t) => !isToolVisibilityAppOnly(t)).length, 11, "the model sees the 10 tools plus open_library");
ok("tools/list: open_library points at the page, library_file is app-only");

const { resources } = await client.listResources();
assert.equal(resources[0].uri, UI);
assert.equal(resources[0].mimeType, "text/html;profile=mcp-app");
const html = (await client.readResource({ uri: UI })).contents[0].text;
const bridgeSrc = fs.readFileSync(path.join(ROOT, "apps/omnisave-web/mcp-app.js"), "utf8");
const pageSrc = fs.readFileSync(path.join(ROOT, "apps/omnisave-web/index.html"), "utf8");
assert.ok(html.includes(bridgeSrc.slice(0, 2000)) && html.endsWith(pageSrc), "the resource is the bridge, then the page unchanged");
assert.ok(html.indexOf("OmniSave inside Claude") < html.indexOf("<title>"), "the bridge runs before the page's own scripts");
ok("resources/read: the same page as the artifact and omnisave serve, with the bridge in front");

const seen = { links: [], messages: [], downloads: [], sizes: [], sampled: [] };
const bridge = new AppBridge(client, { name: "test-host", version: "1.0.0" },
  { serverTools: {}, openLinks: {}, downloadFile: {}, message: { text: {} }, sampling: {} },
  { hostContext: { theme: "dark", containerDimensions: { maxHeight: 700 } } });
bridge.onopenlink = async ({ url }) => { seen.links.push(url); return {}; };
bridge.onmessage = async (p) => { seen.messages.push(p); return {}; };
bridge.ondownloadfile = async (p) => { seen.downloads.push(p); return {}; };
bridge.onsizechange = (p) => seen.sizes.push(p);
bridge.oncreatesamplingmessage = async (p) => { seen.sampled.push(p); return { role: "assistant", model: "test", stopReason: "endTurn", content: { type: "text", text: "Use retrieval recall [1]." } }; };
const initialized = new Promise((res) => { bridge.oninitialized = res; });
await bridge.connect(new PostMessageTransport(viewWin, viewWin));

// ---------- the view: mcp-app.js in its own context, with just enough page around it ----------
const el = (id) => ({ id, value: "", disabled: false, events: [], dispatchEvent(e) { this.events.push(e.type); } });
const els = { q: el("q"), ab: el("ab") };
const doc = new EventTarget();
doc.documentElement = { style: {}, scrollHeight: 2400 };
doc.getElementById = (id) => els[id] || null;
const view = vm.createContext({
  window: viewWin, document: doc, console, setTimeout, clearTimeout, Promise, JSON, Math, Error, TypeError,
  Uint8Array, Blob, Response, DecompressionStream, atob, btoa, Event, structuredClone,
  fetch: () => Promise.reject(new Error("the view has no network")),
});
viewWin.parent = hostWin;
viewWin.fetch = view.fetch;
vm.runInContext(bridgeSrc, view, { filename: "mcp-app.js" });
const W = viewWin;

await initialized;
await bridge.sendToolInput({ arguments: { query: "kafka" } });
await new Promise((res) => setTimeout(res, 100));
ok("handshake: ui/initialize, then ui/notifications/initialized");

assert.equal(doc.documentElement.style.colorScheme, "dark");
assert.ok(seen.sizes.length && seen.sizes.at(-1).height === 700, "height follows the page up to the host's limit");
ok("theme follows the host; height reported and capped");

const lib = await (await W.fetch("library.json")).json();
assert.equal(lib.length, 5);
assert.ok(JSON.stringify(lib).includes("Exactly-once in Kafka"));
const meta = await (await W.fetch("./meta.json", { cache: "no-store" })).json();
assert.match(meta.collected, /^\d{4}-\d{2}-\d{2}$/);
const full = await (await W.fetch("fulltext.json")).json();
assert.equal(full[firstKey], big, "a file sent in several parts comes back whole");
const parts = JSON.parse((await client.callTool({ name: "library_file", arguments: { name: "fulltext.json" } })).content[0].text).parts;
assert.ok(parts >= 2, `fulltext.json came in ${parts} parts`);
assert.equal((await W.fetch("semantic.json")).status, 404, "a file the library doesn't have reads as missing");
await assert.rejects(W.fetch("https://example.com/x"), "no network from the view");
ok(`data files: library, meta, posts and a ${parts}-part fulltext load through library_file`);

await new Promise((res) => setTimeout(res, 400));
assert.equal(els.q.value, "kafka");
assert.ok(els.q.events.includes("input"));
ok("the search the model asked for is put in the search box");

const sample = await W.claude.use("sample");
const ans = await sample([{ role: "system", content: "Answer from the passages." }, { role: "user", content: "How do I evaluate RAG?" }]);
assert.equal(ans.text, "Use retrieval recall [1].");
assert.equal(seen.sampled[0].systemPrompt, "Answer from the passages.");
assert.equal(seen.sampled[0].messages[0].content.text, "How do I evaluate RAG?");
ok("Ask: answers come through the host's sampling where the host offers it");

assert.equal(await W.claude.toChat("what did people say about kafka?"), true);
assert.equal(seen.messages[0].content[0].text, "From my OmniSave saves: what did people say about kafka?");
ok("Ask without answers in the page: the question goes to the chat");

const dl = await W.claude.use("downloads");
await dl.save({ filename: "omnisave-answer.md", data: "# Answer\n" });
await dl.save({ filename: "omnisave-answer.docx", data: new Uint8Array([80, 75, 3, 4]) });
assert.equal(seen.downloads[0].contents[0].resource.text, "# Answer\n");
assert.equal(seen.downloads[1].contents[0].resource.blob, "UEsDBA==");
ok("Save as file and Save as Word doc go through ui/download-file");

const click = new Event("click", { cancelable: true });
const a = { href: "https://example.com/demo/rag-evals", closest: () => a };
Object.defineProperty(click, "target", { value: a });
doc.dispatchEvent(click);
await new Promise((res) => setTimeout(res, 50));
assert.ok(click.defaultPrevented);
assert.deepEqual(seen.links, ["https://example.com/demo/rag-evals"]);
ok("links open through the host");

// A host without sampling or chat messages: the page falls back to passages.
await assert.rejects(W.claude.use("tts"));
await bridge.close();
await client.close();
fs.rmSync(home, { recursive: true, force: true });
console.log(`\n${passed} checks passed`);
process.exit(0);
