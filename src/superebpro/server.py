from typing import Any
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from . import core

mcp=FastMCP('superebpro',instructions='EasyBuilder Pro native offline engineering. Start with doctor and capabilities. Use explicit absolute paths. UI tools target an already-open project. Plan before apply; never replay a partial journal. No controller/download tools.',log_level='WARNING')
RO=ToolAnnotations(readOnlyHint=True,destructiveHint=False,openWorldHint=False)
WRITE=ToolAnnotations(readOnlyHint=False,destructiveHint=False,openWorldHint=False)
EDIT=ToolAnnotations(readOnlyHint=False,destructiveHint=True,openWorldHint=False)

@mcp.tool(annotations=RO)
def ebpro_doctor()->dict[str,Any]:
    """Check dependencies, bundled sample hashes and qualified EBPro executable; no UI access."""
    return core.doctor()
@mcp.tool(annotations=RO)
def ebpro_capabilities()->dict[str,Any]:
    """List supported codecs, historical validation, limitations and experimental routes."""
    return core.capabilities()
@mcp.tool(annotations=RO)
def ebpro_project_inspect(path:str)->dict[str,Any]:
    """Inspect editable project file identity/container header; does NOT decode the whole project."""
    return core.project_inspect(path)
@mcp.tool(annotations=WRITE)
def ebpro_workspace_create(source:str,destination:str)->dict[str,Any]:
    """Create a new isolated workspace with immutable-source convention and editable working copy."""
    return core.workspace_create(source,destination)
@mcp.tool(annotations=RO)
def ebpro_native_inspect(path:str)->dict[str,Any]:
    """Inspect captured native clipboard .bin object count, classes, subtypes, bounds and hashes."""
    return core.native_inspect(path)
@mcp.tool(annotations=RO)
def ebpro_native_compare(before:str,after:str)->dict[str,Any]:
    """Compare ordered object bodies conservatively; never infer equivalent actions from different bytes."""
    return core.native_compare(before,after)
@mcp.tool(annotations=WRITE)
def ebpro_native_build(spec_path:str,output:str)->dict[str,Any]:
    """Build native packets from a JSON batches specification in a fresh GDI-only worker. New output directory required."""
    return core.native_build(spec_path,output)
@mcp.tool(annotations=WRITE)
def ebpro_native_style(inventory:str,layout:str,output:str)->dict[str,Any]:
    """Keep all original controls; apply proven coordinate moves and calibrated FK/TX typography. Unknown fields preserved."""
    return core.native_style(inventory,layout,output)
@mcp.tool(annotations=WRITE)
def ebpro_native_learn_geometry(source:str,moved:str,restored:str,output:str,dx:int=1,dy:int=1)->dict[str,Any]:
    """Analyze independently captured A/B/A native moves; generate bounded coordinate proof, no UI mutation."""
    return core.native_learn_geometry(source,moved,restored,output,dx,dy)
@mcp.tool(annotations=WRITE)
def ebpro_native_relayout(inventory:str,layout:str,output:str)->dict[str,Any]:
    """Reposition original controls only through proven coordinate fields; emits native packet and invariant hashes."""
    return core.native_relayout(inventory,layout,output)
@mcp.tool(annotations=RO)
def ebpro_list_projects()->dict[str,Any]:
    """List running native EBPro windows; no project changes."""
    return dict(projects=core.worker('list_projects',{}))
@mcp.tool(annotations=WRITE)
def ebpro_activate_window(project:str,window:int)->dict[str,Any]:
    """Activate an existing open editor tab. Requires qualified EBPro and exact project path."""
    return core.worker('activate',dict(project=project,window=window),300)
@mcp.tool(annotations=WRITE)
def ebpro_capture_window(project:str,output:str,window:int)->dict[str,Any]:
    """Capture active editor page PNG/native objects. Changes selection/clipboard, not objects. New output directory."""
    return core.worker('capture',dict(project=project,output=output,window=window),300)
