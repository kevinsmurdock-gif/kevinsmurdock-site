// Proves netlify/plugins/indexnow: production pings once with every sitemap URL,
// the right host, key and keyLocation; previews never ping; a failed ping never
// throws (the deploy stands). Run by scripts/check_deploy.py. Exit 1 on failure.
const assert = require("assert");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const pluginPath = process.argv[2] || path.join(ROOT, "netlify/plugins/indexnow/index.js");
const plugin = require(pluginPath);
const utils = { status: { show() {} } };

async function run(context, publishDir, fetchImpl) {
  const calls = [];
  global.fetch = async (url, opts) => { calls.push({ url, opts }); return fetchImpl ? fetchImpl() : { status: 200 }; };
  const prev = process.env.CONTEXT;
  if (context === undefined) delete process.env.CONTEXT; else process.env.CONTEXT = context;
  const log = console.log; console.log = () => {};
  try { await plugin.onSuccess({ constants: { PUBLISH_DIR: publishDir }, utils }); }
  finally { console.log = log; if (prev === undefined) delete process.env.CONTEXT; else process.env.CONTEXT = prev; }
  return calls;
}

(async () => {
  const failures = [];
  const check = async (name, fn) => { try { await fn(); } catch (e) { failures.push(`${name}: ${e.message}`); } };
  const xml = fs.readFileSync(path.join(ROOT, "sitemap.xml"), "utf8");
  const expected = [...xml.matchAll(/<loc>\s*([^<\s]+)\s*<\/loc>/g)].map((m) => m[1]);
  const key = fs.readFileSync(path.join(ROOT, "indexnow-key.txt"), "utf8").trim();

  await check("production pings once with every sitemap URL", async () => {
    const calls = await run("production", ROOT);
    assert.strictEqual(calls.length, 1, `expected 1 ping, got ${calls.length}`);
    assert.strictEqual(calls[0].url, "https://api.indexnow.org/indexnow");
    assert.strictEqual(calls[0].opts.method, "POST");
    const body = JSON.parse(calls[0].opts.body);
    assert.strictEqual(body.host, "kevinsmurdock.com");
    assert.strictEqual(body.key, key);
    assert.strictEqual(body.keyLocation, "https://kevinsmurdock.com/indexnow-key.txt");
    assert.deepStrictEqual(body.urlList, expected);
  });
  for (const ctx of ["deploy-preview", "branch-deploy", "dev", undefined]) {
    await check(`context ${ctx} never pings`, async () => {
      const calls = await run(ctx, ROOT);
      assert.strictEqual(calls.length, 0, `pinged in ${ctx}`);
    });
  }
  await check("a network error never fails the deploy", async () => {
    await run("production", ROOT, () => { throw new Error("ECONNRESET"); });
  });
  await check("a bad key or a foreign sitemap URL is refused, not sent", async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ks-indexnow-"));
    fs.writeFileSync(path.join(dir, "indexnow-key.txt"), "bad key!");
    fs.writeFileSync(path.join(dir, "sitemap.xml"), xml);
    assert.strictEqual((await run("production", dir)).length, 0, "sent with an invalid key");
    fs.writeFileSync(path.join(dir, "indexnow-key.txt"), key);
    fs.writeFileSync(path.join(dir, "sitemap.xml"), "<urlset><url><loc>https://evil.example/</loc></url></urlset>");
    assert.strictEqual((await run("production", dir)).length, 0, "sent another host's URL");
  });

  if (failures.length) { console.error("IndexNow plugin test FAILED:\n  " + failures.join("\n  ")); process.exit(1); }
  console.log(`IndexNow plugin test passed (${expected.length} sitemap URL(s), 7 cases)`);
})();
