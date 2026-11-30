const examples = {
  create: {
    title: "创建技能和工具包",
    code: 'agent-tools init-skill my-stack --description "团队开发规范"\nagent-tools init-package my-cli --title "我的工具" --description "本地工具"',
    note: "技能骨架写入 skills/，工具包骨架写入 packages/。知识笔记可以直接在 knowledge/ 下维护。"
  },
  validate: {
    title: "检查工作区",
    code: "agent-tools validate\nagent-tools list",
    note: "validate 检查文件契约，并通过临时软链试运行工具的 --help。list 列出当前资产和注册目录。"
  },
  sync: {
    title: "预览并同步软链",
    code: "agent-tools sync --check\nagent-tools sync",
    note: "默认把技能注册到 ~/.agents/skills，把 CLI 注册到 ~/.local/bin。同步保留来自外部的同名文件或软链。"
  }
};

const steps = document.querySelectorAll(".step");
steps.forEach(button => {
  button.addEventListener("click", () => {
    const example = examples[button.dataset.step];
    steps.forEach(step => step.setAttribute("aria-pressed", String(step === button)));
    document.querySelector("#sample-title").textContent = example.title;
    document.querySelector("#sample-code").textContent = example.code;
    document.querySelector("#sample-note").textContent = example.note;
  });
});

const copyButton = document.querySelector("#copy");
const prompt = document.querySelector("#prompt");
const copyStatus = document.querySelector("#copy-status");
copyButton.hidden = false;
copyButton.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(prompt.value);
    copyStatus.textContent = "已复制，可以粘贴给你的 Agent。";
  } catch {
    prompt.focus();
    prompt.select();
    copyStatus.textContent = "提示词已选中，请手动复制。";
  }
});