@mcp.tool(annotations=WRITE)
def ebpro_plan_apply(project:str,build_dir:str,output:str,window:int,mode:str='append')->dict[str,Any]:
    """Prepare a hash-bound append/replace plan, project backup and page backup. No object edits. Review before apply."""
    return core.worker('plan_apply',dict(project=project,build_dir=build_dir,output=output,window=window,mode=mode),300)
@mcp.tool(annotations=EDIT)
def ebpro_apply(plan_path:str)->dict[str,Any]:
    """Execute a previously reviewed plan; check source hashes, align, read back exact bodies and save. Stops on partial failure."""
    return core.worker('apply',dict(plan_path=plan_path),600)
@mcp.tool(annotations=WRITE)
def ebpro_compile(project:str,output:str,auto_open:bool=False)->dict[str,Any]:
    """Compile through the official local EBPro, rebuilding fonts; require fresh output and zero errors. auto_open opens the exact project first."""
    return core.worker('compile_project',dict(project=project,output=output,auto_open=auto_open),900)
@mcp.tool(annotations=WRITE)
def ebpro_simulate(project:str)->dict[str,Any]:
    """Request offline simulation through the bound EBPro; no online simulation or download."""
    return core.worker('simulate',dict(project=project),300)
@mcp.tool(annotations=WRITE)
def ebpro_simulator_capture(project:str,output:str,x:int|None=None,y:int|None=None)->dict[str,Any]:
    """Capture the unique Pro-owned offline cMT viewer; optionally click a client coordinate first."""
    return core.worker('simulator_capture',dict(project=project,output=output,x=x,y=y),300)
@mcp.tool(annotations=WRITE)
def ebpro_deliver(project:str,evidence_dir:str,output:str)->dict[str,Any]:
    """Copy project, optional compiled file and evidence into a new delivery folder with SHA256 manifest."""
    return core.deliver(project,evidence_dir,output)

@mcp.tool(annotations=RO)
def ebpro_direct_inspect(path:str)->dict[str,Any]:
    """Decrypt in memory, prove exact container roundtrip and probe full parser compatibility. No file mutation."""
    return core.worker('direct_inspect',dict(path=path),300)
@mcp.tool(annotations=WRITE)
def ebpro_direct_roundtrip(path:str,output:str)->dict[str,Any]:
    """Decrypt and repack an editable project to a new file; requires byte-exact roundtrip. No object rewriting."""
    return core.worker('direct_roundtrip',dict(path=path,output=output),300)
@mcp.tool(annotations=WRITE)
def ebpro_direct_plan_color(project:str,native_packet:str,object_index:int,fill:str,border:str,output:str)->dict[str,Any]:
    """Plan direct color editing of a unique captured static rectangle. Strict 6.10.02.284 profile; no object edits yet."""
    return core.worker('direct_plan_color',dict(project=project,native_packet=native_packet,object_index=object_index,fill=fill,border=border,output=output),300)
@mcp.tool(annotations=WRITE)
def ebpro_direct_apply_color(plan_path:str,output:str)->dict[str,Any]:
    """Apply a recomputed color-only plan to a NEW project file; preserve all other plaintext bytes, then compile separately."""
    return core.worker('direct_apply_color',dict(plan_path=plan_path,output=output),300)

@mcp.tool(annotations=WRITE)
def ebpro_project_generate(spec_path:str,template:str,output:str)->dict[str,Any]:
    """Generate a complete native project offline from an explicit lossless official template and strict JSON spec. New output only; compile and simulate separately."""
    return core.worker('project_generate',dict(spec_path=spec_path,template=template,output=output),300)
@mcp.tool(annotations=WRITE)
def ebpro_project_edit(project:str,spec_path:str,output:str)->dict[str,Any]:
    """Edit a losslessly parsed project offline: explicit page replacement/append, new pages, supported object changes and subsystem additions. Preserve untouched pages; new output only."""
    return core.worker('project_edit',dict(project=project,spec_path=spec_path,output=output),300)

@mcp.tool(annotations=RO)
def ebpro_project_scan(project:str,window:int|None=None)->dict[str,Any]:
    """Losslessly parse a complete project and list page/object indices, editable fields, addresses and subsystem summary. Optional page filter; opaque data remains protected."""
    return core.worker('project_scan',dict(project=project,window=window),300)

