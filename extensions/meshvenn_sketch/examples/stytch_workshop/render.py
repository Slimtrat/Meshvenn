"""Render the actual exported modules, fitted together on their editable native rig."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser=argparse.ArgumentParser()
parser.add_argument('--pack',type=Path,required=True)
parser.add_argument('--resolution',type=int,default=800)
parser.add_argument('--samples',type=int,default=48)
parser.add_argument('--only-turnaround',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:]);folder=args.pack.resolve()
bpy.ops.wm.open_mainfile(filepath=str(folder/'source.blend'),use_scripts=False)
scene=bpy.context.scene;source=bpy.data.objects['MeshvennScan'];rig=source.find_armature()
for obj in scene.objects:
    if 'meshvenn_workshop_module' in obj:obj.hide_render=True
manifest=json.loads((folder/'pack.json').read_text());modules={};rigs=[rig]
for definition in manifest['modules']:
    before=set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(folder/definition['skinned']['file']),disable_bone_shape=True)
    meshes=[o for o in set(scene.objects)-before if o.type=='MESH']
    assert len(meshes)==1
    modules[meshes[0]]=definition;rigs.append(meshes[0].find_armature())
regions=manifest['target'].get('region_nodes') or {'body-core':'Doll_body_core','left-arm':'Doll_left_arm','right-arm':'Doll_right_arm','left-leg':'Doll_left_leg','right-leg':'Doll_right_leg'}
for obj in list(scene.objects):
    if obj.type in {'LIGHT','CAMERA'}:bpy.data.objects.remove(obj,do_unlink=True)
source.hide_render=True
world=bpy.data.worlds.new('Workshop studio');world.use_nodes=True
world.node_tree.nodes['Background'].inputs['Color'].default_value=(.15,.18,.22,1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value=.35;scene.world=world
camera_data=bpy.data.cameras.new('Module preview');camera=bpy.data.objects.new('Module preview',camera_data)
scene.collection.objects.link(camera);scene.camera=camera;camera_data.type='ORTHO';camera_data.ortho_scale=2.75
for name,location,power,size in (('Key',(-3,-4,5),320,4),('Fill',(4,-1,3),160,3),('Rim',(1,4,4),420,3)):
    data=bpy.data.lights.new(name,'AREA');data.energy=power;data.shape='DISK';data.size=size
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=location
    obj.rotation_euler=(Vector((0,0,1.1))-obj.location).to_track_quat('-Z','Y').to_euler()
ground=min((source.matrix_world @ v.co).z for v in source.data.vertices)-.005 if manifest['pack_id']=='stytch-body-v3' else .1
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,ground))
floor=bpy.context.object;floor.name='Preview floor'
material=bpy.data.materials.new('Studio floor');material.diffuse_color=(.065,.085,.10,1);floor.data.materials.append(material)
if not 128<=args.resolution<=2048 or not 1<=args.samples<=128:raise ValueError('Invalid bounded render policy')
scene.render.engine='CYCLES';scene.cycles.samples=args.samples;scene.cycles.use_denoising=True
scene.render.resolution_x=args.resolution;scene.render.resolution_y=args.resolution;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.film_transparent=False
scene.view_settings.view_transform='AgX';scene.view_settings.exposure=-.1
output=folder/'previews';output.mkdir(exist_ok=True)


def loadout(category):
    selected=[]
    for obj,module in modules.items():
        show=category=='complete' or module['category']==category or module['id']==category
        obj.hide_render=not show
        if show:selected.append(module)
    replacements={m['replaces_region'] for m in selected if m['replaces_region']}
    for region,name in regions.items():bpy.data.objects[name].hide_render=region in replacements


def render(name,category,back=False):
    loadout(category);camera.location=(2.7,6 if back else -6,3.0)
    camera.rotation_euler=(Vector((0,0,1.18))-camera.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(output/(name+'.png'));bpy.ops.render.render(write_still=True)


def turnaround():
    loadout('complete')
    for name,location in (('front',(0,-6,1.3)),('side',(6,0,1.3)),('back',(0,6,1.3))):
        camera.location=location;camera.rotation_euler=(Vector((0,0,1.0))-camera.location).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str(output/(name+'.png'));bpy.ops.render.render(write_still=True)


if args.only_turnaround:
    if manifest['pack_id']!='stytch-body-v3':raise ValueError('Turnaround-only is a V3 review operation')
    turnaround();print('V3 TURNAROUND PASS');raise SystemExit(0)

if manifest['pack_id'] in ('stytch-gameplay-v1','stytch-body-v1','stytch-body-v3'):
    for definition in manifest['modules']:render(definition['id'],definition['id'])
    for obj,definition in modules.items():
        loadout(definition['id'])
        for name in regions.values():bpy.data.objects[name].hide_render=True
        points=[obj.matrix_world @ Vector(p) for p in obj.bound_box]
        minimum=Vector(tuple(min(p[i] for p in points) for i in range(3)))
        maximum=Vector(tuple(max(p[i] for p in points) for i in range(3)))
        center=(minimum+maximum)*.5
        camera_data.ortho_scale=max(maximum-minimum)*1.6
        camera.location=center+Vector((1.2,-2.5,1.1)).normalized()*2
        camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
        floor.location.z=minimum.z-.01
        scene.render.filepath=str(output/(definition['id']+'-detail.png'));bpy.ops.render.render(write_still=True)
    camera_data.ortho_scale=2.75;floor.location.z=ground
if manifest['pack_id']=='stytch-body-v3':turnaround()
if manifest['pack_id'] in ('stytch-body-v1','stytch-body-v3'):render('native','native')
render('equipment','equipment');render('replacements','replacement');render('accessories','accessory')
render('accessories-back','accessory',back=True);render('complete','complete')
for current in rigs:
    for name,angle in (('forearm.L',.95),('forearm.R',-.7),('thigh.R',-.45),('shin.R',1.15)):
        bone=current.pose.bones[name];bone.rotation_mode='XYZ';bone.rotation_euler.x=angle
bpy.context.view_layer.update();render('articulated','complete')
print('WORKSHOP RENDER PASS:',len(manifest['modules'])*2+6+int(manifest['pack_id'] in ('stytch-body-v1','stytch-body-v3'))+3*int(manifest['pack_id']=='stytch-body-v3') if manifest['pack_id'] in ('stytch-gameplay-v1','stytch-body-v1','stytch-body-v3') else 6,'reimported module/loadout views, including articulation.')
