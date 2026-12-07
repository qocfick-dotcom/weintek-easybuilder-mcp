# SuperEBPro — Weintek EasyBuilder Pro MCP

**威纶通 HMI 工程生成、界面改版与 JS 可视化工具 · v0.4**

MCP server for Weintek EasyBuilder Pro: native HMI generation, UI restyling, JavaScript integration and offline validation.

仓库：[weintek-easybuilder-mcp](https://github.com/qocfick-dotcom/weintek-easybuilder-mcp)（原名 `superebpro-mcp`）。工具品牌为 SuperEBPro；Python 包、CLI、Skill 和 MCP 配置沿用原名称，已有安装无需因仓库改名而重新配置。

威纶通 EasyBuilder Pro 原生 HMI 工程工具。统一 Python 核心、CLI、stdio MCP 和 Agent Skill，覆盖离线工程生成、保留动作的 UI 改版、原生 JS 对象源码接入，以及官方编译和离线巡检。

## 当前能力

| 方向 | 可以做什么 | 交付/边界 |
|---|---|---|
| 离线工程 | 从官方模板生成业务页面；扫描、编辑已证明无损的工程 | 新工程文件与审计；未知字段保留 |
| 原生 UI 改版 | 重排控件、调整字体与图片皮肤、增加有明确绑定的状态显示 | 保留原控件动作、权限和地址；计划绑定源文件哈希 |
| 布局到工程 | 同一份布局 JSON 生成预览、静态底图、按钮状态图和 restyle v2 规范 | HTML/CSS 在电脑端渲染成资产，HMI 运行原生控件 |
| 原生编辑器 | 识别已打开工程、捕获/粘贴原生对象、精确打开工程 | “编辑器连接”不表示连接 PLC 在线控制 |
| JS 高级画面 | 向已有 JS 对象写入源码，读回核对，可调整位置尺寸 | 配置订阅需预先建立；提供 Canvas 2.5D 接入指南 |
| 验证与交付 | 字体检查、绑定审计、官方完整字体编译、模拟器逐步截图、哈希清单 | 不含 HMI 下载或 PLC 在线控制；实机另行验收 |

共有 **36 个 MCP 工具**。完整范围见 [能力表](docs/CAPABILITIES.md)，接口与参数见 [工具索引](docs/TOOLS.md)。

## HMI 审美与布局参考

提供一套可复用的 **B 风格**：暖白底、石板蓝主色、轻边框与浅层按钮、稳定的页眉和底部导航。稀疏页面保留正常控件尺寸与留白；气缸强调宽按钮与精简 I/O 提示；伺服使用轴卡片与模式分区；设备视图强调执行件、到位反馈和少量固定视角。

![B 风格通用布局示意，非实机截图](docs/assets/hmi-b-reference.png)

- [B 风格设计指南](docs/HMI_B_STYLE.md)：配色、尺寸、菜单、首页、气缸、伺服、参数、步序和设备视图。
- [独立参考图源](docs/assets/hmi-b-reference.svg)：原创通用示意；无现场名称、真实点表或 CAD。
- [原生 UI 接入流程](docs/WORKFLOW_V2.md)：设计稿怎样落成可编译工程。
- [Canvas 2.5D 接入指南](docs/JS_CANVAS_GUIDE.md)：轻量材质、独立运动、输入确认、失效状态与性能验证。

参考图用于设计讨论，不是可下载 HMI 工程，也不是设备性能证明。项目坐标、绑定、互锁与动作必须按用户自己的工程重新核对。

## 安装与迁移

Windows x64、Python 3.13。编辑器操作限定已校验的 EasyBuilder Pro **6.10.02.284s** 与匹配字体；布局渲染还需本机 Edge/Chrome（可用 `SUPEREBPRO_BROWSER` 指定）。

```powershell
.\install.ps1 -Direct -ConfigureCodex
.\.venv\Scripts\superebpro.exe doctor
.\.venv\Scripts\superebpro.exe capabilities
.\.venv\Scripts\superebpro.exe tools
```

`-Direct` 安装固定版本及 SHA256 的可选 emtp-toolkit 1.0.0；完整工程、restyle 和布局路线需要它。本库不捆绑第三方 wheel、EasyBuilder Pro、官方模板或字体，使用者提供合法安装。只用原生剪贴板路线可省略 `-Direct`。

`-ConfigureCodex` 备份配置并注册 MCP 与 Skill；其他 Agent 使用 stdio：command 为安装目录下 `.venv/Scripts/python.exe`，args 为 `["-m","superebpro.server"]`，env 为 `{"PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1"}`。注册后重新加载工具会话。无需原开发机路径；不要复制旧虚拟环境、窗口句柄或日志。

## 使用流程

1. `doctor` / `capabilities` 检查环境与边界；`workspace_create` 创建隔离副本。
2. `project_scan` 盘点对象，必要时执行 `tag_lookup` / `binding_audit`。
3. 生成新页面使用 `project_generate`；现有页面改版使用 `layout_build` → `project_restyle_plan` → `project_restyle_apply`。
4. JS 内容使用 `js_object_set` 写入**已有**对象；先备份工程，再读回核对源码。
5. 官方完整字体 `compile` → `simulate` / `simulator_tour` → 功能核对 → `deliver`。

工具名均带 `ebpro_` 前缀。CLI 与 MCP 共用实现：

```powershell
.\.venv\Scripts\superebpro.exe call ebpro_native_build --args-file C:\Work\build_args.json
```

参数文件例：`{"spec_path":"C:/Tools/weintek-easybuilder-mcp/examples/native_page.json","output":"C:/Work/demo-build"}`。路径必须绝对，输出目录必须不存在。见 [格式说明](skills/superebpro-mcp/references/formats.md) 与 [布局示例](examples/b_style_mockup.json)。

## 能力边界与验证

完整工程编辑前，源文件必须通过解析及明文无损往返；未知结构不能跳过。`project_generate/edit` 限业务页 10..49；restyle 可处理已存在的合格全尺寸业务页，保护系统页 50..99。它们不是任意控件、任意版本的通用编辑器。

JS 原生 Canvas 与桌面浏览器运行环境不同。电脑预览帧率、离线模拟帧率、实机帧率必须分别记录；不作全系列屏幕的 FPS 保证。工具不提供 PLC 在线控制、HMI 下载或受保护编译工程反编译。采样持久化、配方操作和现场通信不因“编译通过”自动视为已验收。

本次验证范围见 [公开验证摘要](docs/VALIDATION.md)。复现软件检查：

```powershell
python -m pytest -q
python scripts/check_mcp.py
```

`pytest` 是开发测试依赖，需另行安装；使用已安装本库的 Python 环境。完整测试需可选 direct 依赖、Windows 字体及 Edge/Chrome。原始验证日志留在本地 `validation/`。

公开内容只包含通用实现、合成测试、匿名技术经验与原创布局示意。实际工程、现场截图、点表、CAD、编译产物和凭据不随仓库发布。见 [发布范围](PUBLICATION.md) 与 [第三方说明](THIRD_PARTY_NOTICES.md)。

## 相关工程工具

- [SuperPLC — Siemens TIA Portal MCP](https://github.com/qocfick-dotcom/siemens-tia-portal-mcp)：西门子博图 PLC、硬件、VCI 与 HMI 工程自动化。
- [QElectroTech MCP](https://github.com/qocfick-dotcom/qelectrotech-mcp)：电气原理图建模、布局审查、跨页关联与 PDF 导出。
