"""0단계: 내 모델(.glb/.gltf/.fbx/.blend)을 파이프라인용 input.blend와 mesh.npz(대시보드·영역 계산용)로 정리한다.
사용: python s0_import.py 내모델.glb   (작업 폴더에서 실행. 설정은 config.json)"""
import sys,os,json,bpy,bmesh,numpy as np
from mathutils import Matrix
from common import *

def face_colors(ob):
    """면마다 대표색(sRGB 0~1). 텍스처 > 정점 색 > 재질 색 순서"""
    me=ob.data; n=len(me.polygons); col=np.full((n,3),.7,np.float32); mi=np.empty(n,np.int32); me.polygons.foreach_get('material_index',mi)
    srgb=lambda c:np.where(c<=.0031308,c*12.92,1.055*np.clip(c,0,None)**(1/2.4)-.055)
    uv=None
    if me.uv_layers.active: uv=np.empty(len(me.loops)*2,np.float32); me.uv_layers.active.data.foreach_get('uv',uv); uv=uv.reshape(-1,3,2); uv=np.stack([uv.mean(1)]+[uv.mean(1)*.5+uv[:,i]*.5 for i in range(3)],1)      # 면마다 네 점을 재서 UV 경계의 얼룩을 줄인다
    if me.color_attributes and me.color_attributes[0].domain=='POINT':
        c=np.empty(len(me.vertices)*4,np.float32); me.color_attributes[0].data.foreach_get('color',c); F=np.empty(n*3,np.int32); me.polygons.foreach_get('vertices',F); col=srgb(c.reshape(-1,4)[F.reshape(-1,3)].mean(1)[:,:3])
    for i,m in enumerate(me.materials):
        s=mi==i; b=next((x for x in (m.node_tree.nodes if m and m.node_tree else []) if x.type=='BSDF_PRINCIPLED'),None)
        if b is None or not s.any(): continue
        inp=b.inputs['Base Color']; tex=None; q=[l.from_node for l in inp.links]; seen=0
        while q and seen<20:                                      # 색 보정 노드를 거쳐도 텍스처를 찾는다
            x=q.pop(0); seen+=1
            if x.type=='TEX_IMAGE' and x.image: tex=x.image; break
            q+=[l.from_node for k in x.inputs for l in k.links]
        if tex and uv is not None and tex.size[0]:
            w,h=tex.size; px=np.empty(w*h*tex.channels,np.float32); tex.pixels.foreach_get(px); px=px.reshape(h,w,-1)
            c=np.median(px[(uv[s][...,1]%1*(h-1)).astype(int),(uv[s][...,0]%1*(w-1)).astype(int),:3],1); col[s]=c if c.shape[1]==3 else c[:,:1]
        elif not inp.links: col[s]=srgb(np.array(inp.default_value[:3]))
    return np.clip(col,0,1)

def save_mesh(ob,rig,cfg,path='mesh.npz'):
    """대시보드와 영역 계산이 bpy 없이 읽을 자료"""
    r=rig_info(ob,rig,cfg.data['bone_map']); c=list(r['J'])
    np.savez(path,V=r['V'].astype(np.float32),F=r['F'].astype(np.int32),color=(face_colors(ob)*255).astype(np.uint8),part=r['part'],fbone=r['fbone'],bones=np.array(r['bones']),parents=r['parents'],
             heads=r['heads'],tails=r['tails'],jnames=np.array(c),joints=np.array([r['J'][k] for k in c]).reshape(-1,3),jbones=np.array([r['map'][k] for k in c]),jhow=np.array([r['how'][k] for k in c]),lack=np.array(r['lack'],dtype=str))
    print('매핑된 관절',len(r['map']),'/',len(PARENT),'(구조로 추정: %s)'%', '.join(k for k in c if r['how'][k]=='structure') if 'structure' in r['how'].values() else '')
    if r['lack']: print('경고: 찾지 못한 필수 본:',', '.join(r['lack']))
    return r

