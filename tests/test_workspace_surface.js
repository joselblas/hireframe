const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.resolve(__dirname, "..");

function test(name, fn) {
  fn();
  console.log("PASS:", name);
}

test("HFAgents includes nora and preserves 5 specialists", () => {
  const code = fs.readFileSync(path.join(ROOT, "app", "agents.js"), "utf8");
  const ctx = { window: {} };
  vm.runInNewContext(code, ctx);
  const A = ctx.window.HFAgents;
  ["scout", "milo", "iris", "echo", "piper", "nora"].forEach((id) => {
    assert.ok(A.names[id], "missing agent " + id);
    assert.ok(A.portrait(id, 3, "idle").includes("<svg"), "missing sprite for " + id);
  });
  assert.strictEqual(A.key("reception"), "nora");
  assert.strictEqual(A.key("receptionist"), "nora");
});

test("WorkspaceSurface renderMarkdown escapes XSS and formats safely", () => {
  const WS = require(path.join(ROOT, "app", "workspace-surface.js"));
  const md = [
    "# Heading",
    "",
    "<script>alert(1)</script>",
    "",
    "- **Bold** and *italic* and `code`",
    "- [Safe](https://example.com) and [Bad](javascript:alert(1))",
  ].join("\n");
  const html = WS.renderMarkdown(md);
  assert.ok(!html.includes("<script>"), "script tag must be escaped");
  assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
  assert.ok(html.includes("<h1>Heading</h1>"));
  assert.ok(html.includes("<strong>Bold</strong>"));
  assert.ok(html.includes('href="https://example.com"'));
  assert.ok(!html.includes('href="javascript:'), "javascript: link must not be rendered");
});

test("WorkspaceSurface open/minimize/restore/mode-switch preserves taskId", () => {
  const WS = require(path.join(ROOT, "app", "workspace-surface.js"));
  WS.open({ mode: "document", taskId: "task-abc123", title: "Draft" });
  assert.strictEqual(WS.isOpen(), true);
  assert.strictEqual(WS.isMinimized(), false);

  WS.minimize();
  assert.strictEqual(WS.isOpen(), true);
  assert.strictEqual(WS.isMinimized(), true);
  assert.strictEqual(WS.getState().taskId, "task-abc123");

  // Restore via ws-surf-open with data-mode="browser"
  WS.handleAction("ws-surf-open", { getAttribute: (k) => (k === "data-mode" ? "browser" : "") });
  assert.strictEqual(WS.isMinimized(), false);
  assert.strictEqual(WS.getState().mode, "browser");
  assert.strictEqual(WS.getState().taskId, "task-abc123");

  WS.handleAction("ws-surf-mode", { getAttribute: (k) => (k === "data-mode" ? "context" : "") });
  assert.strictEqual(WS.getState().mode, "context");
  assert.strictEqual(WS.getState().taskId, "task-abc123");

  WS.close();
  assert.strictEqual(WS.isOpen(), false);
});

test("index.html wires wsSurfaceRoot outside aside and loads new scripts", () => {
  const html = fs.readFileSync(path.join(ROOT, "app", "index.html"), "utf8");
  assert.ok(html.includes('<div id="wsSurfaceRoot"></div>'));
  const asideClose = html.indexOf("</aside>");
  const rootIdx = html.indexOf('id="wsSurfaceRoot"');
  assert.ok(rootIdx > asideClose, "wsSurfaceRoot must be outside aside");
  const rIdx = html.indexOf('src="recipes.js"');
  const wsIdx = html.indexOf('src="workspace-surface.js"');
  const recIdx = html.indexOf('src="reception.js"');
  const offIdx = html.indexOf('src="office.js"');
  assert.ok(rIdx < wsIdx && wsIdx < recIdx && recIdx < offIdx, "script order must be recipes -> workspace-surface -> reception -> office");
});

console.log("\nALL WORKSPACE SURFACE TESTS PASSED.");
