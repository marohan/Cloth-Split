"""6단계: 분리 결과를 게임 엔진·DCC용으로 내보낸다. 원래 크기와 방향으로 되돌린다.
사용: python s6_export.py [glb] [fbx] [abc]        (기본: glb)
  export/character_split.glb|fbx  리깅된 Body / BodyFill / Cloth / Ribbon, 직접 만든 부분은 Cloth_이름 / Ribbon_이름. 옷감 고정 정도(1=고정, 0=자유)를
                                  fbx는 Cloth의 정점 색 'Pin'에, glb는 정점 속성 '_PIN'에 담는다 (glb의 정점 색은 텍스처를 어둡게 만들기 때문)
  export/collider.glb             충돌용 가상 인체 (리깅됨)
  export/parts.json               부분별 종류, 움직임, 물리 값 (엔진에서 옷감 설정을 옮길 때 참고)
  export/cloth_sim.abc            시뮬레이션이 구워진 옷감 (abc를 고르고 물리 단계를 마쳤을 때)"""
import bpy,sys,os,json,numpy as np
from mathutils import Matrix
from common import *
fm=[a.lower() for a in sys.argv[1:]] or ['glb']; bad=set(fm)-{'glb','fbx','abc'}
if bad: raise SystemExit('지원하지 않는 형식입니다: '+', '.join(bad))
if not os.path.exists('split.blend'): raise SystemExit('split.blend가 없습니다. 옷감 분리를 먼저 실행하세요.')
os.makedirs('export',exist_ok=True); inv=Matrix(json.load(open('import.json',encoding='utf-8'))['to_work']).inverted() if os.path.exists('import.json') else Matrix()
made=[]; cfg=load_cfg(); PT=cfg.parts(); ids=[str(x) for x in np.load('split.npz')['ids']]; PT=[next((p for p in PT if p['id']==i),None) for i in ids]
if None in PT: raise SystemExit('부분 구성이 바뀌었습니다. 옷감 분리를 다시 실행하세요.')
import re
base_={'cloth':'Cloth','ribbon':'Ribbon'}; oname=[base_[p['kind']] if p['id'] in base_ else base_[p['kind']]+'_'+re.sub(r'[^\w\-]+','_',p['name']) for p in PT]
for i,n in enumerate(oname):
    if n in oname[:i]: oname[i]=n+'_'+ids[i]                 # 기호만 다른 이름이 겹치지 않게
def facepart(o): a=np.empty(len(o.data.polygons),np.int32); o.data.attributes['part'].data.foreach_get('value',a); return a
def split_parts(o):
    """메시를 부분별 오브젝트로 나눈다. 부분이 하나면 그대로 둔다"""
    import bmesh
    a=facepart(o); u=np.unique(a); out=[]
    for i in u:
        q=o
        if len(u)>1:
            q=o.copy(); q.data=o.data.copy(); bpy.context.scene.collection.objects.link(q); b=bmesh.new(); b.from_mesh(q.data); b.faces.ensure_lookup_table(); bmesh.ops.delete(b,geom=[b.faces[j] for j in np.nonzero(a!=i)[0]],context='FACES'); b.to_mesh(q.data); b.free()
        out.append((int(i),q))
    if len(u)>1: bpy.data.objects.remove(o)
    for i,q in out: q.name=q.data.name=oname[i]
    return [q for _,q in out]
