"""Read an authenticated prior private world bundle without generic ZIP extraction."""
import io,json,zipfile
from pathlib import Path
from tools.os_export_crypto import decrypt,MAX_BYTES
from voxel_mapper.public_evidence import sha

def unpack_prior(bundle,dest,password,park):
    if bundle.stat().st_size>MAX_BYTES+49:raise ValueError("Prior encrypted bundle too large")
    world_name=park+"-os.mcworld";report_name="private-export-report.json"
    allowed={world_name,report_name,"construction-guides.npz","construction-guides.json"}
    with zipfile.ZipFile(io.BytesIO(decrypt(bundle.read_bytes(),password))) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or not {world_name,report_name}<=set(names)<=allowed or sum(i.file_size for i in infos)>MAX_BYTES:
            raise ValueError("Invalid prior bundle inventory")
        report=json.loads(z.read(report_name))
        if report.get("archive_roundtrip_passed") is not True or report.get("incremental_chunks",{}).get("full_readback_retained") is not True:
            raise ValueError("Prior full verification required")
        dest.mkdir(mode=0o700,parents=True,exist_ok=False)
        world=dest/world_name;receipt=dest/report_name
        world.write_bytes(z.read(world_name));receipt.write_bytes(z.read(report_name))
        world.chmod(0o600);receipt.chmod(0o600)
        if sha(world)!=report.get("output_sha256"):raise ValueError("Prior world checksum differs")
    return world,receipt
