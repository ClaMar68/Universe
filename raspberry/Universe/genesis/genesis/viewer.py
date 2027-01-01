from math import hypot, sin, cos, radians, tan, floor, pi
import numpy as np
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    Fog, Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
    GeomVertexWriter, TextNode, Texture, PNMImage, loadPrcFileData,
)
from .terrain import Terrain, _hash


def mesh_node(name,vertices,colors,texture=False):
    rows,cols = vertices.shape[:2]
    data = GeomVertexData(name,GeomVertexFormat.getV3c4t2() if texture else GeomVertexFormat.getV3c4(),Geom.UHStatic)
    data.setNumRows(rows*cols)
    pos = GeomVertexWriter(data,"vertex")
    col = GeomVertexWriter(data,"color")
    uv = GeomVertexWriter(data,"texcoord") if texture else None
    for point,color in zip(vertices.reshape(-1,3),colors.reshape(-1,3)):
        pos.addData3f(*point)
        col.addData4f(*color,1.)
        if uv is not None:
            uv.addData2f(point[0]*22.,point[1]*22.)
    triangles = GeomTriangles(Geom.UHStatic)
    if rows*cols>65535:
        triangles.setIndexType(Geom.NTUint32)
    for y in range(rows-1):
        for x in range(cols-1):
            a = y*cols+x
            triangles.addVertices(a,a+cols,a+1)
            triangles.addVertices(a+1,a+cols,a+cols+1)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def quads_node(name,quads,colors):
    data = GeomVertexData(name,GeomVertexFormat.getV3c4(),Geom.UHStatic)
    data.setNumRows(len(quads)*4)
    point = GeomVertexWriter(data,"vertex")
    color = GeomVertexWriter(data,"color")
    tri = GeomTriangles(Geom.UHStatic)
    if len(quads)*4>65535:
        tri.setIndexType(Geom.NTUint32)
    for i,(quad,rgb) in enumerate(zip(quads,colors)):
        for vertex in quad:
            point.addData3f(*vertex)
            color.addData4f(*rgb,1.)
        k=i*4
        tri.addVertices(k,k+1,k+2)
        tri.addVertices(k,k+2,k+3)
    tri.closePrimitive()
    geom=Geom(data)
    geom.addPrimitive(tri)
    node=GeomNode(name)
    node.addGeom(geom)
    return node


def ground_texture():
    size=128
    rng=np.random.default_rng(413)
    texture=np.zeros((size,size))
    for scale,weight in ((1,.24),(4,.32),(12,.25),(32,.19)):
        values=rng.random((size,size))
        for _ in range(scale):
            values=(values+np.roll(values,1,0)+np.roll(values,-1,0)+np.roll(values,1,1)+np.roll(values,-1,1))/5
        texture+=weight*(values-values.mean())/max(values.std(),.001)
    values=np.clip(.86+.16*texture,.49,1.)
    image=PNMImage(size,size,3)
    for y in range(size):
        for x in range(size):
            image.setXel(x,y,*([float(values[y,x])]*3))
    result=Texture("ground-detail")
    result.load(image)
    result.setWrapU(Texture.WMRepeat)
    result.setWrapV(Texture.WMRepeat)
    result.setMinfilter(Texture.FTLinearMipmapLinear)
    result.setMagfilter(Texture.FTLinear)
    return result


