(() => {
  const url = window.location.href;
  const hostname = window.location.hostname;
  const protocol = window.location.protocol;

  // Leere/technische Seiten ausschließen
  if (!["http:", "https:"].includes(protocol)) return;
  if (url.startsWith("about:") || url === "about:newtab") return;

  // Suchseiten ausschließen
  const blocklist = ["google.", "bing.", "duckduckgo.", "yahoo."];
  if (blocklist.some(domain => hostname.includes(domain))) return;

  // Inhalt prüfen
  const text = document.body?.innerText || "";
  if (text.length < 500) return;

  // Metadaten
  const title = document.title || "untitled";
  const timestamp = new Date().toISOString();
  const language = document.documentElement.lang || "unknown";
  const metaDescription = document.querySelector('meta[name="description"]')?.content || "";
  const metaKeywords = document.querySelector('meta[name="keywords"]')?.content || "";
  const h1 = document.querySelector("h1")?.innerText || "";
  const h2s = Array.from(document.querySelectorAll("h2")).map(h => h.innerText);

  const metadata = {
    url,
    hostname,
    title,
    timestamp,
    lang: language,
    description: metaDescription,
    keywords: metaKeywords,
    h1,
    h2: h2s,
    text
  };

  // An Background schicken (der macht den Upload)
  browser.runtime.sendMessage({
    type: "UPLOAD_ARTICLE",
    payload: metadata
  }).catch(err => console.error("❌ Message failed:", err));
})();
