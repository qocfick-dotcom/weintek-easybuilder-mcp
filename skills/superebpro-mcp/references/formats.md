# v0.4 格式与限制

## 完整工程 JSON

新增 `ebpro_project_generate(spec_path,template,output)`、`ebpro_project_edit(project,spec_path,output)`、`ebpro_project_scan(project,window=None)`。所有路径为绝对路径，output 是不存在的同扩展名工程文件。模板由本机官方安装提供，例 `C:/EBpro/project/template_1024x600.cmtp`；不是工具内嵌的客户工程。

```json
{
  "schema":"superebpro.project.v1",
  "project_title":"Offline Demo",
  "startup_window":10,
  "pages":[{
    "id":10,"title":"Home","background":"#EFF3F7","mode":"replace",
    "objects":[
      {"id":"title","type":"text","rect":[30,20,600,70],"text":"离线工程","font_size":24},
      {"id":"value","type":"numeric_display","rect":[40,120,220,180],"address":"LW1000","data_format":6}
    ]
  }]
}
```

最多40个业务页，页号10..49，每页最多500个控件；系统页及所有未修改窗口必须保持结构一致。generate 要求页面 `mode="replace"`；edit 可 replace 或 append，必须明确选择。同页不能同时重建页面与通过 changes 修改对象。`rect=[left,top,right,bottom]` 必须在模板画布内，颜色为 `#RRGGBB`，文字为1..120字符单行BMP文本。完整示例见 `examples/offline_project.json`、编辑示例见 `examples/offline_edit.json`。

| type | 主要字段 | 限制 |
|---|---|---|
| rectangle | rect,fill_color,border_color,filled,line_width,corner_radius | 静态形状 |
| text | rect,text,font_name,font_size,text_color,bg_color,align,bold | 需本机字体；字号8..72 |
| numeric_display | rect,address,data_format,int_digits,frac_digits,font_size | 格式6/7/8/9/10；不支持leading_zero=true |
| numeric_input | 同显示，另low_limit,high_limit | 上下限必须有序 |
| word_set | rect,address,value,label,bg_color,font_size | 常数写入 |
| bit_switch | rect,address,style,off_text,on_text,off_color,on_color | 仅style=4翻转 |
| bit_lamp | rect,address,off_text,on_text,off_color,on_color | 位显示 |
| navigation | rect,target_window,label,bg_color,font_size | 目标10..49且必须存在 |
| alarm_display | rect,bg_color,header_bg_color,text_color,grid_color,message_chars | 官方492 profile；message_chars为1..255默认50；固定日期/时间/讯息三列、微软雅黑13号 |

`examples/offline_project_with_alarms.json` 包含4页（10/11/12/13）、9类控件。`alarm_display` 只能使用匹配的官方492工作副本；本机官方原始1024×600模板为433归档，先复制并用官方编辑器保存升级492，不能只改文件版本号。前8类基础控件已验证可用433模板。AL基于官方原生样本与哈希，未知前缀拒绝；该对象标为opaque，不支持通过 changes 改其内部字段，应修改规范后重新生成对应页面。

控件地址：本地 `LW1000` / `LB1000`（不带连字符）；外部必须先声明端口，并使用受限格式，如 `PLC:4x-1`、`S7:MW-100`、`S7:M-10.0`。仅支持 Modbus TCP/S7-1200/1500，拒绝未声明设备、读写类型不匹配、向输入寄存器写入、符号地址及不支持语法。外部变量序列化通过不等于设备通信通过。

`changes` 使用 scan 返回的页面对象索引：例如 `{"window":10,"index":1,"rect":[40,100,650,160],"text":"新标题"}`。可改字段为 rect、text、font_size、font_name、text_color、fill_color、border_color、read_address、write_address，但还须通过对象类型、状态及地址绑定检查。不透明对象禁止修改；窗口背景通过 pages.background 设置。

## 完整工程子系统

可选顶层 `subsystems` 是下列列表的集合，只追加，重复名称/宏ID与已有项目冲突会拒绝。所有未列字段拒绝；子系统中的地址当前限本地 `LW` / `LB`。通信端口声明不产生在线连接。

| 列表 | 项目字段 | 当前范围 |
|---|---|---|
| ports | name,driver,ip,port,station | driver为modbus_tcp或siemens_s7_1200_1500；IPv4 |
| tags | name,address,comment | 本地变量标签 |
| labels | name,texts,description | texts为语言1的1..32状态文字 |
| alarms | kind,address,message,ack_address,trigger_on,threshold,condition | bit/word；word条件lt/gt/eq/ne/le/ge；不混用位/字选项 |
| datalogs | name,address,interval_sec或trigger_address,channels | channels包含name/type；uint16/int16/uint32/int32/float32 |
| recipes | name,columns,records | 数值列uint16/int16/uint32/float32；每条记录必须包含全部列 |
| macros | name,code,id,periodic,period_ms,run_on_init | 原始宏源码仍须官方编译验证 |

报警配置与报警显示控件是不同能力。AL初次失败来自消息字符数为0；经官方设置50并捕获确认后，第9类接口已通过完整字体编译0错误/1条Arial字体注意，以及离线模拟中LB110报警触发显示、复位清除。官方保存后的采样通道版本2当前只支持已实测的492归档、flags32、单通道扩展头；未知扩展明确拒绝。S7树只解析边界并保留全部字节，不开放修改符号树内部字段。采样持久化、配方操作、现场通信尚未验收。

