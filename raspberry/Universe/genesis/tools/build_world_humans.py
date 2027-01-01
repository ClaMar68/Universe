from pathlib import Path
import json
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from genesis.humans import HumanMesh
from build_test_humans import center, triangulate


def smooth(x):
    x=np.clip(x,0.,1.)
    return x*x*(3.-2.*x)


def read_sources(root,sex):
    vertices,groups=[],{}
    group=''
    for line in (root/'base.obj').read_text(encoding='utf-8').splitlines():
        p=line.split()
        if not p:
            continue
        if p[0]=='v':
            vertices.append([float(x) for x in p[1:4]])
        elif p[0]=='g':
            group=p[1]
        elif p[0]=='f':
            groups.setdefault(group,[]).append([int(x.split('/')[0])-1 for x in p[1:]])
    points=np.array(vertices)
    for line in (root/f'african-{sex}-young.target').read_text(encoding='utf-8').splitlines():
        p=line.split()
        if p and p[0].isdigit():
            points[int(p[0])]+=np.asarray([float(x) for x in p[1:4]])
    weights=np.zeros((len(points),9))
    source=json.loads((root/'default_weights.mhw').read_text(encoding='utf-8'))['weights']
    for bone,values in source.items():
        side=0 if bone.endswith('.L') else 1 if bone.endswith('.R') else -1
        i=0
        if side>=0:
            if bone.startswith('upperarm'):
                i=1+2*side
            elif bone.startswith(('lowerarm','wrist','finger','metacarpal')):
                i=2+2*side
            elif bone.startswith('upperleg'):
                i=5+2*side
            elif bone.startswith(('lowerleg','foot','toe')):
                i=6+2*side
        for vertex,weight in values:
            weights[vertex,i]+=weight
    total=weights.sum(axis=1)
    weights[total==0,0]=1.
    weights/=weights.sum(axis=1,keepdims=True)
    return points,groups,weights


def curl_geometry(center,normal,radius,rng):
    normal=normal/max(np.linalg.norm(normal),1e-8)
    axis=np.cross(normal,(0.,1.,0.)) if abs(normal[1])<.9 else np.cross(normal,(1.,0.,0.))
    axis/=np.linalg.norm(axis)
    side=np.cross(normal,axis)
    points=[]
    faces=[]
    color=[]
    sides=6
    hue=np.asarray((.061,.037,.026))*rng.uniform(.78,1.3)
    points.append(center+radius*.93*normal)
    color.append((*tuple(hue*1.16),1.))
    for i in range(sides):
        angle=2*np.pi*i/sides
        direction=np.cos(angle)*axis+np.sin(angle)*side
        points.append(center+radius*rng.uniform(.8,1.08)*direction+normal*radius*.20)
        color.append((*tuple(hue*rng.uniform(.76,1.15)),1.))
    points.append(center-radius*.50*normal)
    color.append((*tuple(hue*.86),1.))
    for i in range(sides):
        j=(i+1)%sides
        faces.append((0,1+j,1+i))
        faces.append((sides+1,1+i,1+j))
    return points,faces,color


