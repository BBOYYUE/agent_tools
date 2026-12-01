const copyButton = document.querySelector("#copy");
const prompt = document.querySelector("#install-prompt");
const copyStatus = document.querySelector("#copy-status");

copyButton.hidden = false;
copyButton.addEventListener("click", async () => {
  copyButton.disabled = true;
  copyStatus.textContent = "正在复制…";
  prompt.focus();
  prompt.select();

  const finishCopy = () => {
    copyButton.disabled = false;
    copyButton.textContent = "已复制";
    copyStatus.textContent = "已复制，可以粘贴给你的 Agent。";
  };
  const selectPrompt = () => {
    copyButton.disabled = false;
    copyButton.textContent = "复制提示词";
    copyStatus.textContent = "提示词已选中，请手动复制。";
  };

  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {}
  if (copied) {
    finishCopy();
    return;
  }

  if (!navigator.clipboard?.writeText) {
    selectPrompt();
    return;
  }

  let timeout;
  try {
    await Promise.race([
      navigator.clipboard.writeText(prompt.value),
      new Promise((_, reject) => {
        timeout = window.setTimeout(() => reject(new Error("Clipboard timeout")), 1200);
      })
    ]);
    finishCopy();
  } catch {
    selectPrompt();
  } finally {
    window.clearTimeout(timeout);
  }
});