def pick(objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.hide_set(False); o.hide_viewport=False; o.hide_render=False; o.select_set(True)
    bpy.context.view_layer.objects.active=objs[0]
if {'glb','fbx'}&set(fm):
    bpy.ops.wm.open_mainfile(filepath='split.blend'); O=bpy.data.objects; rig=O['Rig']; hi=O['Cloth']; g=hi.vertex_groups['Pin'].index
    pin=np.array([next((x.weight for x in v.groups if x.group==g),0) for v in hi.data.vertices]); hi.data.attributes.new('_PIN','FLOAT','POINT').data.foreach_set('value',pin.astype(np.float32))
    Cl_=split_parts(hi); ms=Cl_+[O[n] for n in('Body_kept','Body_proxy') if n in O]+(split_parts(O['Ribbon']) if 'Ribbon' in O else [])+[O['Collider']]
    for o in ms:
        if 'part' in o.data.attributes: o.data.attributes.remove(o.data.attributes['part'])
    for d in {o.data for o in ms}|{rig.data}: d.transform(inv)
    for o in ms:
        for n in('Pin','FollowSim'):
            if n in o.vertex_groups: o.vertex_groups.remove(o.vertex_groups[n])           # 본이 아닌 그룹은 뺀다
    for a,b in(('Body_kept','Body'),('Body_proxy','BodyFill')): O[a].name=b
    vis=[o for o in ms if o.name!='Collider']
    if 'glb' in fm:
        for f,s in(('character_split',vis),('collider',[O['Collider']])): pick([rig]+s); p=os.path.abspath(f'export/{f}.glb'); bpy.ops.export_scene.gltf(filepath=p,use_selection=True,export_animations=False,export_attributes=True,export_vertex_color='MATERIAL'); made.append(p)
    if 'fbx' in fm:
        for o in Cl_: pin=np.empty(len(o.data.vertices),np.float32); o.data.attributes['_PIN'].data.foreach_get('value',pin); ca=o.data.color_attributes.new('Pin','FLOAT_COLOR','POINT'); ca.data.foreach_set('color',np.c_[pin,pin,pin,np.ones(len(pin))].astype(np.float32).ravel()); o.data.color_attributes.active_color=ca
        pick([rig]+ms); p=os.path.abspath('export/character_split.fbx'); bpy.ops.export_scene.fbx(filepath=p,use_selection=True,bake_anim=False,add_leaf_bones=False,path_mode='COPY',embed_textures=True,colors_type='LINEAR'); made.append(p)
if 'abc' in fm:
    if not os.path.exists('sim.npz'): raise SystemExit('시뮬레이션 결과가 없습니다. 물리 단계를 먼저 실행하세요.')
    bpy.ops.wm.open_mainfile(filepath='sim.blend'); O=bpy.data.objects; sc=bpy.context.scene; D=np.load('sim.npz'); M=np.array(inv); out=[]
    for n in('Cloth','Ribbon'):
        if n not in O: continue
        V_,F_=get_vf(O[n]); a_=facepart(O[n]); Y=D[n]@M[:3,:3].T+M[:3,3]; uv=None
        if O[n].data.uv_layers.active: uv=np.empty(len(O[n].data.loops)*2,np.float32); O[n].data.uv_layers.active.data.foreach_get('uv',uv); uv=uv.reshape(-1,3,2)
        for i in np.unique(a_):
            f_=F_[a_==i]; vi,inv_=np.unique(f_,return_inverse=True); X=Y[:,vi]; o=new_mesh(oname[i]+'_baked',X[0],inv_.reshape(-1,3)); out.append((o,X.astype(np.float32)))
            if uv is not None: o.data.uv_layers.new(name='UVMap').data.foreach_set('uv',uv[a_==i].ravel())
            for f in range(len(X)): k=o.shape_key_add(name=str(f)); k.data.foreach_set('co',X[f].astype(np.float32).ravel()); k.slider_max=1
            for f in range(1,len(X)+1):
                k=o.data.shape_keys.key_blocks[f-1]
                for g,v in((f-1,0),(f,1),(f+1,0)): k.value=v; k.keyframe_insert('value',frame=g)
    pick([o for o,_ in out]); p=os.path.abspath('export/cloth_sim.abc'); bpy.ops.wm.alembic_export(filepath=p,selected=True,start=1,end=len(D['Cloth'])); made.append(p)
p=os.path.abspath('export/parts.json'); used=set(np.load('split.npz')['pid'].tolist()); made.append(p)
json.dump([dict(object=oname[i],name=q['name'],kind=q['kind'],motion=q['motion'],physics=cfg.part_physics(q) if q['motion']=='cloth' else None) for i,q in enumerate(PT) if i in used],open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
for p in made: print('내보냄',os.path.relpath(p),'%.1fMB'%(os.path.getsize(p)/1e6))
