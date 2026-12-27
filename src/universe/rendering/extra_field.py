import numpy as np
from panda3d.core import (
    Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter,
    ColorBlendAttrib, Mat3, Quat, Shader, TransparencyAttrib, Vec3,
)

from universe.astronomy.extras import direction_basis, stable_fraction, AU
from universe.astronomy.cluster_population import ClusterPopulation
from universe.astronomy.stellar_catalog import PARSEC_M, SOLAR_RADIUS_M
from universe.rendering.galaxy_field import StarPoints, apparent_magnitude
from universe.rendering.geometry import sphere_node
from universe.rendering.optics import (display_brightness, reflected_magnitude, solar_irradiance_relative,
    adapted_star_colors, resolved_surface_peak, EYE_MAGNITUDE)
from universe.rendering.scene_math import projected_sphere

VOLUME_VERTEX = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 sightline;
void main() {
    sightline=p3d_Vertex.xyz;
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
"""

VOLUME_FRAGMENT = """
#version 130
uniform vec3 eye_local;
uniform float gain;
uniform float seed;
in vec3 sightline;
out vec4 fragColor;
void main() {
    vec3 n=normalize(sightline);
    float b=dot(eye_local,n);
    vec3 closest=eye_local-b*n;
    float disc=1.0-dot(closest,closest);
    if (disc<=0.0) discard;
    float near_t=max(0.0,-b-sqrt(disc));
    float far_t=-b+sqrt(disc);
    if (far_t<=near_t) discard;
    float dt=(far_t-near_t)/28.0;
    float emission=0.0;
    for(int i=0;i<28;++i){
        vec3 p=closest+n*(b+near_t+(float(i)+.5)*dt);
        float r=length(p);
        vec3 u=p/max(r,.01);
        float distortion=.045*sin(11.*u.x+seed)*cos(8.*u.y+5.*u.z);
        float shell=exp(-pow((r-.78-distortion)/.12,2.0));
        float strands=pow(.5+.5*sin(23.*u.y+17.*u.x+5.*sin(12.*u.z+seed)),5.);
        float knots=pow(.5+.5*cos(31.*p.x+15.*p.y-36.*p.z),3.);
        emission+=(shell*(.07+.75*strands+.18*knots)+.06*exp(-r*r*5.))*dt;
    }
    float light=pow(1.-exp(-.022*gain*emission),1./2.2);
    fragColor=vec4(vec3(.92,.89,.86)*min(.55,light),min(.82,light*2.7));
}
"""

DISK_VERTEX = """
#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat3 p3d_NormalMatrix;
in vec4 p3d_Vertex;
out vec3 local_position;
out vec3 view_position;
out vec3 plane;
void main(){
    local_position=p3d_Vertex.xyz;
    view_position=(p3d_ModelViewMatrix*p3d_Vertex).xyz;
    plane=p3d_NormalMatrix*vec3(0.,0.,1.);
    gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;
}
"""

DISK_FRAGMENT = """
#version 130
uniform float gain;
uniform float seed;
in vec3 local_position;
in vec3 view_position;
in vec3 plane;
out vec4 fragColor;
void main(){
    float r=length(local_position.xy);
    float phi=atan(local_position.y,local_position.x);
    float gap=.14+.86*smoothstep(.018,.04,abs(r-.28));
    gap*=.22+.78*smoothstep(.015,.048,abs(r-.48));
    gap*=.25+.75*smoothstep(.013,.035,abs(r-.68));
    float density=gap*(.75+.25*cos(28.*r+2.*sin(3.*phi+seed)));
    density*=smoothstep(.015,.045,r)*(1.-smoothstep(.85,1.,r));
    float inc=max(.04,abs(dot(normalize(plane),normalize(-view_position))));
    float alpha=1.-exp(-density*.48/inc);
    float signal=.012*gain*pow(max(r,.06),-.65)*density;
    float light=pow(signal/(1.+signal),1./2.2);
    fragColor=vec4(vec3(.83,.78,.70)*min(light,.65),alpha);
}
"""


def disk_mesh(name,segments=160):
    data=GeomVertexData(name,GeomVertexFormat.getV3(),Geom.UHStatic)
    v=GeomVertexWriter(data,"vertex")
    tri=GeomTriangles(Geom.UHStatic)
    for i in range(segments+1):
        a=2*np.pi*i/segments
        for r in (.015,1.):
            v.addData3f(r*np.cos(a),r*np.sin(a),0.)
    for i in range(segments):
        a=2*i
        tri.addVertices(a,a+1,a+2)
        tri.addVertices(a+1,a+3,a+2)
    tri.closePrimitive()
    g=Geom(data)
    g.addPrimitive(tri)
    n=GeomNode(name)
    n.addGeom(g)
    return n


class ExtraField:
    def __init__(self,root,catalog,body_shader,textures):
        self.catalog=catalog
        self.root=root.attachNewNode("external-objects")
        self.points=StarPoints(self.root,"external-light-points",len(catalog.targets),1.)
        self.visible=np.zeros(len(catalog.targets),bool)
        self.meshes=[]
        self.textures=textures
        self.resolved=set()
        self.volumes={}
        self.disks={}
        self.cluster_points={}
        self.cluster_data={}
        self.cluster_visible_counts={}
        self.cluster_nearest={}
        self.planet_albedo=np.array([t.albedo for t in catalog.targets])
        for i in range(24):
            mesh=self.root.attachNewNode(sphere_node(f"external-body-{i}",64,32))
            mesh.setShader(body_shader)
            mesh.setShaderInput("atmosphere",Vec3(0,0,0))
            mesh.setShaderInput("longitude_offset",0.)
            mesh.hide()
            self.meshes.append(mesh)
        vol_shader=Shader.make(Shader.SL_GLSL,VOLUME_VERTEX,VOLUME_FRAGMENT)
        disk_shader=Shader.make(Shader.SL_GLSL,DISK_VERTEX,DISK_FRAGMENT)
        for i,t in enumerate(catalog.targets):
            if t.mode=="remnant":
                node=self.root.attachNewNode(sphere_node(t.name,32,16))
                node.setShader(vol_shader)
                node.setShaderInput("seed",stable_fraction(t.name)*8.)
                node.setTwoSided(True)
                node.setDepthWrite(False)
                node.setDepthTest(False)
                node.setTransparency(TransparencyAttrib.MAlpha)
                node.setBin("background",11)
                node.setScale(100.)
                node.hide()
                self.volumes[i]=node
            elif t.mode=="disk":
                node=self.root.attachNewNode(disk_mesh(t.name))
                node.setShader(disk_shader)
                node.setShaderInput("seed",stable_fraction(t.name)*8.)
                node.setTwoSided(True)
                node.setTransparency(TransparencyAttrib.MAlpha)
                node.setDepthWrite(False)
                star=catalog.stars.stars[t.host]
                sight,east,north=direction_basis(star.ra_deg,star.dec_deg)
                pa,inc=np.deg2rad([t.position_angle,t.inclination])
                x=north*np.cos(pa)+east*np.sin(pa)
                y=(east*np.cos(pa)-north*np.sin(pa))*np.cos(inc)+sight*np.sin(inc)
                z=np.cross(x,y)
                q=Quat()
                q.setFromMatrix(Mat3(*(float(k) for axis in (x,y,z) for k in axis)))
                node.setQuat(q)
                node.hide()
                self.disks[i]=node
            elif t.mode=="cluster":
                self.cluster_data[i]=ClusterPopulation.from_target(t)
                points=StarPoints(self.root,t.name,1,1.)
                points.node.setAttrib(ColorBlendAttrib.make(
                    ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne, ColorBlendAttrib.OOneMinusIncomingColor))
                points.node.hide()
                self.cluster_points[i]=points

    def update(self,positions,stellar_positions,eye,camera,scale,forward,field_deg,min_ratio,limit,overview,selected):
        self.visible[:]=False
        self.resolved.clear()
        self.cluster_visible_counts.clear()
        self.cluster_nearest.clear()
        for mesh in self.meshes:
            mesh.hide()
        for node in (*self.volumes.values(),*self.disks.values()):
            node.hide()
        for points in self.cluster_points.values():
            points.node.hide()
        if overview:
            self.points.node.hide()
            return 0.
        c=self.catalog
        camera=np.asarray(camera)
        eye=np.asarray(eye)
        offsets=positions-eye
        distance=np.linalg.norm(offsets,axis=1)
        ratio=c.radius/np.maximum(distance,1.)
        coords=camera+offsets/scale*np.minimum(1.,6000./np.maximum(distance/scale,1.e-12))[:,None]
        brightness=display_brightness(apparent_magnitude(c.absolute,distance),limit)
        brightness[~c.renderable]=0.
        luminous=np.zeros(len(c.targets))
        toward=np.zeros_like(positions)
        idx=c.planet_indices
        if len(idx):
            hosts=c.host[idx]
            toward[idx]=stellar_positions[hosts]-positions[idx]
            radii=c.stars.radii_m[hosts]
            temp=c.stars.temperature_k[hosts]
            lum=(radii/SOLAR_RADIUS_M)**2*(temp/5772.)**4
            luminous[idx]=solar_irradiance_relative(np.linalg.norm(toward[idx],axis=1))*lum
            mag=reflected_magnitude(c.radius[idx],self.planet_albedo[idx],-toward[idx],offsets[idx])-2.5*np.log10(np.maximum(lum,1.e-12))
            brightness[idx]=display_brightness(mag,limit)
        solid=np.isin(c.mode,("planet","black","compact","star","brown"))
        candidates=np.flatnonzero(c.renderable&solid&(ratio>=min_ratio))
        scene_peak=0.
        priorities=ratio[candidates]+(candidates==selected)*10.
        for mesh,i in zip(self.meshes,candidates[np.argsort(priorities)[::-1]][:len(self.meshes)]):
            i=int(i)
            t=c.targets[i]
            center,radius,_=projected_sphere(offsets[i]/scale+camera,camera,t.radius_m/scale)
            mesh.setPos(*map(float,center))
            mesh.setScale(float(radius))
            if t.mode=="planet":
                mesh.setTexture(self.textures[t.texture])
                direction=toward[i]/max(np.linalg.norm(toward[i]),1.)
                mesh.setShaderInput("sunlight",Vec3(*map(float,direction)))
                mesh.setShaderInput("illumination",float(luminous[i]))
                tint=c.stars.colors[t.host]
                mesh.setShaderInput("incident_color",Vec3(*map(float,tint)))
                mesh.setShaderInput("emissive",0.)
                scene_peak=max(scene_peak,resolved_surface_peak(offsets[i],t.radius_m,toward[i],forward,field_deg,
                               reflectance=float(luminous[i]/max(solar_irradiance_relative(np.linalg.norm(toward[i])),1e-12))))
            else:
                mesh.setTexture(self.textures["warm" if t.mode=="brown" else "white" if t.temperature>=6500 else "warm"])
                mesh.setShaderInput("sunlight",Vec3(1.,0.,0.))
                mesh.setShaderInput("illumination",0.)
                mesh.setShaderInput("incident_color",Vec3(1,1,1))
                emit=0. if t.mode=="black" else (min(.08,max(0.,(t.temperature-700.)/15000.)) if t.mode=="brown" else 1.)
                mesh.setShaderInput("emissive",float(emit))
            mesh.show()
            brightness[i]=0.
            self.visible[i]=t.mode not in ("black","brown") or (t.mode=="brown" and t.temperature>700.)
            self.resolved.add(i)
        brightness[candidates]=0.
        for i,node in self.volumes.items():
            if ratio[i]>=min_ratio:
                node.setPos(*map(float,camera))
                node.setShaderInput("eye_local",Vec3(*map(float,-offsets[i]/c.radius[i])))
                node.setShaderInput("gain",float(min(12.,10**((limit-EYE_MAGNITUDE)/4.))))
                node.show()
                self.visible[i]=True
                brightness[i]=0.
        for i,node in self.disks.items():
            if ratio[i]>=min_ratio:
                center,radius,_=projected_sphere(offsets[i]/scale+camera,camera,c.radius[i]/scale)
                node.setPos(*map(float,center))
                node.setScale(float(radius))
                node.setShaderInput("gain",float(min(8.,10**((limit-EYE_MAGNITUDE)/4.))))
                node.show()
                self.visible[i]=True
            brightness[i]=0.
        for i,points in self.cluster_points.items():
            population=self.cluster_data[i]
            offset=offsets[i]
            if distance[i]<max(3.*c.radius[i],10.*AU):
                self.cluster_nearest[i]=float(population.tree.query(-offset)[0])
            if ratio[i]<min_ratio:
                continue
            if distance[i]>c.radius[i]:
                angular_radius=np.arcsin(min(1.,ratio[i]))
                if np.dot(offset,forward)/distance[i]<np.cos(min(np.pi,np.deg2rad(field_deg*1.35)+angular_radius)):
                    continue
            count=population.candidates(distance[i],limit,PARSEC_M)
            delta=offset+population.positions[:count]
            d=np.linalg.norm(delta,axis=1)
            bright=display_brightness(apparent_magnitude(population.magnitudes[:count],d),limit)
            in_view=np.sum(delta*np.asarray(forward),axis=1)>d*np.cos(np.deg2rad(min(89.,field_deg*1.45)))
            mask=(bright*255>=1.)&in_view
            self.cluster_visible_counts[i]=int(np.count_nonzero(mask))
            if np.any(mask):
                delta=delta[mask]
                d=d[mask]
                coord=camera+delta/scale*np.minimum(1.,6000./np.maximum(d/scale,1.e-12))[:,None]
                color=adapted_star_colors(population.colors[:count][mask],limit)*bright[mask,None]
                points.fill(coord,color)
                self.visible[i]=True
                brightness[i]=0.
            elif distance[i]>c.radius[i]:
                self.visible[i]=brightness[i]>0.
            else:
                brightness[i]=0.
        color=np.tile((.82,.83,.85),(len(c.targets),1))*brightness[:,None]
        color[c.mode=="black"]=0.
        self.visible|=np.any(color*255>=1.,axis=1)
        coords[~self.visible]=camera
        self.points.fill(coords,color)
        return scene_peak