def vegetation_node(t,x,y,active):
    spacing=.032
    center_x,center_y=floor(x/.7)*.7+.35,floor(y/.7)*.7+.35
    radius=1.65
    xs=np.arange(floor((center_x-radius)/spacing),floor((center_x+radius)/spacing)+1)
    ys=np.arange(floor((center_y-radius)/spacing),floor((center_y+radius)/spacing)+1)
    ix,iy=np.meshgrid(xs,ys)
    px=(ix+.18+.64*_hash(ix,iy,t.seed+424))*spacing
    py=(iy+.18+.64*_hash(ix,iy,t.seed+425))*spacing
    gx,gy=t.grid(px,py)
    valid=(gx>=0)&(gy>=0)&(gx<t.w-1)&(gy<t.h-1)
    mx,my=np.clip(np.floor(gx+.5).astype(int),0,t.w-1),np.clip(np.floor(gy+.5).astype(int),0,t.h-1)
    biome=t.biome[my,mx]
    densities=np.asarray([0,0,.035,.80,.24,.009,.12,.005,0,.006])
    valid&=_hash(ix,iy,t.seed+441)<densities[biome]
    valid&=((px-center_x)**2+(py-center_y)**2)<radius**2
    px,py,ix,iy,biome=(a[valid][:7500] for a in (px,py,ix,iy,biome))
    gridx,gridy=t.grid(px,py)
    subdivisions=np.ones(len(px),dtype=int)
    for chunk,sub in active.items():
        if sub>1:
            subdivisions[(gridx>=chunk.x0)&(gridx<chunk.x1)&(gridy>=chunk.y0)&(gridy<chunk.y1)]=sub
    heights=np.empty(len(px))
    for sub in (1,4,16,32):
        selected=subdivisions==sub
        heights[selected]=t.rendered_height_m(px[selected],py[selected],sub)/1000.
    heights_rand=_hash(ix,iy,t.seed+551)
    width_rand=_hash(ix,iy,t.seed+552)
    tint_rand=_hash(ix,iy,t.seed+553)
    coord=list(zip(px,py,heights,biome,heights_rand,width_rand,tint_rand))
    data=GeomVertexData("illustrative-vegetation",GeomVertexFormat.getV3c4(),Geom.UHStatic)
    pos=GeomVertexWriter(data,"vertex")
    color=GeomVertexWriter(data,"color")
    tri=GeomTriangles(Geom.UHStatic)
    tri.setIndexType(Geom.NTUint32)
    count=0
    directions=[(cos(2*pi*k/7),sin(2*pi*k/7)) for k in range(7)]
    def emit(point,rgb):
        nonlocal count
        index=count
        count+=1
        pos.addData3f(*point)
        color.addData4f(*rgb,1.)
        return index
    for px,py,z,b,height_rand,width_rand,shade_rand in coord:
        height=.010+.016*height_rand
        radius_tree=height*(.18+.16*width_rand)
        bark=(.26,.20,.13)
        trunk_r=height*.022
        root=count
        for level in (z-.001,z+height*.65):
            for dx,dy in directions:
                emit((px+dx*trunk_r,py+dy*trunk_r,level),bark)
        for k in range(7):
            j=(k+1)%7
            tri.addVertices(root+k,root+j,root+7+j)
            tri.addVertices(root+k,root+7+j,root+7+k)
        base=(.18,.34,.12) if b==3 else (.31,.39,.17)
        tint=.77+.37*shade_rand
        bottom=emit((px,py,z+height*.32),tuple(c*.65*tint for c in base))
        ring1=count
        for k,(dx,dy) in enumerate(directions):
            shade=.69+.24*dx+.15*dy
            emit((px+dx*radius_tree,py+dy*radius_tree,z+height*.56),tuple(max(0,min(1,c*shade*tint)) for c in base))
        ring2=count
        for k,(dx,dy) in enumerate(directions):
            shade=.95+.2*dx+.12*dy
            emit((px+dx*radius_tree*.67,py+dy*radius_tree*.67,z+height*.84),tuple(max(0,min(1,c*shade*tint)) for c in base))
        top=emit((px,py,z+height),tuple(min(1,c*1.23*tint) for c in base))
        for k in range(7):
            j=(k+1)%7
            tri.addVertices(bottom,ring1+j,ring1+k)
            tri.addVertices(ring1+k,ring1+j,ring2+j)
            tri.addVertices(ring1+k,ring2+j,ring2+k)
            tri.addVertices(ring2+k,ring2+j,top)
    tri.closePrimitive()
    geom=Geom(data)
    geom.addPrimitive(tri)
    node=GeomNode("vegetation-visual-only")
    node.addGeom(geom)
    return node,len(coord)


from .raspi_profile import configure_graphics, limit_graphics


