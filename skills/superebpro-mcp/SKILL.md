---
name: superebpro-mcp
description: 使用 SuperEBPro MCP 或 CLI 生成、改版和验证威纶通原生 HMI；支持工程扫描、保留动作的布局与多态皮肤、已有 JS 对象源码写入、官方编译和离线巡检。
---

# SuperEBPro

先调用 `ebpro_doctor` 与 `ebpro_capabilities`。MCP 服务名 `superebpro`；不可用时用安装目录 `.venv/Scripts/superebpro.exe call <工具名> --args-file <绝对JSON路径>`，CLI 与 MCP 共用实现。v0.4 公开 36 个工具。

- 用户已授权的工程/UI 修改直接推进；计划用于核对具体输入，不增加反复确认。默认使用隔离副本，输出新文件/目录。
- `project_inspect` 仅身份/容器头，`project_scan` 读对象与绑定。完整编辑必须先通过源文件解析及明文无损往返；未知结构不能跳过或猜测。
- `project_generate/edit` 限业务页 10..49；模板承载硬件/系统/资源，不是从零字节重造工程。基础控件、AL profile、子系统及地址限制见 [formats.md](references/formats.md)。
- 改版优先 `layout_build` → `project_restyle_plan` → `project_restyle_apply`。原生业务对象保留动作/权限/地址；新显示、按钮或导航结构的意义独立核对。restyle 可用已存在的合格全尺寸业务页，系统页 50..99 保护。
- `tag_lookup` 与 `binding_audit` 用于发现标签/控件缓存地址不一致，不自动改地址。仅从已有合格选项列表复制写入绑定和值；不猜测真实 PLC 点表。
- 设计参考见仓库 `docs/HMI_B_STYLE.md`；暖白/石板蓝、小图标、宽动作按钮、紧凑 I/O、稳定导航、稀疏页留白。主题入口放设备功能/设置。它是可选设计参考，不覆盖用户偏好。
- 预览与原生资产共用坐标；预览不证明原生字体、叠放、命中区域或实机表现。透明资产、状态数和尺寸须核对，`font_check` 与 plan lint 预检字体。
- `js_object_set` 只改已有 JS 对象，通过官方属性页复制回读；Config/订阅需先配置。`rect` 在该接口为 `[x,y,width,height]`，其他布局为闭区间 `[left,top,right,bottom]`。先备份工作副本，不离线修改加密源码。工具预算 100000 UTF-8 字节，限定版型/语言/缩放；不声称通用固件极限。
- Canvas 2.5D 使用静态烘焙与独立运动层；Q 仅驱动估算行程，I 确认到位。通信过期、冲突与演示必须明确区分。方法见仓库 `docs/JS_CANVAS_GUIDE.md`，没有附带现场模型/逻辑。
- 原生捕获/编码路线仍使用 A/B/A 校准、计划、备份、哈希与读回。`native_build` 产生剪贴板对象包，不是完整工程；FK/TX 样式仅在已校准范围修改。
- UI 写入串行；核对工程完整路径、版本与目标页。`needs_review` 表示可能部分应用，检查日志后恢复，不盲目重放。不得自动运行旧项目脚本或猜最新临时目录。
- `compile` 使用官方完整字体编译，检查新产物、错误与注意。`simulator_tour` 提供逐步截图和变化比例；变化不是业务验收。只操作当前工程拥有的模拟器。
- `close_project` 会终止编辑器及子进程，可能丢失未保存编辑；默认拒绝，只有保存/核对并明确允许丢弃后设置 `discard_unsaved=true`。它不是交付前必需步骤。
- `deliver` 输出哈希清单与证据。生成、编译、离线运行、实体设备为不同证据，不承诺任意机型 FPS。无 PLC 在线控制和 HMI 下载工具。

跨机器重建环境，使用本机合法 EBPro/模板/字体。发布时排除实际工程、编译文件、点表、CAD、现场截图、账户路径和原始验证记录；只发布通用实现、合成示例与匿名方法。
