// Pings IndexNow (Bing, Yandex, Seznam, Naver...) with every sitemap URL after a
// successful PRODUCTION deploy, so a change to kevinsmurdock.com is re-crawled in
// hours instead of weeks. Deploy previews and branch deploys never ping.
// It never fails a deploy: any error is reported and the deploy stands.
//
// Replaces netlify-plugin-submit-sitemap, whose Google and Bing "sitemap ping"
// endpoints were retired by both engines (Google 2023, Bing 2022); Google reads
// the sitemap through Search Console and robots.txt instead.
const fs = require("fs");
const path = require("path");

const SITE = "https://kevinsmurdock.com";
const ENDPOINT = "https://api.indexnow.org/indexnow";

function buildPayload(publishDir) {
  const key = fs.readFileSync(path.join(publishDir, "indexnow-key.txt"), "utf8").trim();
  if (!/^[A-Za-z0-9-]{8,128}$/.test(key)) throw new Error("indexnow-key.txt is not a valid IndexNow key");
  const xml = fs.readFileSync(path.join(publishDir, "sitemap.xml"), "utf8");
  const host = new URL(SITE).host;
  const urlList = [...xml.matchAll(/<loc>\s*([^<\s]+)\s*<\/loc>/g)].map((m) => m[1])
    .filter((u) => { try { return new URL(u).host === host; } catch { return false; } });
  if (urlList.length === 0) throw new Error("sitemap.xml lists no kevinsmurdock.com URLs");
  return { host, key, keyLocation: `${SITE}/indexnow-key.txt`, urlList };
}

module.exports = {
  // Netlify refuses a plugin that exports anything but event handlers,
  // so helpers stay private to this file.
  async onSuccess({ constants, utils }) {
    const report = (summary) => {
      console.log(`IndexNow: ${summary}`);
      try { utils.status.show({ title: "IndexNow", summary }); } catch {}
    };
    if (process.env.CONTEXT !== "production") return report(`skipped (context ${process.env.CONTEXT || "unset"})`);
    try {
      const body = buildPayload(constants.PUBLISH_DIR);
      const r = await fetch(ENDPOINT, {
        method: "POST",
        headers: { "content-type": "application/json; charset=utf-8" },
        body: JSON.stringify(body),
      });
      report(`api.indexnow.org answered HTTP ${r.status} for ${body.urlList.length} URL(s)`);
    } catch (e) {
      report(`ping failed (${e.message}); deploy unaffected`);
    }
  },
};