def build(root,sex,height,seed,output):
    points,groups,weights=read_sources(root,sex)
    body=groups['body']
    ids=np.unique(np.concatenate(body))
    floor=points[ids,1].min()
    top=points[ids,1].max()
    points[:,1]-=floor
    points*=height/(top-floor)
    joints=np.array([[center(points,groups[f'joint-{side}-{part}']) for part in parts]
                     for parts in (('shoulder','elbow','hand'),('upper-leg','knee','ankle')) for side in ('l','r')])
    eyes=np.array([center(points,groups[f'joint-{side}-eye']) for side in ('l','r')])
    mouth=center(points,groups['joint-mouth'])
    ey,ex,ez=float(eyes[:,1].mean()),float(abs(eyes[:,0]).mean()),float(eyes[:,2].mean())
    remap={int(index):i for i,index in enumerate(ids)}
    v=points[ids].copy()
    w=weights[ids].copy()
    faces=np.array([tuple(remap[i] for i in t) for t in triangulate(body)],dtype=np.int32)
    x,y,z=v.T.copy()
    unit=height/1.78
    face_size=1.0 if sex=='male' else .83
    crown=smooth((y-ey-.031*unit)/(.078*unit))
    brow=np.exp(-((np.abs(x)-ex)/(.034*unit))**4-((y-ey-.020*unit)/(.015*unit))**2-((z-ez-.006*unit)/(.042*unit))**2)
    jaw=np.exp(-((y-ey+.088*unit)/(.050*unit))**2-((z-ez+.025*unit)/(.064*unit))**2)
    nose=np.exp(-((y-ey+.023*unit)/(.039*unit))**2-((z-ez-.020*unit)/(.042*unit))**2-(x/(.032*unit))**4)
    chin=np.exp(-(x/(.03*unit))**2-((y-mouth[1]+.045*unit)/(.021*unit))**2-((z-mouth[2]-.025*unit)/(.05*unit))**2)
    forehead=np.exp(-((y-ey-.040*unit)/(.038*unit))**2-((z-ez-.005*unit)/(.055*unit))**2)
    v[:,0]+=face_size*x*(.13*jaw+.18*nose+.03*crown)
    v[:,1]-=.025*unit*crown
    v[:,2]+=face_size*unit*(.012*brow-.013*forehead+.010*jaw-.014*chin)
    v[:,2]-=.006*unit*crown
    def leg_change(p):
        a=p[:,1]/height
        p[:,1]+=.024*height*np.where(a<=.52,a/.52,(1.-a)/.48)*smooth(a/.18)*smooth((1.-a)/.18)
    leg_change(v)
    leg_change(joints.reshape(-1,3))
    rng=np.random.default_rng(seed)
    x,y,z=v.T.copy()
    skin=np.asarray((.435,.265,.174) if sex=='male' else (.483,.297,.196))
    tint=1.+.024*np.sin(x*77+y*54+z*102)*np.cos(y*112-z*49)+.013*np.sin(x*263+y*173+z*91)
    c=skin[None,:]*tint[:,None]
    lips=np.exp(-((x-mouth[0])/(.031*unit))**4-((y-mouth[1])/(.010*unit))**2-((z-mouth[2]-.018*unit)/(.037*unit))**2)
    c=c*(1-.46*lips[:,None])+np.asarray((.40,.19,.16))*.46*lips[:,None]
    for eye in eyes:
        eyebrow=np.exp(-((x-eye[0])/(.028*unit))**4-((y-eye[1]-.020*unit)/(.0048*unit))**2-((z-eye[2]-.017*unit)/(.031*unit))**2)
        c=c*(1-.65*eyebrow[:,None])+np.asarray((.09,.053,.035))*.65*eyebrow[:,None]
    if sex=='male':
        beard=np.exp(-((y-mouth[1]+.025*unit)/(.044*unit))**2-((z-ez+.016*unit)/(.067*unit))**2)
        beard*=smooth((np.abs(x)-.019*unit)/(.021*unit))+.5*np.exp(-(x/(.025*unit))**2)
        c=c*(1-.30*beard[:,None])+np.asarray((.10,.061,.041))*.30*beard[:,None]
    level=ey+.044*unit-.043*unit*np.clip((ez-z)/(.125*unit),0.,1.)
    cap=smooth((y-level)/(.012*unit))*smooth((.092*unit-abs(x))/(.012*unit))
    hair_rgb=np.asarray((.078,.047,.032))
    c=c*(1-.93*cap[:,None])+hair_rgb*.93*cap[:,None]
    skin_c=np.column_stack((c,np.ones(len(c))))
    arrays_v,arrays_w,arrays_c=[v],[w],[skin_c]
    all_faces=list(map(tuple,faces))
    raw=HumanMesh(v,faces,skin_c,w,joints)
    normals=raw.normals(v[:,(0,2,1)])[:,(0,2,1)]
    scalp=faces[(cap[faces]>.83).all(axis=1)]
    candidates=[]
    for triangle in scalp:
        a,b,d=v[triangle]
        area=.5*np.linalg.norm(np.cross(b-a,d-a))
        if area>1e-9:
            candidates.append((triangle,area))
    if candidates:
        probability=np.asarray([a for _,a in candidates]); probability/=probability.sum()
        n=540 if sex=='male' else 660
        chosen=rng.choice(len(candidates),n,p=probability)
        curl_vertices,curl_faces,curl_colors=[],[],[]
        for k in chosen:
            tri=candidates[k][0]
            mix=rng.dirichlet((1.5,1.5,1.5))
            base=mix@v[tri]
            normal=mix@normals[tri]
            normal/=max(np.linalg.norm(normal),1e-8)
            if normal@(base-np.asarray((0.,ey+.026*unit,ez-.062*unit)))<0:
                normal=-normal
            radius=unit*rng.uniform(.0055,.0095)*(1.08 if sex=='female' else 1.)
            pv,pf,pc=curl_geometry(base+normal*radius*.35,normal,radius,rng)
            offset=len(v)+len(curl_vertices)
            curl_vertices.extend(pv)
            curl_colors.extend(pc)
            curl_faces.extend(tuple(offset+i for i in f) for f in pf)
        hweights=np.zeros((len(curl_vertices),9));hweights[:,0]=1.
        arrays_v.append(np.array(curl_vertices)); arrays_c.append(np.array(curl_colors));arrays_w.append(hweights)
        all_faces.extend(curl_faces)
    for side in ('l','r'):
        helper=points[np.unique(np.concatenate(groups[f'helper-{side}-eye']))]
        center_eye=helper.mean(axis=0)
        radius=np.maximum((helper.max(axis=0)-helper.min(axis=0))/2.,.008)
        ev,ec,ef=[],[],[]
        rings,sectors=24,40
        for row in range(rings+1):
            angle=np.pi*row/rings
            for col in range(sectors):
                phi=2*np.pi*col/sectors
                vector=np.asarray((np.sin(angle)*np.cos(phi),np.sin(angle)*np.sin(phi),np.cos(angle)))
                ev.append(center_eye+vector*radius)
                if angle<.21:
                    rgb=(.025,.019,.016)
                elif angle<.55:
                    streak=.70+.30*np.sin(phi*17+angle*29)**2
                    rgb=tuple(np.asarray((.28,.157,.075))*streak)
                else:
                    rgb=(.79,.76,.70)
                ec.append((*rgb,1.))
        offset=sum(len(a) for a in arrays_v)
        for row in range(rings):
            for col in range(sectors):
                a=row*sectors+col;b=row*sectors+(col+1)%sectors;d=a+sectors;e=b+sectors
                ef.extend(((offset+a,offset+e,offset+d),(offset+a,offset+b,offset+e)))
        ew=np.zeros((len(ev),9));ew[:,0]=1.
        arrays_v.append(np.array(ev));arrays_c.append(np.array(ec));arrays_w.append(ew);all_faces.extend(ef)
    mesh=HumanMesh(np.concatenate(arrays_v).astype(np.float32),np.array(all_faces,dtype=np.int32),np.concatenate(arrays_c).astype(np.float32),np.concatenate(arrays_w).astype(np.float32),joints.astype(np.float32))
    scale=height/float(np.ptp(mesh.pose()[:,2]))
    mesh.vertices*=scale
    mesh.joints*=scale
    mesh.validate()
    np.savez_compressed(output,vertices=mesh.vertices,triangles=mesh.triangles,colors=mesh.colors,weights=mesh.weights,joints=mesh.joints)
    print(output.name,len(mesh.vertices),mesh.triangle_count,f'{np.ptp(mesh.pose()[:,2]):.3f} m')


if __name__=='__main__':
    root=Path(sys.argv[1])
    target=Path(__file__).resolve().parents[1]/'genesis'/'assets'/'humans'
    build(root,'male',1.78,109,target/'world_adam.npz')
    build(root,'female',1.63,223,target/'world_eva.npz')