所有输入必须先通过完整解析及明文无损往返。输出生成后再次解析、核对对象/窗口/子系统，并记录 `.build.json`；`compiled` 与 `runtime_verified` 默认false，不能仅凭生成成功改成true。完整工程应完成官方打开、编译、模拟、官方保存后再解析这一验证流程。

## 原生剪贴板 JSON

构建规范是 JSON：`{"canvas":[1024,600],"batches":[{"type":"text","items":[...]}]}`。每批输出独立对象包，顺序即叠放顺序。

| type | items 主要字段 | 限制 |
|---|---|---|
| rectangle | id,bbox,fill,border | bbox=[left,top,right,bottom] 闭区间；颜色 #RRGGBB |
| text | text,font_name,pro_size,x,y,color | 1–120 单行 BMP 字符；优先 微软雅黑/微软雅黑 Bold |
| numeric | address,pro_size,x,y,color | 四位 LW 地址，不写 LW- 前缀；字号14/20；颜色 #213344/#315F8A；80×40 |
| input | address,x,y | 采样数字输入模板；原数据格式、限制和字体保持 |
| step | address,x,y | 采样工步模板 |
| cycle | address,x,y | 采样 Float32 节拍模板 |
| button | address,x,y,width,height,text,value | 原生常数写按钮；采样字体组合；不是任意复合动作 |
| functionkey | x,y,width,height,text,target,previous,on_release | target 仅10/12/13；previous 可返回；默认释放触发 |

几何清单来自 `native_learn_geometry`；layout 是 `{"canvas":[1024,600],"objects":[{"id":"FK_0","x":40,"y":500}]}`。relayout 可显式选取对象，sidecar 会列出遗漏ID；保留旧工程全部功能时必须核对遗漏列表为空。

style 要求 objects 包含全部原控件，另加 `"styles":{"FK_0":{"font":"微软雅黑","size":14,"color":"#23343A"}}`。仅 FK/TX 可调整字体/颜色；FK 会清除旧图片引用，需要在其下提供设计好的背景；动作、权限与两状态文字保留。TX 默认严格检查换行尺寸。

`native_compare` 是保守比较，差异不自动等于业务变化，但也不会宽泛忽略未知字节。原生重序列化引起的差异应另取证；不能把简单“对象数量相同”当作绑定未变。

应用前先 `plan_apply(project,build_dir,output,window,mode)`，随后 `apply(plan_path)`；计划绑定工程文件、当前页捕获和所有包的 SHA256。当前画布需与 window 一致，已有模态窗口会阻止执行。

## 直接工程文件编辑

1. `direct_inspect(path)`：验证解密、重封装逐字节一致；尝试完整解析并返回支持情况。解析失败不会授权整工程重写。
2. `direct_roundtrip(path,output)`：生成与源文件完全一致的独立工程，output 必须不存在。
3. `direct_plan_color(project,native_packet,object_index,fill,border,output)`：native_packet 是官方原生捕获 `.bin`，object_index 从0起；fill/border 为 `#RRGGBB`；output 是不存在的计划 JSON。
4. `direct_apply_color(plan_path,output)`：重新验证源/捕获/计划，生成新 `.cmtp/.emtp` 和审计 JSON。不会自动编译或声称运行验证通过。

仅支持 6.10.02.284、容器492/492、190字节静态 CDrawObject 矩形；复制序号字段（1..4）可不同，其余完整对象必须唯一匹配，并通过独立编解码字节一致校验。要求 MFC 类引用边界；不解码完整类注册表。拒绝动态数据块、多状态和有歧义匹配。仅允许正文48..50与52..54这6个RGB字节变化，保留高位字节及所有其他工程明文。此6字节颜色接口不包含修改绑定、动作、窗口、新增对象或任意布局；完整工程支持范围见上面的 project_generate/edit。

第三方后端来源：[ebpro-hmi-toolkit v1.0.0](https://github.com/taozhejun/ebpro-hmi-toolkit/releases/tag/v1.0.0)，依赖版本和下载 SHA256 固定在 pyproject.toml。仅安装到 Python 环境；未将第三方代码并入本工具 vendor。

## restyle v2 / layout / JS

`superebpro.restyle.v2` 使用源工程 SHA256、pages 与逐项 native/widget/image/overlay/bound/clock 清单。原生 style 只允许合格外观字段；skin 支持 flat/dot/toggle/images。`units="px"` 表示字号设计像素，默认 pt。新绑定使用已核对 tag 或 slot_from；新增选项写按钮只继承原选项列表合法值。输出计划后重算再应用到新文件。

`superebpro.layout.v1` 在电脑端渲染 CSS/HTML，输出 PNG 与 restyle v2 规范；mockup_only 仅生成预览。示例在仓库 examples/b_style_mockup.json。完整用法见仓库 docs/WORKFLOW_V2.md 与 src/superebpro/layout.py。

`native_display` 只复制已解析的 22/30/32 类型，参数 source_window/source_index/rect 及有限字体颜色；不更改地址或格式。基础 word_set/bit_switch/bit_lamp/navigation 可用 skin="flat"、corner_radius、border_color。

JS 源码接口参数为 project、window、at、source_path、可选 rect/save。JS 的 rect 为 [x,y,width,height]，与上述闭区间矩形不同；源码需通过官方对话框回读，不能离线改密文，Config 订阅需预先建立。详见仓库 docs/JS_CANVAS_GUIDE.md。
