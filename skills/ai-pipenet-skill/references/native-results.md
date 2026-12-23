# PIPENET Vision 1.11 原生执行与结果回读

## 已有结果先只读核验

以 PowerShell 调用包内脚本。`$skillDir` 指向本包根目录，`$model` 为单个 SDF 路径，`$archive` 为原生结果 ZIP 路径，`$caseName` 为包内模型文件名去掉扩展名。以下命令按需选一条。

```powershell
py -3.12 -B "$skillDir/scripts/read_transient.py" "$model"
py -3.12 -B "$skillDir/scripts/read_transient.py" "$archive" --case "$caseName" --sides
py -3.12 -B "$skillDir/scripts/read_transient.py" "$archive"
```

脚本只依赖 Python 标准库，读原目录或 ZIP 成员，不解压、不启动求解器。每个 SDF 输出一行 JSON，批量核对时逐条查 `error` 和退出码。0 表示已完成所列格式和数据检查，1 表示某组读取或检查失败，2 表示输入校验有警告或调用错误。带有警告时回查 OUT 原文。混合打包的主模型若无求解输出会报告缺件，可用 `--case` 指向具体计算副本。

适用范围为已验证的英文 Transient 1.11.0、同目录同主名小写扩展名 SDF/SLF/OUT/XML、模型用相对库名、压力 bar G、长度 m、时间 s、体积 L、力 N。其他版本、库结构、单位或表头先按原文核对。仅有独立程序的 .out 或数据汇总表时，按其自身格式核验。RES 是否随包归档由 `res_present` 记录。缺少 RES 时仍可核对 XML 中的极值和 OUT 已打印的数据，图形曲线另查。

| 返回字段 | 读数方法 |
|---|---|
| `dt_s`、`output_s`、`model_start_s`、`model_end_s` | XML 实际计算步长、打印间隔和经 OUT 核对的模型时窗。图形输出另看 SDF 的 `Graphical-output`。检查实际时程序列是否到达终点 |
| `pipes / short / elastic` | OUT 的实际分类。用 OUT 各管段的 short 标志追查具体对象，比较缩步前后哪些管线改变分类 |
| `network` | 对管、节点和元件双侧取全窗极值，与 OUT 全网最高、最低压力交叉核对。包含初态及数值边界。打印精度差异按已验证样本处理，不能用作工程容差 |
| `pipe / node / valve / other_device` | 各类独立的 high 和 low。high 读 `max_MPag / t_max_s`，low 读 `min_MPag / t_min_s`。管内位置取对应 `max_x_m / min_x_m`，从模型管首量起。并列极值默认列其中一处 |
| `--sides` | 增列每个元件 input、output 及其连接节点的压力包络。VALV 和 NRTV 计入模型阀类，泵另列。依据项目映射筛实体阀，禁止用通用名称规则自动删阀 |
| `vapour_enabled / vapour_MPag / cavity` | 仅在启用汽腔选项时读汽化线、受影响管段数、并列首发点、最大单网格及在终点达到最大值的网格。终点状态仍要查末段时程 |
| `force_count / force_abs_peak` | Simple-forces 所列控制体数和绝对值最大的一项，保留符号、编号与时刻。为空时不能填零。逐段完整时程回原表查取 |

脚本核标题、同名库可解析性、输入错误和警告数、初稳成功、瞬态完成、单位、时窗、标签覆盖、元件两侧与连接节点极值。识别的表为 `Max-min-pressure-pipes`、`Max-min-result-nodes`、`Max-min-pressure-others`、`First-max-cavity`、`Simple-forces`。字段名与单位需双重核对，XML 的 `unit="pressure"` 仅说明物理量。已核对的样本中 SDF 的 `vapour-pressure` 与 `air-pressure` 是 Pa(a)，二者相减除以 10⁶ 得 MPa(g)，XML 的 bar(g) 除以 10 得 MPa(g)。不要把 SDF 显示单位直接套在内部值上。

**仍需人工或项目程序核查**：源文件版本和散列、实际连接、曲线及单位、与同名旧结果混用的可能性、求解阶段额外警告、完整时程、具体受力段定义。若有清单和 `native.json`，复核文件散列、算例名、求解器及状态。生成参数摘要与原生输入有差异时，对照实际 SDF/SLF 和 OUT 回显追查。多个包内 XML 同哈希只计一份结果内容，不能用文件数推断独立工况数。

## 需要新算或复算时

以下步骤基于 Windows 桌面版的使用记录。按任务权限、软件构建和项目目录复核后操作。

1. 确认本机模块、版本及授权可用。识别本次工作的进程和工作副本，保留原始 SDF/SLF 与结果。独立算例用唯一目录，副本配相对库名。检查 `Output`、`Graphical-output` 和结果文件路径，避免沿用旧工程的绝对输出位置。需要复开核对时保存到副本，比较元件类型、端点、口径、长度、高差、附加 K、曲线和信息节点，记录被软件归一化或写成 Unset 的字段。
2. 工作目录和进程 TEMP/TMP/TMPDIR 限定在项目指定的工作区。另查 `HKCU\Software\Sunrise - PIPENET\PIPENET\Settings-Paths` 中的 `Temporary_Pathname`。该版本还会在那里写 temp.dat、temp.sdf、temp.slf、temp.pdf、RESULTS.SRF。先确认无共享同一配置的活动会话。只有具备修改权限且可可靠恢复时，才在短时独占范围记录原值、指向本次独立临时目录并回读。进程退出后在 finally 核查并恢复本次所改的值。如有并发修改，保留现场并报告差异。无法约束落点时只做离线检查。
3. 先跑一个代表算例。优先复用已验证的本地入口。历史桌面流程由 `uic.exe` 打开副本，用进程 ID、模块窗口名、模型名和实际菜单识别 `Calculation → Go…`。在 Calculation options 核对输出目录、主名与步长。旧版控件编号仅供定位，遇新对话框、错误或超时，记录状态并暂停该组，禁止自动确认未知提示或操作其他会话。
4. 退出后核 OUT 的 `DATA` 路径和实际新增文件。长路径可能在回显中折行。确认同组文件新鲜、初态稳定、指定事件确实生效，才串行扩展。若输入文件有变而旧结果仍在，单独建新副本。重试保留失败组及实际差异。
5. OUT 先核 `END OF VALIDATION`、`Attempting calculation of an initial steady state` 后的成功记录和 `Successful completion of the simulation.`。初始猜值成功不能替代初稳成功。XML 核版本、求解实际步长、汽腔选项、极值表。OUT 末页打印索引截断时，逐表验证标题、列、首末时刻和行数；任一数据区缺失则限制相应时程用途。

## 复算后的交接

按算例列明来源、路径、激活边界、输入与结果散列、求解状态、警告处置和数值复核。提交所需 SDF/SLF、OUT/XML、可用的 RES 和关键时程。回放案例附外部轨迹及插值误差，独立程序另附实际输入、版本与失败记录。涉及力交换时检查实际生成格式和应力软件导入回读。F2C 等力交换文件需按接收端要求核实格式、节点、时标和方向。
