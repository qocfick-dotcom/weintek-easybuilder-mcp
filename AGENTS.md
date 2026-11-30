# SuperEBPro 开发约定

- 核心、CLI、MCP 共享实现，不创建第二套旁路业务逻辑。
- `vendor/manifest.json` 记录样本和适配代码哈希；变更样本需要明确来源和重新验证。
- 所有 UI/字体操作通过 worker 子进程隔离；同一 EBPro PID 写入串行。
- 不自动运行历史项目脚本，不引入固定工作区路径、PID、HWND或最新目录猜测。
- 测试使用隔离工作副本。现场原工程、PLC和HMI下载不属于本工具开发任务。
- MCP stdout 仅协议；诊断到 stderr。异常不吞掉，不以空对象代替失败。
- UI验证后在 validation 写明版本、对象、编译/模拟范围及未验证事项。
