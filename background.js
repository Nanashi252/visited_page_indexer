const API = "http://127.0.0.1:8000"; // 127.0.0.1 ist zuverlässiger als localhost

browser.runtime.onMessage.addListener(async (msg, sender) => {
  if (msg.type === "UPLOAD_ARTICLE") {
    try {
      const res = await fetch(`${API}/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(msg.payload)
      });
      if (!res.ok) {
        const text = await res.text();
        console.error("Upload failed:", res.status, text);
        return;
      }
      const data = await res.json();
      console.log("Upload ok:", data);
    } catch (e) {
      console.error("Upload error:", e);
    }
  }
});