@mcp.tool(annotations=WRITE)
def ebpro_project_restyle_plan(project:str,spec_path:str,output:str)->dict[str,Any]:
    """Plan existing business-page visual composition; retain every functional object and prove all nonvisual bytes unchanged. No project output.
    Schema v2 adds units=px, page base_window, window_attrs, style.skin (flat/dot/toggle/images), and new items overlay / bound (tag or slot_from) / clock; lint errors (e.g. variable fonts) block the plan."""
    return core.worker('project_restyle_plan',dict(project=project,spec_path=spec_path,output=output),300)

@mcp.tool(annotations=WRITE)
def ebpro_project_restyle_apply(plan_path:str,output:str)->dict[str,Any]:
    """Recompute a reviewed appearance-only plan and write a new project. Original controls, actions, permissions and unknown fields retained."""
    return core.worker('project_restyle_apply',dict(plan_path=plan_path,output=output),300)

@mcp.tool(annotations=RO)
def ebpro_font_check(fonts:list[str])->dict[str,Any]:
    """Preflight font names before compile: flags variable fonts (official compile fails, e.g. Bahnschrift) and missing fonts."""
    from . import ebpro_lint
    return dict(findings=ebpro_lint.font_check(fonts))

@mcp.tool(annotations=RO)
def ebpro_tag_lookup(project:str,pattern:str,limit:int=200)->dict[str,Any]:
    """Search the project's HMI tag library (regex) and show the address slot a new bound object would get (derived from existing objects)."""
    return core.worker('tag_lookup',dict(project=project,pattern=pattern,limit=limit),300)

@mcp.tool(annotations=RO)
def ebpro_binding_audit(project:str,limit:int=500)->dict[str,Any]:
    """List objects whose stored PLC address differs from the tag library entry (copied-page drift) or whose tag is missing."""
    return core.worker('binding_audit',dict(project=project,limit=limit),300)

@mcp.tool(annotations=WRITE)
def ebpro_layout_build(layout_path:str,project:str,output:str)->dict[str,Any]:
    """Build review mockups, background images, html-state skins and a restyle v2 spec from one layout JSON (see layout.py docstring). New output dir; no project change."""
    return core.worker('layout_build',dict(layout_path=layout_path,project=project,output=output),900)

@mcp.tool(annotations=WRITE)
def ebpro_open_project(project:str,timeout:int=180)->dict[str,Any]:
    """Open the exact project in the qualified EBPro if not already open; verifies the open path."""
    return core.worker('open_project',dict(project=project,timeout=timeout),timeout+120)

@mcp.tool(annotations=EDIT)
def ebpro_close_project(project:str,discard_unsaved:bool=False)->dict[str,Any]:
    """Terminate the exact project's editor and children only with explicit discard_unsaved=True. Save/verify first; unsaved UI edits will be lost."""
    return core.worker('close_project',dict(project=project,discard_unsaved=discard_unsaved),120)

@mcp.tool(annotations=WRITE)
def ebpro_simulator_tour(project:str,output:str,steps:list[dict],start:bool=True,stop:bool=False)->dict[str,Any]:
    """Offline simulator walk: steps [{name, click:[x,y]|null, expect_change}]; captures each step, flags clicks that changed nothing, writes contact-sheet.png."""
    return core.worker('simulator_tour',dict(project=project,output=output,steps=steps,start=start,stop=stop),300+30*len(steps))

@mcp.tool(annotations=EDIT)
def ebpro_js_object_set(project:str,window:int,at:list[int],source_path:str,rect:list[int]|None=None,save:bool=True)->dict[str,Any]:
    """Replace the JavaScript source (and optionally x,y,width,height) of an existing JS object through EBPro's own dialog, then save.
    The window must be open in the editor; 'at' is a logical canvas point inside the object. EBPro stores JS source encrypted, so this is the only write route."""
    return core.worker('js_object_set',dict(project=project,window=window,at=at,source_path=source_path,rect=rect,save=save),600)

def main():mcp.run(transport='stdio')
if __name__=='__main__':main()
