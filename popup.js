// Die Suche
const API = "http://localhost:8000";

async function search(q) {
  const out = document.getElementById("out");
  out.textContent = "Suche...";
  try {
    const res = await fetch(`${API}/search?q=${encodeURIComponent(q)}&limit=8`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    out.innerHTML = "";
    if (!data.results || data.results.length === 0) {
      out.textContent = "Keine Treffer.";
      return;
    }
    for (const r of data.results) {
      const div = document.createElement("div");
      div.className = "item";
      div.innerHTML = `
        <div class="title">${r.title ?? "(ohne Titel)"}</div>
        <div class="url">${r.url ?? ""}</div>
        <div class="meta">${r.h1 ?? ""}</div>
      `;
      div.onclick = () => r.url && browser.tabs.create({ url: r.url });
      out.appendChild(div);
    }
  } catch (e) {
    out.textContent = "Fehler: " + e.message;
    console.error(e);
  }
}

document.getElementById("go").onclick = () => {
  const q = document.getElementById("q").value.trim();
  if (q.length < 2) return;
  search(q);
};

document.getElementById("q").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("go").click();
});