def main(p):
    cfg=load_cfg(); g=cfg.group('import'); p=os.path.abspath(p); ext=p.lower().rsplit('.',1)[-1]
    if not os.path.exists(p): raise SystemExit('파일이 없습니다: '+p)
    if ext=='blend': bpy.ops.wm.open_mainfile(filepath=p,use_scripts=False)       # 남이 만든 .blend 안의 스크립트는 실행하지 않는다
    elif ext in('fbx','glb','gltf'):
        bpy.ops.wm.read_factory_settings(use_empty=True); (bpy.ops.import_scene.fbx if ext=='fbx' else bpy.ops.import_scene.gltf)(filepath=p)
    else: raise SystemExit('지원하지 않는 형식입니다: .'+ext+' (glb, gltf, fbx, blend만 가능)')
    rigs=[o for o in bpy.data.objects if o.type=='ARMATURE']
    if not rigs: raise SystemExit('리그(아마추어)가 없습니다. 리깅된 모델이 필요합니다.')
    rig=max(rigs,key=lambda o:len(o.data.bones)); sc=bpy.context.scene
    ms=[o for o in bpy.data.objects if o.type=='MESH' and any(m.type=='ARMATURE' and m.object in(rig,None) for m in o.modifiers)]
    if not ms: raise SystemExit('리그에 연결된 메시가 없습니다.')
    for o in ms+[rig]:
        if o.name not in bpy.context.view_layer.objects: sc.collection.objects.link(o)
        if o.animation_data: o.animation_data_clear()
        if o.data.users>1: o.data=o.data.copy()
    rig.data.pose_position='REST'
    for o in ms:                                                  # 본에 직접 붙은 소품은 그 본의 가중치로 바꾼다
        if o.parent_type=='BONE' and o.parent_bone and not o.vertex_groups: o.vertex_groups.new(name=o.parent_bone).add(range(len(o.data.vertices)),1,'REPLACE')
    if bpy.context.object and bpy.context.object.mode!='OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for o in ms+[rig]: mw=o.matrix_world.copy(); o.parent=None; o.matrix_world=mw; o.hide_set(False); o.hide_viewport=False; o.select_set(True)
    bpy.context.view_layer.objects.active=rig; bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
    for o in ms:
        if o.data.shape_keys: o.shape_key_clear()
        for i,u in enumerate(o.data.uv_layers):                    # 메시마다 UV 이름이 달라도 합칠 때 한 레이어로 모이게
            if u.active_render: o.data.uv_layers.active=u
        if o.data.uv_layers.active: o.data.uv_layers.active.name='UVMap'
    bpy.ops.object.select_all(action='DESELECT'); [o.select_set(True) for o in ms]; bpy.context.view_layer.objects.active=ms[0]
    if len(ms)>1: bpy.ops.object.join()
    ob=bpy.context.view_layer.objects.active
    for o in list(bpy.data.objects):
        if o not in(ob,rig): bpy.data.objects.remove(o)
    for m in list(ob.modifiers):
        if m.type!='ARMATURE' or m.object is not rig: ob.modifiers.remove(m)
    if not ob.modifiers: ob.modifiers.new('Armature','ARMATURE').object=rig
    co=lambda:get_vf(ob)[0]; T=Matrix()
    if g['auto_orient']:                                           # 왼쪽 +X, 위 +Z, 정면 -Y
        J=rig_info(ob,rig,cfg.data['bone_map'])['J']
        if all(k in J for k in('LeftArm','RightArm','LeftUpLeg','RightUpLeg')):
            x=J['LeftArm']-J['RightArm']; z=(J['LeftArm']+J['RightArm']-J['LeftUpLeg']-J['RightUpLeg'])/2; z=z/np.linalg.norm(z); x=x-z*(x@z); x/=np.linalg.norm(x); y=np.cross(z,x); R=np.stack([x,y,z])
            ang=np.degrees(np.arccos(np.clip((np.trace(R)-1)/2,-1,1)))
            if ang>15:
                snap=np.round(R); R=snap if abs(np.linalg.det(snap)-1)<1e-6 else R; T=Matrix(R.tolist()).to_4x4(); print('정면 정렬: %.0f도 회전'%ang)      # 축이 바뀐 경우는 90도 단위로
    v=co()@np.array(T.to_3x3()).T; h=float(np.ptp(v[:,2])); s=1.
    if h<1e-6: raise SystemExit('메시가 비어 있습니다.')
    if g['height_cm']: s=g['height_cm']/100/h
    elif not 1.2<h<2.3: s=1.6/h                                    # 생성형 모델은 키 1로 정규화된 경우가 많다
    if abs(s-1)>1e-6: print('키 %.2f -> %.2fm로 스케일 조정'%(h,h*s))
    T=Matrix.Translation((0,0,-float(v[:,2].min())*s))@Matrix.Scale(s,4)@T; ob.data.transform(T); rig.data.transform(T)
    b=bmesh.new(); b.from_mesh(ob.data); n=len(b.verts); bmesh.ops.remove_doubles(b,verts=b.verts,dist=1e-5)      # UV 경계에서 쪼개진 정점 병합
    bmesh.ops.triangulate(b,faces=b.faces); print('정점',n,'->',len(b.verts))
    if g['max_edge_cm']:
        lim=g['max_edge_cm']/100*h*s/1.7; n0=len(b.faces)
        for _ in range(7):
            e=[x for x in b.edges if x.calc_length()>lim]
            if not e or len(b.faces)>600000: break
            bmesh.ops.subdivide_edges(b,edges=e,cuts=1,use_grid_fill=False); bmesh.ops.triangulate(b,faces=[f for f in b.faces if len(f.verts)>3])
        if len(b.faces)>n0*1.02: print('저폴리 세분화: 면',n0,'->',len(b.faces))
    b.to_mesh(ob.data); b.free()
    ob.name='Character'; rig.name='Rig'; ob.parent=rig; ob.matrix_parent_inverse.identity(); rig.data.pose_position='POSE'
    for pb in rig.pose.bones: pb.matrix_basis.identity()
    save_mesh(ob,rig,cfg)
    json.dump({'source':os.path.basename(p),'to_work':[list(r) for r in T]},open('import.json','w',encoding='utf-8'),ensure_ascii=False)       # 내보낼 때 원래 크기·방향으로 되돌린다
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('input.blend'))

if __name__=='__main__':
    if len(sys.argv)<2: raise SystemExit(__doc__)
    main(sys.argv[1])
