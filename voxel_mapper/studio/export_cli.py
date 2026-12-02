"""Export existing mapper evidence without reacquiring data."""
import argparse
import json
from pathlib import Path
from .block_store import voxel_blocks
from .exporters import export_validated
from .java_export import JavaExporter


def main():
    parser=argparse.ArgumentParser(description='Export a one-metre voxel stream as a validated Java 1.20.4 world')
    parser.add_argument('--input',required=True,type=Path,help='Existing mapper reconstruction directory')
    parser.add_argument('--output',required=True,type=Path,help='New native world folder or .zip path; never overwritten')
    parser.add_argument('--name',default='Voxel Mapper World')
    args=parser.parse_args()
    report=json.loads((args.input/'quality-report.json').read_text())
    if report.get('voxel_size_m')!=1:
        parser.error('Native 1:1 export requires voxel_size_m = 1; geometry is never rescaled')
    import hashlib
    with (args.input/'voxels.jsonl').open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if digest!=report['sha256']:
        parser.error('Voxel checksum disagrees with the quality report')
    metadata={'source_voxel_sha256':digest,'accuracy_findings':len(report['issues']),
              'limitations':report['limitations'],
              'sources':[{'id':source['id'],'license':source['license']} for source in report['sources']]}
    def validated(result):
        print(f'Validated {result.chunks_read_back} chunks and {result.blocks_read_back:,} blocks')
    try:
        artifact=export_validated(JavaExporter(args.name,metadata),voxel_blocks(args.input/'voxels.jsonl',metadata),args.output,validated)
    except (ValueError,OSError) as exc:
        parser.exit(1,f'Export failed: {exc}\n')
    print(f'Java 1.20.4 export saved: {artifact}')

if __name__=='__main__':
    main()
