"""테스트 동작: 걷고 돌기 또는 제자리. 자기 애니메이션이 있으면 sim.blend에서 리그 액션을 바꾸고 다시 재생하면 된다."""
import bpy, math
from mathutils import Matrix, Euler
WARM,CYC,SPIN,IDLE=24,34,54,60
def s(x): x=max(0,min(1,x)); return x*x*(3-2*x)
def length(A): return WARM+IDLE if A['mode']=='idle' else WARM+CYC*A['cycles']+(SPIN if A['spin'] else 14)
def animate(rig,bmap,A,unit=1.):
    """bmap: 표준 본 -> 리그 본 이름, A: anim 설정. 마지막 프레임 번호를 돌려준다."""
    pb={c:rig.pose.bones[n] for c,n in bmap.items()}; END=length(A); walk=A['mode']=='walk'; w1=WARM+CYC*A['cycles']
    for f in range(1,END+1):
        a=s((f-6)/WARM)*(1-s((f-w1)/14)) if walk and A['cycles'] else 0; ph=2*math.pi*(f-6)/CYC; ang={}
        for sd,p,sg in(('Left',ph,1),('Right',ph+math.pi,-1)):
            ang[sd+'UpLeg']=(-math.radians(A['stride'])*math.sin(p)*a-math.radians(5)*a,0,0)
            ang[sd+'Leg']=(math.radians(8+A['knee']*max(0,math.cos(p))**1.5)*a,0,0)
            ang[sd+'Foot']=(-math.radians(8)*math.cos(p)*a,0,0)
            ang[sd+'Arm']=(math.radians(20)*math.sin(p)*a,sg*math.radians(A['arm'])*s(f/WARM),0)
            ang[sd+'ForeArm']=(-math.radians(8)*a,0,0)
        turn=math.radians(360)*s((f-(w1-4))/(SPIN-4)) if walk and A['spin'] else 0
        ang['Hips']=(0,0,turn+math.radians(5)*math.sin(ph)*a); ang['Spine1']=(0,0,-math.radians(7)*math.sin(ph)*a)
        for c,e in ang.items():
            b=pb.get(c)
            if not b: continue
            R=Euler(e).to_matrix(); B=b.bone.matrix_local.to_3x3(); b.rotation_mode='QUATERNION'; b.rotation_quaternion=(B.inverted()@R@B).to_quaternion(); b.keyframe_insert('rotation_quaternion',frame=f)
        h=pb.get('Hips')
        if h: h.location=h.bone.matrix_local.to_3x3().inverted()@Matrix.Translation((0,0,unit*(-.022*a*(1-math.cos(2*ph))/2-.012*a))).translation; h.keyframe_insert('location',frame=f)
    return END
