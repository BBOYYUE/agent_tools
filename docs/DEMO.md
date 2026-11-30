# 装好后，让 Agent 创建并复用一个工具

这个例子把重复的英文短文本统计交给本地工具。Agent 先创建并注册一次，后续可以根据工具包的 `SKILL.md` 和 `--help` 调用同一个命令。

## 第一次，创建并试运行

按[安装指南](INSTALL.md)完成安装。在可写的演示工作区把下面这句话交给 Coding Agent。

> 用 Agent Tools 创建一个名为 `word-tally` 的本地工具包，为它写好技能说明和清单。提供 `count --text TEXT` 子命令，按 Python `str.split()` 的规则统计以空白分隔的词，输出带 `words` 字段的 JSON。校验并同步后，从工作区外通过注册的命令试跑 “Skills make tools reusable”。

Agent 会用 `init-package` 起步，补齐实现和包内使用说明，运行 `validate`、`sync` 和 `word-tally count --help`，然后执行注册后的命令。默认注册目录下的调用和预期输出如下。

```sh
"$HOME/.local/bin/word-tally" count --text "Skills make tools reusable"
# {"words": 4}
```

## 第二次，在别的任务里复用

在能发现该技能的新会话里发送：

> 用 `word-tally` 统计 “A shared CLI stays useful” 的词数。

这一次，Agent 读取已注册工具包的技能说明，查阅子命令帮助，再传入新的文本，得到 `{"words": 5}`。客户端目录和执行环境的检查方法见[兼容性说明](COMPATIBILITY.md)。
