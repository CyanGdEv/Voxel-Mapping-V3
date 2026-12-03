"""Record explicit human card labels at source sample points, not whole polygons."""
import json
from voxel_mapper.public_evidence import sha

def record(contact,report,output,card_ids,*,appearance='brick'):
    data=json.loads(contact.read_text());ids=list(card_ids)
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate card IDs')
    byid={r['card_id']:r for r in data['cards']}
    if any(i not in byid for i in ids):raise ValueError('Unknown card ID')
    result={'schema':'user-reviewed-material-samples-v1','source_contact_sha256':sha(contact),'sampling_report_sha256':sha(report),'review_source':'explicit user card correction','scope':'Explicitly reviewed source sample points only; no automatic patch/polygon expansion','reviews':[],'world_blocks_changed':0,'model_retrained':False}
    for i in sorted(ids):
        r=byid[i];result['reviews'].append({**r,'reviewed_appearance':appearance,'reviewer':'user','accepted_training_label':True,'review_scope':'source sample point; colour variant unspecified','original_proposal_class':r['candidate_class']})
    output.write_text(json.dumps(result,indent=2));return result
