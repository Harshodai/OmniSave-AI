// OmniSave inside Claude, ChatGPT and other MCP Apps hosts.
//
// The MCP server (tools/omnisave/mcp_server.py) serves apps/omnisave-web/index.html as the
// ui://omnisave/library resource with this script put in front of the page's own. It is the
// one page everywhere: the Claude artifact, `./omnisave serve` in a browser, and here.
//
// It speaks the MCP Apps bridge (JSON-RPC 2.0 over postMessage, protocol 2026-01-26) and gives
// the page what it would get elsewhere:
//   - fetch("library.json") and the other data files: read in parts through the app-only
//     library_file tool, gzipped, so nothing leaves the user's computer but the host's relay;
//   - window.claude.use("sample"): the host's sampling/createMessage, where the host offers it;
//     otherwise Ask shows the best passages and puts the question in the chat for the model;
//   - window.claude.use("downloads"): ui/download-file, for Save as file and Save as Word doc;
//   - links open through ui/open-link; the frame's height follows the page, up to the host's limit;
//   - the light or dark theme follows the host.
// No other code, no network: the host's default sandbox and CSP apply.
(function () {
  "use strict";
  var P = window.parent;
  if (!P || P === window) return;                       // opened on its own: nothing to bridge
  var PROTOCOL = "2026-01-26";
  var FILES = { "meta.json": 1, "library.json": 1, "semantic.json": 1, "fulltext.json": 1, "posts.json": 1 };
  var nid = 0, pend = {}, on = {};
  var H = { caps: {}, ctx: {}, input: null };

  function send(m) { P.postMessage(m, "*"); }
  function request(method, params) {
    var id = ++nid;
    return new Promise(function (res, rej) { pend[id] = [res, rej]; send({ jsonrpc: "2.0", id: id, method: method, params: params || {} }); });
  }
  function notify(method, params) { send({ jsonrpc: "2.0", method: method, params: params || {} }); }
  function listen(method, fn) { (on[method] = on[method] || []).push(fn); }

  window.addEventListener("message", function (e) {
    if (e.source !== P) return;                          // only the host that framed us
    var m = e.data;
    if (!m || m.jsonrpc !== "2.0") return;
    if (m.id != null && !m.method) {                     // a reply to one of ours
      var p = pend[m.id];
      if (p) { delete pend[m.id]; if (m.error) p[1](m.error); else p[0](m.result); }
      return;
    }
    if (m.id != null) {                                  // a request from the host: ping, ui/resource-teardown
      send({ jsonrpc: "2.0", id: m.id, result: {} });
      return;
    }
    (on[m.method] || []).forEach(function (f) { try { f(m.params || {}); } catch (x) { console.error(x); } });
  });

  function applyContext(c) {
    if (!c) return;
    for (var k in c) H.ctx[k] = c[k];
    if (c.theme === "light" || c.theme === "dark") document.documentElement.style.colorScheme = c.theme;
  }
  listen("ui/notifications/host-context-changed", applyContext);
  listen("ui/notifications/tool-input", function (p) { H.input = p.arguments || {}; useInput(); });

  var ready = request("ui/initialize", {
    appInfo: { name: "OmniSave", version: "0.1.0" },
    appCapabilities: { availableDisplayModes: ["inline", "fullscreen"] },
    protocolVersion: PROTOCOL
  }).then(function (r) {
    H.caps = (r && r.hostCapabilities) || {};
    applyContext((r && r.hostContext) || {});
    notify("ui/notifications/initialized");
    startSizing();
    return r;
  });

  // ---------- Data files, through the app-only library_file tool ----------
  function callTool(name, args) {
    return ready.then(function () { return request("tools/call", { name: name, arguments: args || {} }); })
      .then(function (r) {
        var t = r && r.content && r.content[0] && r.content[0].text;
        if (!r || r.isError || typeof t !== "string") throw new Error((t || "tool failed").slice(0, 300));
        return t;
      });
  }
  function b64bytes(s) { var b = atob(s), u = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; }
  function gunzip(bytes) {
    if (typeof DecompressionStream === "undefined") return Promise.reject(new Error("no DecompressionStream"));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  }
  var cache = {};
  function getFile(name) {
    if (cache[name]) return cache[name];
    return cache[name] = callTool("library_file", { name: name, part: 0 }).then(function (t) {
      var first = JSON.parse(t), parts = new Array(first.parts);
      parts[0] = first.data;
      var next = 1;
      function worker() {                                // a few parts at a time
        if (next >= first.parts) return Promise.resolve();
        var i = next++;
        return callTool("library_file", { name: name, part: i, version: first.version }).then(function (t2) {
          var c = JSON.parse(t2);
          if (c.version !== first.version) throw new Error("the library changed while loading; reopen it");
          parts[i] = c.data;
          return worker();
        });
      }
      var w = [];
      for (var k = 0; k < 6; k++) w.push(worker());
      return Promise.all(w).then(function () { return gunzip(b64bytes(parts.join(""))); });
    }).catch(function (e) { delete cache[name]; throw e; });
  }
  var realFetch = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = function (u, o) {
    var n = typeof u === "string" ? u.replace(/^\.?\//, "").split("?")[0] : "";
    if (!FILES[n]) {
      if (/^https?:|^\//.test(typeof u === "string" ? u : "")) return Promise.reject(new TypeError("no network in this view"));
      return realFetch ? realFetch(u, o) : Promise.reject(new TypeError("no fetch"));
    }
    return getFile(n).then(function (text) {
      return new Response(text, { status: 200, headers: { "Content-Type": "application/json" } });
    }, function (e) {
      console.warn("[omnisave] " + n + " did not load: " + (e && e.message || e));
      return new Response("", { status: 404 });
    });
  };

  // ---------- window.claude: the parts of the artifact runtime this host can give ----------
  function textOf(content) {
    if (!content) return "";
    if (typeof content === "string") return content;
    if (Array.isArray(content)) return content.map(textOf).join("");
    return content.type === "text" ? content.text || "" : "";
  }
  function sampler() {
    var run = function (input, o, json) {
      o = o || {};
      var msgs = typeof input === "string" ? [{ role: "user", content: input }] : input;
      var system = msgs.filter(function (m) { return m.role === "system"; }).map(function (m) { return textOf(m.content); }).join("\n\n");
      var messages = msgs.filter(function (m) { return m.role !== "system"; }).map(function (m) {
        return { role: m.role === "assistant" ? "assistant" : "user", content: { type: "text", text: textOf(m.content) } };
      });
      if (json) system = (system ? system + "\n\n" : "") + "Reply with one JSON object and nothing else.";
      var params = { messages: messages, maxTokens: 4096 };
      if (system) params.systemPrompt = system;
      if (o.signal && o.signal.aborted) return Promise.reject({ code: "cancelled" });
      return ready.then(function () { return request("sampling/createMessage", params); }).then(function (r) {
        var text = textOf(r && r.content);
        if (o.onText) o.onText({ text: text });
        return { text: text, truncated: !!(r && /max/i.test(r.stopReason || "")) };
      }, function (e) { throw { code: "upstream_error", message: e && e.message }; });
    };
    var fn = function (input, o) { return run(input, o); };
    fn.json = function (input, o) {
      return run(input, o, true).then(function (r) {
        var m = /\{[\s\S]*\}/.exec(r.text || "");
        if (!m) throw { code: "empty_completion" };
        return JSON.parse(m[0]);
      });
    };
    return fn;
  }
  function downloads() {
    return {
      save: function (f) {
        var d = f.data, mime = /\.docx$/i.test(f.filename) ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document" : "text/markdown";
        var res = { uri: "file:///" + encodeURIComponent(f.filename), mimeType: mime };
        var body = typeof d === "string" ? Promise.resolve(res.text = d)
          : (d instanceof Blob ? d.arrayBuffer() : Promise.resolve(d)).then(function (buf) {
              var u = new Uint8Array(buf.buffer ? buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) : buf), s = "";
              for (var i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768));
              res.blob = btoa(s);
            });
        return body.then(function () { return request("ui/download-file", { contents: [{ type: "resource", resource: res }] }); })
          .then(function (r) { if (r && r.isError) throw { code: "declined" }; });
      }
    };
  }
  window.claude = {
    mcpApp: true,
    use: function (what) {
      return ready.then(function () {
        if (what === "sample" && H.caps.sampling) return sampler();
        if (what === "downloads" && H.caps.downloadFile) return downloads();
        throw { code: "capability_disabled" };
      });
    },
    // Ask with no answers here: the question goes to the chat, where the model answers from find_passages.
    canChat: function () { return !!H.caps.message; },
    toChat: function (q) {
      if (!H.caps.message || !q) return Promise.resolve(false);
      return request("ui/message", { role: "user", content: [{ type: "text", text: "From my OmniSave saves: " + q }] })
        .then(function (r) { return !(r && r.isError); }, function () { return false; });
    }
  };

  // ---------- Links, size, and what the model asked to open ----------
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest && e.target.closest("a[href]");
    if (!a || !/^https?:/i.test(a.href) || !H.caps.openLinks) return;
    e.preventDefault();
    request("ui/open-link", { url: a.href }).catch(function () {});
  }, true);

  function startSizing() {
    var last = 0;
    function report() {
      var d = H.ctx.containerDimensions || {}, cap = d.height || d.maxHeight || 900;
      var h = Math.min(Math.ceil(document.documentElement.scrollHeight), cap);
      if (h !== last) { last = h; notify("ui/notifications/size-changed", { height: h }); }
    }
    document.documentElement.style.overflowY = "auto";
    if (window.ResizeObserver) new ResizeObserver(report).observe(document.documentElement);
    report();
  }

  function useInput() {
    var q = H.input && typeof H.input.query === "string" ? H.input.query.trim() : "";
    if (!q) return;
    var tries = 0;
    (function put() {                                    // once the page has loaded the library
      var box = document.getElementById("q");
      if (box && !box.disabled && document.getElementById("ab") && !document.getElementById("ab").disabled) {
        box.value = q; box.dispatchEvent(new Event("input", { bubbles: true }));
      } else if (tries++ < 120) setTimeout(put, 250);
    })();
  }
})();
