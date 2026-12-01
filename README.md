# SuperEBPro MCP 0.3

威纶通 EasyBuilder Pro 原生 HMI 工程工具。统一 Python 核心、CLI、stdio MCP 和 Agent Skill。支持从官方空白模板离线生成完整工程、编辑已证明无损的现有工程，以及原生对象样本编码 + UIA/Win32 装配。不依赖 Computer Use，不提供 PLC 在线控制或 HMI 下载。

## 当前能力

1.基于离线工程的编辑、修改以及大量控件生成。
2.基于在线工程的窗口读取与剪切板识别粘贴实现大量控件修改。
3.基于js控件实现高级复杂功能的窗口UI。


## 安装与迁移

Windows x64、Python 3.13。编辑器操作还需要匹配的 EasyBuilder Pro V6.10.02.284s 和所用中文字体。拷贝本目录源码或解压发布包后运行：

```powershell
.\install.ps1 -ConfigureCodex
.\.venv\Scripts\superebpro.exe doctor
.\.venv\Scripts\superebpro.exe capabilities
```

需要完整工程生成、解析及直接文件编辑时使用 `.\install.ps1 -Direct -ConfigureCodex`。此选项额外安装固定版本和 SHA256 的第三方 emtp-toolkit 1.0.0；本包提供经实测的兼容修复，迁移包不捆绑第三方 wheel。模板路径必须显式提供，新电脑使用其本机合法安装的官方模板。

不复制旧 `.venv`、PID/HWND、运行日志到新电脑。安装脚本会重建环境；只新增 Codex 的 `superebpro` MCP 和同名 Skill，并备份配置。MCP 注册后需让 Codex 新建/重新加载工具会话；当前已运行会话不保证热发现。

其他支持 MCP 的 Agent 使用 stdio 配置：command=`<安装目录>/.venv/Scripts/python.exe`，args=`["-m","superebpro.server"]`，env=`{"PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1"}`。无需设置 cwd；无需访问原 `D:/Work/HmiExamples`。

## 接口与示例

```powershell
.\.venv\Scripts\superebpro.exe tools
.\.venv\Scripts\superebpro.exe call ebpro_native_build --args-file D:\Work\build_args.json
```

`build_args.json` 内容：`{"spec_path":"C:/Tools/superebpro-mcp/examples/native_page.json","output":"D:/Work/demo-build"}`。output 必须是新目录。完整字段见 [格式说明](skills/superebpro-mcp/references/formats.md)。CLI `call` 与 MCP 工具名及参数一致。

26 个工具覆盖：doctor、capabilities、project_inspect、workspace_create、native_inspect、native_compare、native_build、native_learn_geometry、native_relayout、native_style、list_projects、activate_window、capture_window、plan_apply、apply、compile、simulate、simulator_capture、deliver、direct_inspect、direct_roundtrip、direct_plan_color、direct_apply_color，以及 project_generate、project_edit、project_scan（工具名均以 `ebpro_` 开头）。

完整工程接口：

- `project_generate(spec_path,template,output)`：按 JSON 规范创建完整 `.cmtp/.emtp`，例 `template="C:/EBpro/project/template_1024x600.cmtp"`、`spec_path="C:/Tools/superebpro-mcp/examples/offline_project.json"`。输出必须是不存在的绝对文件路径。
- `project_edit(project,spec_path,output)`：追加/重建业务页面，或调整已支持对象的布局、外观和地址。源工程必须先通过完整解析与明文无损往返检查。
- `project_scan(project,window=None)`：读取窗口、对象类型、坐标、标签、可识别地址及子系统清单；不代表现场通信验证。

“从零生成”以官方模板承载硬件、系统窗口、字体和资源，再生成业务页面与配置；不声称从零拼凑全部厂商文件字段。基础示例含3页、8类控件；`examples/offline_project_with_alarms.json` 扩展为4页（10/11/12/13）、9类控件。可选子系统支持通信端口、标签、文字库、报警配置、采样、配方和宏。

离线工程流程：检查环境 → 指定模板或工作副本 → scan/编写规范 → generate/edit 到新文件 → 官方打开与完整字体编译 → 离线模拟 → 官方保存后重新解析核对 → 交付。原生装配路线仍使用 capture/build → plan_apply → apply → 编译与模拟。

## 范围与边界

- project_inspect 仅工程身份/容器头；project_scan 才读取工程对象。v0.3 已修复两份内部测试工程的已知解析阻碍，完整解析再保存达到整文件逐字节一致，并与官方原生捕获核对。此证据不等于任意工程、版本或控件均可完整语义编辑。
- project_generate/edit 限定业务页10..49，保护其他窗口；未知对象和字段原样保留，不允许猜测其字段修改。S7 符号树仅支持有界解析及无损保留，未开放符号树语义编辑。
- direct_plan_color / direct_apply_color 仅调整经原生捕获确认的唯一静态矩形填充/边框 RGB，限定 6.10.02.284、492/492、190 字节对象。修改最多6字节，其他明文完全一致；输出新文件，仍须官方编译和离线模拟。
- native_build 生成原生剪贴板对象包；project_generate 才输出完整工程。第9类 `alarm_display` 限定官方492格式，已通过完整字体编译及离线模拟报警触发/复位；支持位置、四色和消息字符数，拒绝未知对象前缀。旧433模板可生成基础8类；使用AL前，先将模板工作副本用官方编辑器保存升级492。
- 原生新建编码器限定在采样的控件/格式/1024×600。Local HMI 地址是测试镜像，不表示 PLC 接线完成。
- 旧控件移动依赖独立 A/B/A 证据；样式仅支持已校准 FK/TX，其他复杂对象保留原始业务数据。
- apply 校验源哈希、修正粘贴偏移、严格比较对象正文；未知原生重序列化差异会停在 needs_review，而不会忽略。
- UI操作按工程/PID互斥；失败可能留下未保存的部分编辑，保留计划备份和日志，不盲目重试。
- 编译使用厂商软件，可能覆盖同名编译产物。simulate 仅离线；截图不是完整功能验收。
- JS和浏览器历史路线见能力文档，未暴露会选择“最新临时目录”的旧同步脚本。

## 工程结构

`src/superebpro/` 统一核心和 MCP；`vendor/` 119 个受控样本/编码器/适配器及 SHA256 清单；`examples/` 原生构建示例；`tests/` 回归测试；`scripts/` 注册/协议验收/发布脚本；`skills/` 跨 Agent 指南；`validation/` 与 `dist/` 为本地生成目录，不纳入公开仓库。

查看 [能力及验证说明](docs/CAPABILITIES.md)。历史项目证据与新封装测试分别记录，不把历史成功扩展成任意版本/机型可用。

本轮39项回归通过；26个MCP工具注册及新增3个工程API实际调用通过。含AL的完整工程编译0错误/1条Arial字体注意，模拟验证LB110报警出现及复位清除；采样持久化、配方操作、真实设备通信仍未验收。


公开仓库不包含私有项目、原始测试证据或截图；历史工程验证仅保留匿名摘要。请参阅 PUBLICATION.md 和 THIRD_PARTY_NOTICES.md。
