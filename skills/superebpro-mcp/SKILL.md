---
name: superebpro-mcp
description: 使用 SuperEBPro MCP 或 CLI 分析、生成、重排和验证威纶通 EasyBuilder Pro 原生 HMI；适用于 .cmtp/.emtp 工程、原生剪贴板对象、保留变量动作的 UI 改版、官方离线编译和模拟截图。
---

# SuperEBPro

先调用 `ebpro_doctor` 和 `ebpro_capabilities`。MCP 服务名为 `superebpro`；不可用时使用安装目录的 `.venv/Scripts/superebpro.exe call <工具名> --args-file <绝对JSON路径>`。CLI 与 MCP 调用相同实现。

- 用户授权的工程/UI 修改可以直接推进；工具计划是供核对的具体数据，不是额外要求用户反复确认。
- v0.3 有26个工具。完整工程路线为 `project_generate(spec_path,template,output)`、`project_edit(project,spec_path,output)`、`project_scan(project,window=None)`；原生样本编码、UIA/Win32 装配和官方编译路线继续可用。无需 Computer Use。
- `project_inspect` 仅工程身份和容器头；对象分析使用 `project_scan`。generate 需显式指定本机官方空白模板：硬件、系统窗口及资源沿用模板，业务页面与配置从 JSON 生成。不是从空字节重造全部格式。
- 已修复两个真实 DemoProject 工程的已知解析异常，各72窗口，整文件解析保存字节一致并有官方对象核对。仅在每个输入都通过完整解析/明文无损往返后允许 edit；未知结构不能跳过。S7符号树及类型112/74未知字段只保留原始字节，不开放语义编辑。
- generate/edit 限定业务窗口10..49，系统及未改窗口保持原样；生成支持8类基础控件和受限子系统，第9类 `alarm_display` 限定官方492原生profile，已通过完整字体编译及离线报警触发/复位验证。旧433模板须用官方编辑器保存工作副本升级后才能生成AL。用 scan 返回的对象索引编辑；不能混用剪贴板序号、工程序号与页面索引。详见 [formats.md](references/formats.md)。
- `direct_inspect`/`direct_roundtrip` 用于容器验证/原样副本；`direct_plan_color`/`direct_apply_color` 仍是独立的静态矩形6字节 RGB 路线，要求官方捕获、唯一匹配及固定版本。
- direct 输出必须是新文件，计划绑定源文件和捕获哈希；应用前重新计算计划。编辑后用官方完整字体编译和离线模拟验证。安装 `-Direct` 可选依赖；doctor 的 direct_backend 报告就绪情况。
- 所有路径显式使用绝对路径。先 `workspace_create` 创建源快照和工作副本，目标目录必须不存在。原始工程不作为试验副本。
- `native_build` 接收 JSON batches，输出 `.bin` 和 sidecar，不会自动生成整个 `.cmtp`。格式与限制见 [formats.md](references/formats.md)。
- 旧工程重排先获得独立 source/moved/restored 三份原生捕获，再 `native_learn_geometry`、`native_relayout`；`native_style` 仅改已校准的 FK/TX 外观并保留全部对象。不能猜未知字段。
- UI 工具使用已打开的工程，核对完整路径和二进制版本；`activate_window` 只切换已打开的编辑器页。离线 generate/edit 可创建范围内业务页，不能据此假定任意 UI 新建窗口流程已自动化。
- `plan_apply` 生成工程/页面备份及输入哈希后，审查页面号、append/replace 模式和对象清单，再 `apply`。默认 append；replace 表示明确替换当前页对象。不要将重复执行当成幂等更新。
- 如果 `apply.json` 为 `needs_review`，检查备份、已经应用的批次和当前页面；不要删除日志盲目重试。只在受控工作副本恢复。
- 一次只能有一个窗口写操作；同一 PID 有进程互斥，剪贴板跨实例也应串行。GDI 编码由独立进程执行，不要与 UIA 混到同一进程。
- 生成/编辑输出总是新工程，不覆盖输入；先审查 build sidecar 中对象、地址、修改窗口与子系统计数。官方打开后执行完整字体 `compile`，检查错误及提示，再离线模拟；官方保存升级后再 scan 验证可重新解析。捕获、字节一致、编译、运行和现场验证是不同证据。
- 现有工具不提供 PLC 在线控制或 HMI 下载；本地 LW/LB 样例不能直接视为真实 PLC 接线。采样持久化、配方操作、现场通信尚未验收，不能将配置生成和编译通过当作运行功能已验证。

交付使用 `deliver`，保留当前工程和编译结果的哈希、差异审计、截图及未验证项目。新电脑先运行 doctor 和离线示例；历史通过记录不能替代新机器验收。
