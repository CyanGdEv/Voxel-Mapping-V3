"""Export/fully check three local track views beside an immutable world copy.

Run in the isolated Bedrock runtime. Reuses the atlas exporter and native
verifier; no alternate Bedrock writer or production repair exemption.
"""
import argparse
import json
from pathlib import Path

from tools.export_raw_preview import export,sha
from tools.verify_raw_preview import verify
from voxel_mapper.bedrock_patch import extract_archive,snapshot


def export_comparison(preview,baseline,output,work,report):
    if any(p.exists() for p in [output,work,report]):raise ValueError('Fresh output, work and report paths required')
    work.mkdir(parents=True)
    previous=baseline;stages=[]
    modes=['confirmed','predictions','reconstruction']
    for mode in modes:
        packed=preview/mode
        target=output if mode==modes[-1] else work/(mode+'.mcworld')
        stages.append(export(packed,previous,target,work/(mode+'-native'),work/(mode+'-export.json'),
            layout=json.loads((packed/'layout.json').read_text()),allow_model_preview=mode!='confirmed'))
        previous=target
    # Audit all three views in the *final* deliverable, binding the view's
    # payload to the final archive receipt, not to its intermediate stage.
    checked=work/'reconstruction-native-export-check';checks=[]
    for mode,stage in zip(modes,stages):
        view_report=dict(stage,output_sha256=sha(output),output_bytes=output.stat().st_size)
        view_report['verification_scope']='This view in final three-view archive; creation-stage baseline counts remain stage-specific.'
        receipt=work/(mode+'-final-input.json');receipt.write_text(json.dumps(view_report,indent=2)+'\n')
        checks.append(verify(preview/mode,checked,receipt))
    extract_archive(baseline,work/'baseline-check')
    original=snapshot(work/'baseline-check');final=snapshot(checked)
    if any(final.get(k)!=v for k,v in original.items()):raise ValueError('An uploaded-world record changed')
    result={'schema':'native-track-comparison-v1','baseline_sha256':sha(baseline),
        'output_sha256':sha(output),'output_bytes':output.stat().st_size,
        'original_records_preserved':len(original),'original_records_changed':0,
        'added_native_records':len(final)-len(original),'added_chunks':sum(s['added_chunks'] for s in stages),
        'surface_cells_checked':sum(c['all_surface_cells_checked'] for c in checks),
        'display_point_voxels_checked':sum(c['all_display_point_voxels_checked'] for c in checks),
        'native_heightmap_columns_checked':sum(c['native_heightmap_columns_checked'] for c in checks),
        'new_nonair_blocks':sum(c['new_nonair_blocks'] for c in checks),
        'stage_exports':stages,'final_native_checks':checks,'model_inference':True,
        'production_repair':False,'minecraft_client_tested':False}
    report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['stage_exports','final_native_checks']},indent=2))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['preview','baseline','output','work','report']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();export_comparison(a.preview,a.baseline,a.output,a.work,a.report)
