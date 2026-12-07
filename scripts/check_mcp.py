"""Real stdio initialize/list/call/error-path qualification; no UI mutation."""
import asyncio,json,sys,tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    root=Path(__file__).resolve().parents[1]
    async with stdio_client(StdioServerParameters(command=sys.executable,args=['-m','superebpro.server'],env={'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(root/'src')})) as (r,w):
        async with ClientSession(r,w) as session:
            init=await session.initialize();listing=await session.list_tools();names=[t.name for t in listing.tools]
            assert len(names)==36 and len(names)==len(set(names))
            doctor=await session.call_tool('ebpro_doctor',{});assert not doctor.isError
            result=doctor.structuredContent;assert result['vendor_integrity_errors']==[]
            with tempfile.TemporaryDirectory(prefix='superebpro-mcp-test-') as d:
                build=await session.call_tool('ebpro_native_build',dict(spec_path=str(root/'examples/native_page.json'),output=str(Path(d)/'build')))
                assert not build.isError,build
                packet=Path(d)/'build/001_text.bin'
                inspect=await session.call_tool('ebpro_native_inspect',dict(path=str(packet)));assert not inspect.isError
                assert inspect.structuredContent['count']==1
                failed=await session.call_tool('ebpro_native_inspect',dict(path='relative.bin'));assert failed.isError
                direct_checked=False
                if result['direct_backend']['ready']:
                    from emtp_toolkit.crypto import pack_emtp,unpack_emtp
                    from superebpro import core
                    sample=core.VENDOR/'pro_native_overview_20261126/samples/rect_border_neutral_03.bin'
                    body=core.load_native().split(sample.read_bytes())['records'][0]['body']
                    project=Path(d)/'fixture.cmtp'
                    project.write_bytes(pack_emtp(b'fixture'+b'\x01\x80'+body+b'opaque',format_code=492,format2=492,version='6.10.02.284'))
                    checked=await session.call_tool('ebpro_direct_inspect',dict(path=str(project)))
                    assert not checked.isError and checked.structuredContent['container_roundtrip_exact']
                    copied=await session.call_tool('ebpro_direct_roundtrip',dict(path=str(project),output=str(Path(d)/'copy.cmtp')))
                    assert not copied.isError and (Path(d)/'copy.cmtp').read_bytes()==project.read_bytes()
                    planned=await session.call_tool('ebpro_direct_plan_color',dict(project=str(project),native_packet=str(sample),object_index=0,fill='#123456',border='#234567',output=str(Path(d)/'plan.json')))
                    assert not planned.isError,planned
                    applied=await session.call_tool('ebpro_direct_apply_color',dict(plan_path=str(Path(d)/'plan.json'),output=str(Path(d)/'edited.cmtp')))
                    assert not applied.isError and applied.structuredContent['other_plaintext_bytes_exact']
                    direct_checked=True
                    from emtp_toolkit import EmtpDocument
                    blank=Path(d)/'blank.emtp';blank.write_bytes(EmtpDocument.new_blank().save())
                    spec=Path(d)/'project.json';core.write(spec,dict(schema='superebpro.project.v1',pages=[dict(id=10,title='MCP Test',mode='replace',objects=[dict(id='title',type='text',rect=[10,10,300,80],text='Generated')])]))
                    generated=await session.call_tool('ebpro_project_generate',dict(spec_path=str(spec),template=str(blank),output=str(Path(d)/'generated.emtp')))
                    assert not generated.isError,generated
                    core.write(spec,dict(schema='superebpro.project.v1',changes=[dict(window=10,index=1,text='Edited')]))
                    edited=await session.call_tool('ebpro_project_edit',dict(project=str(Path(d)/'generated.emtp'),spec_path=str(spec),output=str(Path(d)/'edited-project.emtp')))
                    assert not edited.isError,edited
                    assert EmtpDocument.load(Path(d)/'edited-project.emtp').get_window(10).all_objects[1].text=='Edited'
                    scanned=await session.call_tool('ebpro_project_scan',dict(project=str(Path(d)/'edited-project.emtp'),window=10))
                    assert not scanned.isError,scanned
                    source=Path(d)/'edited-project.emtp'
                    restyle_spec=Path(d)/'restyle.json'
                    core.write(restyle_spec,dict(schema='superebpro.restyle.v2',source_sha256=core.sha(source.read_bytes()),
                        pages=[dict(window=10,items=[dict(native=0),dict(native=1,style=dict(text_color='#465D76'))])]))
                    planned=await session.call_tool('ebpro_project_restyle_plan',dict(project=str(source),spec_path=str(restyle_spec),output=str(Path(d)/'restyle-plan.json')))
                    assert not planned.isError,planned
                    restyled=await session.call_tool('ebpro_project_restyle_apply',dict(plan_path=str(Path(d)/'restyle-plan.json'),output=str(Path(d)/'restyled.emtp')))
                    assert not restyled.isError and restyled.structuredContent['all_retained_functional_bytes_exact'],restyled
                    for tool,args in [('ebpro_font_check',dict(fonts=['Arial'])),
                                      ('ebpro_tag_lookup',dict(project=str(source),pattern='.*')),
                                      ('ebpro_binding_audit',dict(project=str(source)))]:
                        checked=await session.call_tool(tool,args);assert not checked.isError,checked
            report=dict(server=init.serverInfo.model_dump(),protocol=init.protocolVersion,tools=names,
                initialize=True,list_tools=True,doctor=True,build=True,inspect=True,error_path=True,direct_four_tools=direct_checked,project_generate_edit_scan=direct_checked,
                restyle_plan_apply=direct_checked,font_tag_binding_calls=direct_checked,ui_mutated=False)
            out=root/'validation';out.mkdir(exist_ok=True)
            (out/'mcp_protocol.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            (out/'tool_schemas.json').write_text(json.dumps([t.model_dump() for t in listing.tools],ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())
