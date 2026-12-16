"""Prepare a disposable Godot project to test the public module delivery."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
EXAMPLES=ROOT/'extensions/meshvenn_sketch/examples/stytch_workshop'


def prepare(pack,output):
    if output.exists():raise FileExistsError('Choose a fresh Godot test directory')
    output.mkdir(parents=True)
    (output/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Meshvenn module acceptance"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
    (output/'export_presets.cfg').write_text('[preset.0]\nname="Module acceptance"\nplatform="Linux"\nrunnable=true\nexport_filter="all_resources"\ninclude_filter="*.json"\nexclude_filter=""\nscript_export_mode=1\n[preset.0.options]\nbinary_format/architecture="x86_64"\n',encoding='utf-8')
    shutil.copy2(pack/'pack.json',output/'pack.json')
    shutil.copytree(pack/'skinned',output/'skinned')
    if (pack/'attachments').is_dir():shutil.copytree(pack/'attachments',output/'attachments')
    elif any('attachment' in m for m in json.loads((pack/'pack.json').read_text(encoding='utf-8'))['modules']):raise ValueError('Declared rigid attachments are missing')
    else:(output/'attachments').mkdir()
    if (pack/'runtime').is_dir():shutil.copytree(pack/'runtime',output/'runtime')
    if (pack/'runtime-rigid').is_dir():shutil.copytree(pack/'runtime-rigid',output/'runtime-rigid')
    manifest=json.loads((pack/'pack.json').read_bytes())
    targets={
        "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0":"StytchDummyClothJoints",
    }
    # Existing public reference digest is authoritative, never an arbitrary path.
    legacy=ROOT/'example/v2/modular/StytchDollDistalChains/character.glb'
    targets[hashlib.sha256(legacy.read_bytes()).hexdigest()]="StytchDollDistalChains"
    identity=manifest['target']['character_sha256']
    if identity not in targets:raise ValueError('Unknown immutable reference character')
    reference=ROOT/'example/v2/modular'/targets[identity]/'character.glb'
    if hashlib.sha256(reference.read_bytes()).hexdigest()!=identity:raise ValueError('Reference bytes changed')
    preview=manifest['target'].get('assembly_reference')
    if preview is not None:
        if manifest.get('pack_id') not in ('stytch-imagegen-character-set-v1','stytch-patchwork-library-v1') or preview.get('file')!='reference-preview.glb' or preview.get('source_character_sha256')!=identity or preview.get('consumer_admission') is not False:
            raise ValueError('Unsupported derived preview reference')
        derived=pack/preview['file']
        if hashlib.sha256(derived.read_bytes()).hexdigest()!=preview['sha256']:
            raise ValueError('Derived reference bytes changed')
        partition=pack/'reference-partition.json'
        if hashlib.sha256(partition.read_bytes()).hexdigest()!=preview['partition_sha256']:
            raise ValueError('Derived head partition bytes changed')
        reference=derived
    shutil.copy2(reference,output/'reference.glb')
    shutil.copy2(EXAMPLES/'godot_module_adapter.gd',output/'godot_module_adapter.gd')
    shutil.copy2(EXAMPLES/'compile_runtime.gd',output/'compile_runtime.gd')
    shutil.copy2(ROOT/'extensions/meshvenn_sketch/tests/godot_workshop_smoke.gd',output/'check.gd')
    shutil.copy2(ROOT/'extensions/meshvenn_sketch/tests/godot_workshop_runtime.gd',output/'runtime_check.gd')
    shutil.copy2(ROOT/'extensions/meshvenn_sketch/tests/godot_workshop_cache_smoke.gd',output/'cache_check.gd')
    shutil.copy2(EXAMPLES/'godot_body_assembly.gd',output/'godot_body_assembly.gd')
    shutil.copy2(ROOT/'extensions/meshvenn_sketch/tests/godot_body_assembly_smoke.gd',output/'body_assembly_check.gd')
    shutil.copy2(ROOT/'extensions/meshvenn_sketch/tests/godot_module_texture_check.gd',output/'texture_check.gd')
    return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();print(prepare(args.pack,args.output))
