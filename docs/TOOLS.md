# 工具索引

v0.4.0，共 36 个工具。下列签名与说明提取自公开版本 `server.py`。CLI `tools` 和 MCP `list_tools` 可获取当前注册及 JSON schema。

所有文件参数使用绝对路径。操作类别和使用顺序见 [工作流](WORKFLOW_V2.md)。

## `ebpro_doctor`

```python
ebpro_doctor()
```

Check dependencies, bundled sample hashes and qualified EBPro executable; no UI access.

## `ebpro_capabilities`

```python
ebpro_capabilities()
```

List supported codecs, historical validation, limitations and experimental routes.

## `ebpro_project_inspect`

```python
ebpro_project_inspect(path: str)
```

Inspect editable project file identity/container header; does NOT decode the whole project.

## `ebpro_workspace_create`

```python
ebpro_workspace_create(source: str, destination: str)
```

Create a new isolated workspace with immutable-source convention and editable working copy.

## `ebpro_native_inspect`

```python
ebpro_native_inspect(path: str)
```

Inspect captured native clipboard .bin object count, classes, subtypes, bounds and hashes.

## `ebpro_native_compare`

```python
ebpro_native_compare(before: str, after: str)
```

Compare ordered object bodies conservatively; never infer equivalent actions from different bytes.

## `ebpro_native_build`

```python
ebpro_native_build(spec_path: str, output: str)
```

Build native packets from a JSON batches specification in a fresh GDI-only worker. New output directory required.

## `ebpro_native_style`

```python
ebpro_native_style(inventory: str, layout: str, output: str)
```

Keep all original controls; apply proven coordinate moves and calibrated FK/TX typography. Unknown fields preserved.

## `ebpro_native_learn_geometry`

```python
ebpro_native_learn_geometry(source: str, moved: str, restored: str, output: str, dx: int=1, dy: int=1)
```

Analyze independently captured A/B/A native moves; generate bounded coordinate proof, no UI mutation.

## `ebpro_native_relayout`

```python
ebpro_native_relayout(inventory: str, layout: str, output: str)
```

Reposition original controls only through proven coordinate fields; emits native packet and invariant hashes.

## `ebpro_list_projects`

```python
ebpro_list_projects()
```

List running native EBPro windows; no project changes.

## `ebpro_activate_window`

```python
ebpro_activate_window(project: str, window: int)
```

Activate an existing open editor tab. Requires qualified EBPro and exact project path.

## `ebpro_capture_window`

```python
ebpro_capture_window(project: str, output: str, window: int)
```

Capture active editor page PNG/native objects. Changes selection/clipboard, not objects. New output directory.

## `ebpro_plan_apply`

```python
ebpro_plan_apply(project: str, build_dir: str, output: str, window: int, mode: str='append')
```

Prepare a hash-bound append/replace plan, project backup and page backup. No object edits. Review before apply.

## `ebpro_apply`

```python
ebpro_apply(plan_path: str)
```

Execute a previously reviewed plan; check source hashes, align, read back exact bodies and save. Stops on partial failure.

## `ebpro_compile`

```python
ebpro_compile(project: str, output: str, auto_open: bool=False)
```

Compile through the official local EBPro, rebuilding fonts; require fresh output and zero errors. auto_open opens the exact project first.

## `ebpro_simulate`

```python
ebpro_simulate(project: str)
```

Request offline simulation through the bound EBPro; no online simulation or download.

## `ebpro_simulator_capture`

```python
ebpro_simulator_capture(project: str, output: str, x: int | None=None, y: int | None=None)
```

Capture the unique Pro-owned offline cMT viewer; optionally click a client coordinate first.

## `ebpro_deliver`

```python
ebpro_deliver(project: str, evidence_dir: str, output: str)
```

Copy project, optional compiled file and evidence into a new delivery folder with SHA256 manifest.

## `ebpro_direct_inspect`

```python
ebpro_direct_inspect(path: str)
```

Decrypt in memory, prove exact container roundtrip and probe full parser compatibility. No file mutation.

## `ebpro_direct_roundtrip`

