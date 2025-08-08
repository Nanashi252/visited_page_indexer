browser.runtime.onMessage.addListener((msg) => {
  if (msg.type === "SAVE_TEXT") {
    const blob = new Blob([msg.payload.content], { type: "applications/json" });
    const url = URL.createObjectURL(blob);

    browser.downloads.download({
      url,
      filename: `gespeichert/${msg.payload.filename}`,
      saveAs: false,
      conflictAction: "uniquify"
    });
  }
});
