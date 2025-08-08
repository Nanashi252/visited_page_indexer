(function () {
    const url = window.location.href;
    const hostname = window.location.hostname;
    const protocol = window.location.protocol;

    // Leere/technische Seiten ausschließen
    if (!["http:", "https:"].includes(protocol)) return;
    if (url.startsWith("about:") || url === "about:newtab") return;

    // Google & Co ausschließen
    const blocklist = ["google.", "bing.", "duckduckgo.", "yahoo."];
    if (blocklist.some(domain => hostname.includes(domain))) return;

    const text = document.body?.innerText || "";
    if (text.length < 500) return;

    // Metadaten extrahieren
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
        text // Hauptinhalt
    };

    fetch("http://localhost:8000/upload", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(metadata)
    })
    .then(response => {
        if (!response.ok) throw new Error("Upload fehlgeschlagen");
        return response.json();
    })
    .then(data => console.log("✅ Artikel gespeichert:", data))
    .catch(error => console.error("❌ Fehler beim Upload:", error));
})();