```python
ebpro_direct_roundtrip(path: str, output: str)
```

Decrypt and repack an editable project to a new file; requires byte-exact roundtrip. No object rewriting.

## `ebpro_direct_plan_color`

```python
ebpro_direct_plan_color(project: str, native_packet: str, object_index: int, fill: str, border: str, output: str)
```

Plan direct color editing of a unique captured static rectangle. Strict 6.10.02.284 profile; no object edits yet.

## `ebpro_direct_apply_color`

```python
ebpro_direct_apply_color(plan_path: str, output: str)
```

Apply a recomputed color-only plan to a NEW project file; preserve all other plaintext bytes, then compile separately.

## `ebpro_project_generate`

```python
ebpro_project_generate(spec_path: str, template: str, output: str)
```

Generate a complete native project offline from an explicit lossless official template and strict JSON spec. New output only; compile and simulate separately.

## `ebpro_project_edit`

```python
ebpro_project_edit(project: str, spec_path: str, output: str)
```

Edit a losslessly parsed project offline: explicit page replacement/append, new pages, supported object changes and subsystem additions. Preserve untouched pages; new output only.

## `ebpro_project_scan`

```python
ebpro_project_scan(project: str, window: int | None=None)
```

Losslessly parse a complete project and list page/object indices, editable fields, addresses and subsystem summary. Optional page filter; opaque data remains protected.

## `ebpro_project_restyle_plan`

```python
ebpro_project_restyle_plan(project: str, spec_path: str, output: str)
```

Plan existing business-page visual composition; retain every functional object and prove all nonvisual bytes unchanged. No project output.
Schema v2 adds units=px, page base_window, window_attrs, style.skin (flat/dot/toggle/images), and new items overlay / bound (tag or slot_from) / clock; lint errors (e.g. variable fonts) block the plan.

## `ebpro_project_restyle_apply`

```python
ebpro_project_restyle_apply(plan_path: str, output: str)
```

Recompute a reviewed appearance-only plan and write a new project. Original controls, actions, permissions and unknown fields retained.

## `ebpro_font_check`

```python
ebpro_font_check(fonts: list[str])
```

Preflight font names before compile: flags variable fonts (official compile fails, e.g. Bahnschrift) and missing fonts.

## `ebpro_tag_lookup`

```python
ebpro_tag_lookup(project: str, pattern: str, limit: int=200)
```

Search the project's HMI tag library (regex) and show the address slot a new bound object would get (derived from existing objects).

## `ebpro_binding_audit`

```python
ebpro_binding_audit(project: str, limit: int=500)
```

List objects whose stored PLC address differs from the tag library entry (copied-page drift) or whose tag is missing.

## `ebpro_layout_build`

```python
ebpro_layout_build(layout_path: str, project: str, output: str)
```

Build review mockups, background images, html-state skins and a restyle v2 spec from one layout JSON (see layout.py docstring). New output dir; no project change.

## `ebpro_open_project`

```python
ebpro_open_project(project: str, timeout: int=180)
```

Open the exact project in the qualified EBPro if not already open; verifies the open path.

## `ebpro_close_project`

```python
ebpro_close_project(project: str, discard_unsaved: bool=False)
```

Terminate the exact project's editor and children only with explicit discard_unsaved=True. Save/verify first; unsaved UI edits will be lost.

## `ebpro_simulator_tour`

```python
ebpro_simulator_tour(project: str, output: str, steps: list[dict], start: bool=True, stop: bool=False)
```

Offline simulator walk: steps [{name, click:[x,y]|null, expect_change}]; captures each step, flags clicks that changed nothing, writes contact-sheet.png.

## `ebpro_js_object_set`

```python
ebpro_js_object_set(project: str, window: int, at: list[int], source_path: str, rect: list[int] | None=None, save: bool=True)
```

Replace the JavaScript source (and optionally x,y,width,height) of an existing JS object through EBPro's own dialog, then save.
The window must be open in the editor; 'at' is a logical canvas point inside the object. EBPro stores JS source encrypted, so this is the only write route.
