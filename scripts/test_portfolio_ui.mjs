import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync(
  new URL(
    "../telecom-mcp/src/telecom_mcp/api/static/connect.js",
    import.meta.url,
  ),
  "utf8",
);
function harness({ fetcher, clipboard } = {}) {
  let now = 1000;
  const timers = new Map();
  let timerId = 0;
  const elements = new Map();
  const listeners = {};
  const calls = [];
  const el = (id) => {
    if (!elements.has(id))
      elements.set(id, {
        value: "",
        textContent: "",
        disabled: true,
        handlers: {},
        addEventListener(name, fn) {
          this.handlers[name] = fn;
        },
        focus() {
          this.focused = true;
        },
        select() {
          this.selected = true;
        },
      });
    return elements.get(id);
  };
  runInNewContext(source, {
    document: {
      getElementById: el,
      hidden: false,
      addEventListener: (event, fn) => (listeners[event] = fn),
    },
    window: { addEventListener: (event, fn) => (listeners[event] = fn) },
    location: { origin: "https://demo.example" },
    navigator: { clipboard: { writeText: clipboard || (async () => {}) } },
    Date: { now: () => now },
    AbortSignal,
    setInterval: (fn) => {
      timers.set(++timerId, fn);
      return timerId;
    },
    clearInterval: (id) => timers.delete(id),
    fetch: async (path, options) => {
      calls.push({ path, options });
      if (fetcher) return fetcher(path, options);
      if (path === "/demo/session")
        return response({ access_token: "test-pass", expires_in: 600 });
      const body = JSON.parse(options.body);
      if (body.method === "initialize")
        return response({ result: { protocolVersion: "2025-03-26" } });
      if (body.method === "notifications/initialized")
        return response(null, 202);
      return response({
        result: { tools: Array.from({ length: 8 }, () => ({})) },
      });
    },
  });
  return {
    el,
    calls,
    listeners,
    click: (id) => el(id).handlers.click(),
    advance: (ms) => {
      now += ms;
      for (const fn of timers.values()) fn();
    },
    timers,
  };
}
const response = (body, status = 200) => ({
  ok: status < 400,
  status,
  json: async () => body,
});

test("configuration carries the remote URL and scoped pass, then initializes and discovers tools", async () => {
  const h = harness();
  await h.click("generate");
  const config = JSON.parse(h.el("configuration").value);
  assert.equal(config.mcpServers.telecom.url, "https://demo.example/mcp/");
  assert.equal(
    config.mcpServers.telecom.headers.Authorization,
    "Bearer test-pass",
  );
  await h.click("test");
  assert.match(h.el("connection-status").textContent, /8 tools available/);
  assert.deepEqual(
    h.calls.slice(1).map((c) => JSON.parse(c.options.body).method),
    ["initialize", "notifications/initialized", "tools/list"],
  );
  assert.equal(
    h.calls[3].options.headers["MCP-Protocol-Version"],
    "2025-03-26",
  );
});

test("expiry erases the displayed credential and disables copying and testing", async () => {
  const h = harness();
  await h.click("generate");
  h.advance(600_001);
  assert.doesNotMatch(h.el("configuration").value, /test-pass/);
  assert.match(h.el("credential-status").textContent, /expired/);
  for (const id of ["copy", "test", "clear"])
    assert.equal(h.el(id).disabled, true);
  assert.equal(h.timers.size, 0);
  await h.click("test");
  assert.equal(h.calls.length, 1);
});

test("clipboard rejection selects the configuration for manual copy", async () => {
  const h = harness({
    clipboard: async () => {
      throw new Error("denied");
    },
  });
  await h.click("generate");
  await h.click("copy");
  assert.equal(h.el("configuration").selected, true);
  assert.match(h.el("connection-status").textContent, /copy it manually/);
});

test("navigation clears a pass and an in-flight response cannot bring it back", async () => {
  let resolve;
  const h = harness({ fetcher: () => new Promise((r) => (resolve = r)) });
  const pending = h.click("generate");
  h.listeners.pagehide();
  resolve(response({ access_token: "late-pass", expires_in: 600 }));
  await pending;
  assert.doesNotMatch(h.el("configuration").value, /late-pass/);
  assert.equal(h.el("copy").disabled, true);
  assert.equal(h.timers.size, 0);
});

test("failed issuance and malformed credentials leave connection controls disabled", async () => {
  for (const r of [
    response({ error: "Retry shortly" }, 429),
    response({ expires_in: -1 }),
  ]) {
    const h = harness({ fetcher: async () => r });
    await h.click("generate");
    assert.equal(h.el("test").disabled, true);
    assert.equal(h.el("generate").disabled, false);
    assert.equal(h.timers.size, 0);
  }
});

test("a failed MCP initialization never reports a working connection", async () => {
  const h = harness({
    fetcher: async (path) =>
      path === "/demo/session"
        ? response({ access_token: "test-pass", expires_in: 600 })
        : response({ error: "unauthorized" }, 401),
  });
  await h.click("generate");
  await h.click("test");
  assert.match(h.el("connection-status").textContent, /401/);
  assert.doesNotMatch(h.el("connection-status").textContent, /tools available/);
});

test("clearing during discovery prevents a late success from replacing the cleared state", async () => {
  let resolve;
  const h = harness({
    fetcher: async (path) =>
      path === "/demo/session"
        ? response({ access_token: "test-pass", expires_in: 600 })
        : new Promise((r) => (resolve = r)),
  });
  await h.click("generate");
  const pending = h.click("test");
  await h.click("clear");
  resolve(response({ error: { message: "cancelled" } }));
  await pending;
  assert.equal(h.el("connection-status").textContent, "");
  assert.equal(h.el("test").disabled, true);
});
