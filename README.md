# AI-PIPENET-SKILL

给 Codex 使用的 PIPENET Vision 瞬态水击复核技能，附一个可独立运行的 Python 结果读取工具。

A Codex skill and an offline Python reader for reviewing PIPENET Transient water hammer studies. The reader checks existing results without launching the solver.

## 可以用它核对什么

| 工程问题 | 复核重点 |
|---|---|
| 停泵、关阀或紧急脱离后，哪条流路被切断？ | 从源到汇核对三通、止回方向、旁路、共用阀和事件时序 |
| 同样的关阀时间，为什么峰压不同？ | 分开看执行机构行程、相对 Cv、实际减流时段、初始流量和波传播时间 |
| 阀侧压力满足限值，管道沿线是否也满足？ | 对照管内、节点和元件两侧的极值，定位里程、时刻与计算步长 |
| 低压后是否已经回填？ | 追踪首汽腔和末段时程，区分局部消腔、回冲与全线恢复 |
| 能否给应力专业提资？ | 核对控制体、方向、共同时间基准及力的数值敏感性，保留有符号的力时程 |

## 在 Codex 中安装

可以直接告诉 Codex

> 请用 $skill-installer 从 GitHub 仓库 leoyong1983-spec/AI-PIPENET-SKILL 安装 skills/ai-pipenet-skill。

也可以在 Windows PowerShell 中运行以下命令。示例使用默认 Codex 目录及 Python 3.12。

```powershell
py -3.12 -B "$env:USERPROFILE\.codex\skills\.system\skill-installer\scripts\install-skill-from-github.py" --repo leoyong1983-spec/AI-PIPENET-SKILL --path skills/ai-pipenet-skill
```

安装后在下一轮对话中指定本地文件并尝试以下请求。

> 请用 $ai-pipenet-skill 只读复核这批水击算例，先检查初稳、瞬态完成标志和单位，再按工况列出管内与阀侧最大、最小压力，标出需要延长时窗或复查步长的工况。

## 单独回读结果

在仓库根目录执行下列命令之一。将示例路径与算例名换成本地实际值。脚本只依赖 Python 标准库。

```powershell
$reader = ".\skills\ai-pipenet-skill\scripts\read_transient.py"
py -3.12 -B $reader ".\results\case01.sdf"
py -3.12 -B $reader ".\results.zip" --case case01 --sides
py -3.12 -B $reader ".\results.zip"
```

- 输入为同目录同主名的 `.sdf`、`.slf`、`.out`、`.xml`，或包含这些文件组的 ZIP。模型应相对引用同名库文件。`.res` 可选。ZIP 直接读取，无需解压。
- 已核对英文 Transient 1.11.0 输出，单位为 bar G、m、s、L、N。其他版本、单位或表头需先核对格式。
- 每组输出一行 JSON。`network` 给出全网压力范围，`pipe`、`node`、`valve` 和 `other_device` 分列对象极值。`--sides` 增列元件双侧。压力以 MPa(g) 表示，`force_abs_peak` 保留峰值符号，单位为 kN。
- 退出码 `0` 表示所列检查通过，`1` 表示有结果组读取或校验失败，`2` 表示输入校验有警告或调用出错。逐项查看 `error`、`warnings` 和原始 OUT。

## 使用范围

本仓库提供复核方法和只读脚本，不包含工程数据、PIPENET 软件或授权。新算及复算需另备可用的求解环境。极值摘要无法替代同步时程、现场动作资料和工程师对设计限值的确认。

[技能入口](skills/ai-pipenet-skill/SKILL.md) · [建模与工况](skills/ai-pipenet-skill/references/model-and-events.md) · [原生结果与字段](skills/ai-pipenet-skill/references/native-results.md) · [结果判读与常见误判](skills/ai-pipenet-skill/references/review-cases.md) · [MIT 许可](LICENSE)