class ContinentViewer(ShowBase):
    def __init__(self,world):
        configure_graphics("Genesis Raspberry | Continent observer 3D")
        super().__init__()
        limit_graphics()
        self.disableMouse()
        self.world=world
        self.terrain=Terrain(world)
        self.camLens.setFov(78)
        self.scene=self.render.attachNewNode("genesis-continent")
        self.scene.setLightOff()
        self.nodes={}
        self.base_nodes={}
        self.active={}
        self.ground_texture=ground_texture()
        self.vegetation=None
        self.vegetation_key=None
        self._create_terrain()
        self._create_water()
        self.fog=Fog("regional-haze")
        self.scene.setFog(self.fog)
        self.text=OnscreenText(text="",parent=self.a2dTopLeft,pos=(.045,-.065),scale=.044,
                              fg=(.96,.97,.94,1),shadow=(0,0,0,.92),align=TextNode.ALeft,mayChange=True)
        self.info=OnscreenText(text="",parent=self.a2dTopLeft,pos=(.045,-.125),scale=.032,
                              fg=(.94,.97,.95,1),shadow=(0,0,0,.92),align=TextNode.ALeft,mayChange=True)
        self.help=OnscreenText(text="WASD fly | Q/E lower/raise | Arrows look | Wheel / +/- speed\nHome overview | G start region | M mountains | B lake | V near ground | H HUD | Esc",
                              parent=self.a2dBottomLeft,pos=(.045,.087),scale=.028,
                              fg=(.96,.97,.94,1),shadow=(0,0,0,.92),align=TextNode.ALeft)
        self.keys=set()
        self.speed_factor=1.
        self.hud=True
        self.heading=0.
        self.pitch=-45.
        self.last_lod=-100.
        self.last_info=-100.
        self.home()
        self._bind()
        self.taskMgr.add(self.update,"genesis-observer")
        print("Genesis 3D observer ready | read-only terrain and water | no population",flush=True)

    def _create_terrain(self):
        for chunk in self.terrain.chunks:
            v,c=self.terrain.mesh(chunk,1)
            node=self.scene.attachNewNode(mesh_node("terrain",v,c,True))
            node.setTexture(self.ground_texture,1)
            self.base_nodes[chunk]=node
            self.active[chunk]=1

    def _create_water(self):
        t=self.terrain
        gx,gy=np.meshgrid(np.arange(t.w),np.arange(t.h))
        xx,yy=t.coordinates(gx,gy)
        depth=np.clip(-t.elevation/2800.,0.,1.)
        deep=np.asarray((.06,.17,.24))
        shallow=np.asarray((.19,.43,.49))
        ocean_color=shallow[None,None,:]*(1-depth[...,None])+deep[None,None,:]*depth[...,None]
        ocean_vertices=np.stack((xx,yy,np.zeros_like(xx)+.0001),axis=-1)
        ocean=self.scene.attachNewNode(mesh_node("ocean",ocean_vertices,ocean_color))
        ocean.setLightOff()
        quads=[]
        colors=[]
        half=t.cell/2
        for i,surface in enumerate(self.world["water_surface"]):
            if surface is None:
                continue
            x,y=t.coordinates(i%t.w,i//t.w)
            z=(surface+.35)/1000.
            quads.append(((x-half,y-half,z),(x+half,y-half,z),(x+half,y+half,z),(x-half,y+half,z)))
            colors.append((.29,.49,.52))
        if quads:
            self.scene.attachNewNode(quads_node("lake-surfaces",quads,colors))
        quads=[]
        colors=[]
        for i,is_river in enumerate(self.world["river"]):
            j=self.world["downstream"][i]
            if not is_river or j<0:
                continue
            ax,ay=t.coordinates(i%t.w,i//t.w)
            bx,by=t.coordinates(j%t.w,j//t.w)
            length=hypot(bx-ax,by-ay)
            if length<=0:
                continue
            halfwidth=min(.140,max(.004,.006*self.world["flow"][i]**.45))/2
            nx,ny=-(by-ay)/length*halfwidth,(bx-ax)/length*halfwidth
            for k in range(8):
                r0,r1=k/8,(k+1)/8
                a=(ax+(bx-ax)*r0,ay+(by-ay)*r0)
                b=(ax+(bx-ax)*r1,ay+(by-ay)*r1)
                za=(t.visible_surface_at(*a)+1.2)/1000
                zb=(t.visible_surface_at(*b)+1.2)/1000
                quads.append(((a[0]-nx,a[1]-ny,za),(b[0]-nx,b[1]-ny,zb),
                              (b[0]+nx,b[1]+ny,zb),(a[0]+nx,a[1]+ny,za)))
                colors.append((.27,.46,.49))
        if quads:
            node=self.scene.attachNewNode(quads_node("river-indicators",quads,colors))
            node.setTwoSided(True)
            node.setDepthOffset(1)

    def _bind(self):
        for key in ("w","a","s","d","q","e","arrow_left","arrow_right","arrow_up","arrow_down"):
            self.accept(key,self._key,[key,True])
            self.accept(key+"-up",self._key,[key,False])
        for key in ("wheel_up","+","equal"):
            self.accept(key,self._speed,[1.6])
        for key in ("wheel_down","-"):
            self.accept(key,self._speed,[1/1.6])
        self.accept("home",self.home)
        self.accept("g",self.start)
        self.accept("v",self.near_ground)
        self.accept("m",self.mountains)
        self.accept("b",self.lake)
        self.accept("h",self._hud)
        self.accept("escape",self.userExit)

    def _key(self,key,down):
        if down:self.keys.add(key)
        else:self.keys.discard(key)

    def _speed(self,factor):
        self.speed_factor=max(.02,min(180.,self.speed_factor*factor))

    def _hud(self):
        self.hud=not self.hud
        for label in (self.text,self.info,self.help):
            label.show() if self.hud else label.hide()

    def home(self):
        self.last_lod=self.last_info=-100.
        ex,ey=self.terrain.extent_km
        self.heading=0.
        self.pitch=-89.
        fov=self.camLens.getFov()
        distance=max(ex/(2*tan(radians(fov[0]/2))),ey/(2*tan(radians(fov[1]/2))))*1.15
        self.camera.setPos(0.,0.,distance)
        self.camera.setHpr(self.heading,self.pitch,0.)
        self.speed_factor=1.

    def start(self):
        self.last_lod=self.last_info=-100.
        t=self.terrain
        i=self.world["meta"]["start"]
        x,y=t.coordinates(i%t.w,i//t.w)
        self.camera.setPos(x,y,t.visible_surface_at(x,y)/1000+8.)
        self.heading=-70.
        self.pitch=-18.
        self.camera.setHpr(self.heading,self.pitch,0.)
        self.speed_factor=1.

    def _scenic_point(self,i,distance,above):
        self.last_lod=self.last_info=-100.
        x,y=self.terrain.coordinates(i%self.terrain.w,i//self.terrain.w)
        ex,ey=self.terrain.extent_km
        cx=max(-ex/2,min(ex/2,float(x)-distance*.65))
        cy=max(-ey/2,min(ey/2,float(y)-distance))
        surface=self.terrain.visible_surface_at(x,y)/1000.
        camera_height=max(surface+above,self.terrain.visible_surface_at(cx,cy)/1000.+above)
        self.camera.setPos(cx,cy,camera_height)
        self.camera.lookAt(float(x),float(y),surface)
        self.heading=float(self.camera.getH())
        self.pitch=float(self.camera.getP())
        self.speed_factor=1.

    def mountains(self):
        self._scenic_point(int(np.argmax(self.terrain.elevation)),16.,8.)

    def lake(self):
        candidates=[(self.world["flow"][i],i) for i,b in enumerate(self.world["biome"]) if b==1]
        if candidates:
            self._scenic_point(max(candidates)[1],12.,6.)

    def near_ground(self):
        self.last_lod=self.last_info=-100.
        x,y,_=self.camera.getPos()
        z=self.terrain.visible_surface_at(x,y)/1000
        self.camera.setZ(z+.20)
        self.pitch=-6.
        self.camera.setHpr(self.heading,self.pitch,0.)
        self.speed_factor=1.

    def _update_lod(self,x,y,altitude):
        chosen=self.terrain.chunk_at(x,y)
        desired={chunk:self.terrain.lod(chunk,x,y,altitude) for chunk in self.terrain.chunks}
        upgrades=sorted((chunk for chunk in self.terrain.chunks if desired[chunk]>1 and self.active[chunk]!=desired[chunk]),
                        key=lambda chunk:(chunk!=chosen,hypot(chunk.x0-chosen.x0,chunk.y0-chosen.y0)))
        for chunk,old in list(self.active.items()):
            if old>1 and desired[chunk]!=old:
                self.nodes.pop(chunk).removeNode()
                self.base_nodes[chunk].show()
                self.active[chunk]=1
        for chunk in upgrades[:2]:
            if self.active[chunk]==desired[chunk]:
                continue
            vertices,colors=self.terrain.mesh(chunk,desired[chunk])
            node=self.scene.attachNewNode(mesh_node("terrain-refined",vertices,colors,True))
            node.setTexture(self.ground_texture,1)
            self.nodes[chunk]=node
            self.base_nodes[chunk].hide()
            self.active[chunk]=desired[chunk]

    def _update_vegetation(self,x,y,altitude):
        if altitude>1.3:
            if self.vegetation is not None:
                self.vegetation.removeNode()
                self.vegetation=None
                self.vegetation_key=None
            return
        key=(floor(x/.7),floor(y/.7),tuple((chunk,self.active[chunk]) for chunk in self.active
              if self.active[chunk]>1))
        if key==self.vegetation_key:
            return
        if self.vegetation is not None:
            self.vegetation.removeNode()
        node,count=vegetation_node(self.terrain,x,y,self.active)
        self.vegetation=self.scene.attachNewNode(node)
        self.vegetation.setTwoSided(True)
        self.vegetation_key=key

    def _atmosphere(self,altitude):
        blend=max(0.,min(1.,altitude/120.))
        sky=(.50-.42*blend,.65-.51*blend,.76-.55*blend)
        self.setBackgroundColor(*sky,1.)
        haze=(.61-.40*blend,.69-.41*blend,.73-.39*blend)
        self.fog.setColor(*haze)
        self.fog.setExpDensity(.00011+.0045*(1-blend)**3)
        near=max(.0006,min(20.,altitude*.0025))
        self.camLens.setNearFar(near, max(self.terrain.extent_km)*3+altitude*2+30)

    def destroy(self):
        if hasattr(self,"taskMgr"):
            self.taskMgr.remove("genesis-observer")
        super().destroy()

    def movement_speed(self,altitude):
        return max(.0015,min(300.,.10*altitude))*self.speed_factor

    def update(self,task):
        dt=min(.10,max(0.,globalClock.getDt()))
        x,y,z=self.camera.getPos()
        altitude=max(.005,z-self.terrain.visible_surface_at(x,y)/1000)
        rotation=55*dt
        self.heading+=rotation*(("arrow_left" in self.keys)-("arrow_right" in self.keys))
        self.pitch=max(-89.,min(88.,self.pitch+rotation*(("arrow_up" in self.keys)-("arrow_down" in self.keys))))
        forward=("w" in self.keys)-("s" in self.keys)
        lateral=("d" in self.keys)-("a" in self.keys)
        vertical=("e" in self.keys)-("q" in self.keys)
        heading=radians(self.heading)
        speed=self.movement_speed(altitude)
        if forward or lateral or vertical:
            length=max(1.,hypot(forward,lateral,vertical))
            x+=dt*speed*(lateral*cos(heading)-forward*sin(heading))/length
            y+=dt*speed*(forward*cos(heading)+lateral*sin(heading))/length
            z+=dt*speed*vertical/length
        ex,ey=self.terrain.extent_km
        x=max(-ex/2,min(ex/2,x))
        y=max(-ey/2,min(ey/2,y))
        chunk=self.terrain.chunk_at(x,y)
        ground=max(self.terrain.visible_surface_at(x,y),float(self.terrain.rendered_height_m(x,y,self.active[chunk])))/1000
        z=max(ground+.005,min(z,max(ex,ey)*2.5))
        self.camera.setPos(x,y,z)
        self.camera.setHpr(self.heading,self.pitch,0.)
        altitude=z-ground
        if task.time-self.last_lod>.13:
            self.last_lod=task.time
            self._update_lod(x,y,altitude)
            self._update_vegetation(x,y,altitude)
        if task.time-self.last_info>.12:
            self.last_info=task.time
            self._atmosphere(altitude)
            i=self.terrain.cell_index(x,y)
            biome=self.world["biome_names"][self.world["biome"][i]]
            height_text=f"{altitude*1000:.0f} m" if altitude<2 else f"{altitude:.1f} km"
            subdivision=self.active[self.terrain.chunk_at(x,y)]
            self.text.setText("GENESIS / CONTINENT 01")
            self.info.setText(f"Observer | {biome}\nX {x:+.2f} km   Y {y:+.2f} km   Clearance {height_text}\n"
                              f"Speed {speed*1000:,.0f} m/s   Terrain mesh {self.terrain.cell*1000/subdivision:,.0f} m\n"
                              f"Seed {self.world['meta']['seed']} | world {self.world['meta']['fingerprint'][:10]} | no population")
        return task.cont
