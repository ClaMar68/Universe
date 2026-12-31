from math import hypot, sin, cos, radians, pi
from time import perf_counter
import numpy as np
from panda3d.core import WindowProperties, TextNode, ClockObject, LineSegs, TransparencyAttrib, GeomNode, Point2, Point3, ConfigVariableDouble
from direct.gui.OnscreenText import OnscreenText

from .ecosystem_viewer import EcosystemViewer, EcosystemWorker, SPEEDS
from .inhabitant import archaic_adam, archaic_eva, eye_start
from .inhabitant_viewer import person_geometry, skin_shader, SceneryBatch
from .population import Population, VERSION, COMMUNITY_RADIUS, population_directory, next_living_index
from .solar import DAY_SECONDS, sun_state
from .local_weather import SUMMER_START, FIRE_CELL
from .material_viewer import MaterialVisual, material_geometry, wrap_geometry
from .materials import SUBSTANCES
from .population_hud import resident_snapshot, resident_panels, nearest_resident
from .hud_layout import fit_panel


class PopulationWorker(EcosystemWorker):
    calendar_offset_days=SUMMER_START
    habitat_radius=COMMUNITY_RADIUS

    def __init__(self,world,output,days,seed):
        super().__init__(world,output,days,seed)
        self.population=Population(self.model,community=True)
        self.directory=population_directory(output)
        self.human_frame=self.population.frame()
        self.resident_frame=(self.human_frame,tuple(resident_snapshot(self.population,p) for p in self.population.people))
        self.progress_frame=self.population.progress()
        self.cache_frame=()
        self.material_frame=self.population.materials.frame()
        self.material_fire_frame=()
        self.wildlife_frame=self.model.wildlife.frame(0.)
        self.speed_index=0
        self.speed_revision=0
        self.cancel_day=False
        self.weather_frame=self.population.weather.frame(0.)
        self.burned_sites=()
        self.paused=True

    def faster(self):
        with self.condition:
            self.speed_index=(self.speed_index+1)%len(SPEEDS)
            self.speed_revision+=1
            self.condition.notify_all()

    def realtime(self):
        with self.condition:
            self.speed_index=0
            self.speed_revision+=1
            self.cancel_day=True
            self.once=False
            self.paused=False
            self.condition.notify_all()

    def _publish(self,second):
        self.human_frame=self.population.frame(second)
        self.resident_frame=(self.human_frame,tuple(resident_snapshot(self.population,p) for p in self.population.people))
        self.cache_frame=tuple((self.population.nav.xy(cell),float(stock.sum())) for cell,stock in self.population.cache.items()
                               if stock.sum()>.001)
        self.material_frame=self.population.materials.frame()
        self.material_fire_frame=self.population.weather.material_fires
        self.plant_frame=self.model.wildlife.plant_frame()
        self.wildlife_frame=self.model.wildlife.frame(second)
        self.weather_frame=self.population.weather.frame(second)
        self.burned_sites=tuple(sorted(self.population.weather.burned_sites))
        self.progress_frame=self.population.progress()
        self.clock=(self.model.day,second/DAY_SECONDS)

    def _run(self):
        started=last=published=perf_counter()
        published_time=0.
        backlog=0.
        second=0.
        one_day=False
        revision=self.speed_revision
        try:
            while self.model.day<self.days and not self.population.all_dead:
                with self.condition:
                    if self.paused and not self.once and not one_day:
                        self.condition.wait_for(lambda:self.stopping or not self.paused or self.once)
                        last=perf_counter()
                        backlog=0.
                    if self.stopping:
                        break
                    if self.cancel_day:
                        self.cancel_day=False
                        one_day=False
                    if revision!=self.speed_revision:
                        revision=self.speed_revision
                        last=perf_counter()
                        backlog=0.
                    if self.once:
                        self.once=False
                        one_day=True
                    rate=SPEEDS[self.speed_index]
                now=perf_counter()
                backlog=min(DAY_SECONDS,backlog+max(0.,now-last)*rate)
                last=now
                amount=min(DAY_SECONDS-second,600.,DAY_SECONDS if one_day else backlog)
                backlog=max(0.,backlog-amount)
                if amount>0.:
                    target=second+amount
                    self.population.advance(target)
                    second=self.population.frame_time
                    self._publish(second)
                    if self.population.all_dead:
                        break
                    if second>=DAY_SECONDS-1e-8:
                        self.model.step()
                        self.population.new_day()
                        second=0.
                        self.snapshot=self.model.snapshot()
                        self._publish(second)
                        if one_day:
                            one_day=False
                            backlog=0.
                            with self.condition:
                                self.paused=True
                    now=perf_counter()
                    if now-published>.25:
                        absolute=self.model.day+second/DAY_SECONDS
                        self.actual_rate=(absolute-published_time)/max(.001,now-published)
                        published, published_time=now,absolute
                with self.condition:
                    if not self.stopping and not one_day:
                        self.condition.wait(timeout=.025 if rate<=3600 else .001)
            self._publish(second)
            self.snapshot=self.model.snapshot()
        except Exception as error:
            import traceback
            self.error=str(error)
            traceback.print_exc()
        finally:
            self.elapsed=perf_counter()-started
            try:
                self.path=self.population.save(self.directory,self.elapsed)
                print("Final observation:",self.path,flush=True)
            except Exception as error:
                self.error=(self.error+"; " if self.error else "")+str(error)
            self.done=True


def prepare_people():
    result=[]
    for mesh in (archaic_adam(),archaic_eva()):
        threshold=float(mesh.vertices[eye_start(mesh):,1].mean())-.125
        neutral=mesh.pose()
        posing=[neutral]+[mesh.pose(2*pi*i/8,walking=True) for i in range(8)]
        posing.extend((mesh.pose(signaling=True),mesh.pose(sitting=True)))
        posing.extend((mesh.pose(activity="inspect"),mesh.pose(activity="strike",phase=pi/2),
                       mesh.pose(activity="strike",phase=-pi/2),mesh.pose(activity="eat"),mesh.pose(activity="reach")))
        result.append((tuple(person_geometry(mesh,pose,threshold)[0] for pose in posing),
                       float(neutral[:,2].max()-neutral[:,2].min())*.5,
                       max(.07,-float(neutral[:,1].min())+.07)))
    return result


def prepare_child(height,variant):
    poses=[]
    for i in range(16):
        batch=SceneryBatch()
        rng=np.random.default_rng(900+variant)
        skin=(.62,.45,.32) if variant==0 else (.53,.37,.26)
        tunic=(.36,.40,.48) if variant==0 else (.47,.35,.27)
        trousers=(.22,.25,.29)
        h=height
        head=.105*h
        batch.ellipsoid((0,0,.865*h),(head,head*.83,head*1.03),skin,rng,14,9,.025)
        batch.ellipsoid((0,-.013*h,.935*h),(head*1.03,head*.88,head*.60),(.14,.105,.075),rng,12,7,.035)
        for side in (-1,1):
            batch.ellipsoid((side*.034*h,.079*h,.884*h),(.012*h,.006*h,.008*h),(.18,.15,.12),rng,7,5,.0)
        batch.ellipsoid((0,.086*h,.854*h),(.014*h,.012*h,.014*h),skin,rng,8,5,.01)
        batch.ellipsoid((0,0,.603*h),(.119*h,.084*h,.181*h),tunic,rng,13,8,.025)
        batch.ellipsoid((0,0,.448*h),(.112*h,.081*h,.063*h),trousers,rng,12,6,.01)
        swing=.115*h*sin((i-1)*pi/4) if 1<=i<=8 else 0.
        for side in (-1,1):
            knee=(side*.066*h,side*swing*.45,.245*h)
            foot=(side*.069*h,side*swing,.045*h)
            batch.tube((side*.060*h,0,.46*h),knee,.054*h,.045*h,trousers,10)
            batch.tube(knee,foot,.045*h,.035*h,trousers,10)
            batch.ellipsoid((foot[0],foot[1]+.027*h,.035*h),(.044*h,.070*h,.035*h),(.25,.21,.17),rng,10,6,.03)
            shoulder=(side*.103*h,0,.714*h)
            elbow=(side*.147*h,-side*swing*.6,.54*h)
            hand=(side*.155*h,-side*swing,.427*h)
            if i>=9 and i!=10:
                elbow=(side*.145*h,.072*h,.62*h)
                hand=(side*.095*h,.16*h,.69*h if i!=15 else .49*h)
            batch.tube(shoulder,elbow,.046*h,.037*h,tunic,10)
            batch.tube(elbow,hand,.031*h,.027*h,tunic,10)
            batch.ellipsoid(hand,(.028*h,.025*h,.04*h),skin,rng,10,6,.02)
        poses.append((batch.node("clothed child"),GeomNode("empty")))
    return tuple(poses),height*.5,.12*height


class HumanVisual:
    shared_wrap=None
    shared_hand=None

    def __init__(self,parent,name,data,child=False,scale=1.):
        self.node=parent.attachNewNode(name)
        self.node.setTwoSided(True)
        if child:
            self.node.setShaderOff()
        else:
            self.node.setShader(skin_shader())
            self.node.setShaderInput("worldSun",0.,0.,1.)
        self.node.setScale(scale)
        self.child=child
        poses,self.half_length,self.clearance=data
        self.poses=[]
        for body,head in poses:
            node=self.node.attachNewNode("pose")
            node.attachNewNode(body.makeCopy())
            node.attachNewNode(head.makeCopy())
            node.hide()
            self.poses.append(node)
        self.poses[0].show()
        self.index=0
        self.accessory=self.node.attachNewNode("physical coverings and carried objects")
        self.accessory.setShaderOff(10)
        self.covering=None
        self.covering_kind=("",0.)
        self.hand_nodes=[]
        self.hand_kinds=()
        if HumanVisual.shared_wrap is None:
            HumanVisual.shared_wrap={(k,area):wrap_geometry(k,area) for k,v in SUBSTANCES.items() if v.flexibility>.5 and k!="meat" for area in (.12,.32,.60,1.)}
            HumanVisual.shared_hand={k:material_geometry(k) for k in SUBSTANCES if k!="carcass"}
        self.wrap_mesh=HumanVisual.shared_wrap
        self.hand_mesh=HumanVisual.shared_hand
        if child:
            self.accessory.setScale((self.half_length*2)/1.7)
        b=SceneryBatch()
        b.tube((0,0,.03),(0,0,.22),.048,.002,(1.,.51,.10),6)
        self.hand_flame=b.node("burning held material")

    def update(self,frame,region,time_seconds,vector,offset=(0.,0.)):
        x,y=frame.x+offset[0],frame.y+offset[1]
        z=float(region.ground(x,y))
        self.node.setShaderInput("worldSun",*vector)
        self.node.setHpr(frame.heading,0.,0.)
        index=0
        if not frame.alive or frame.sleeping:
            self.node.setP(90.)
            a=radians(frame.heading)
            self.node.setPos(x-sin(a)*self.half_length,y+cos(a)*self.half_length,z+self.clearance)
        else:
            self.node.setPos(x,y,z)
            if frame.moving:
                index=1+int(time_seconds*10)%8
            elif frame.action in ("signal","bond_offer","offspring_offer"):
                index=9
            elif frame.action=="rest":
                index=10
            elif frame.action in ("strike_material","scrape_material"):
                index=12+int(time_seconds*2)%2
            elif frame.action in ("eat","drink","taste_material"):
                index=14
            elif frame.action in ("gather","drop","pick_material","put_material","share_food"):
                index=15
            elif frame.action in ("watch","wrap_material","unwrap_material","heat_material"):
                index=11
            if frame.action in ("turn_left","turn_right","orient","watch") and not frame.moving:
                self.node.setH(frame.heading+5.*sin(time_seconds*1.1))
        if index!=self.index:
            self.poses[self.index].hide()
            self.poses[index].show()
            self.index=index
        area=min((.12,.32,.60,1.),key=lambda level:abs(level-frame.wrapped_area)) if frame.wrapped_material else 0.
        cover_key=(frame.wrapped_material,area)
        if cover_key!=self.covering_kind:
            if self.covering is not None:
                self.covering.removeNode()
            self.covering_kind=cover_key
            self.covering=None
            if cover_key in self.wrap_mesh:
                self.covering=self.accessory.attachNewNode(self.wrap_mesh[cover_key].makeCopy())
                self.covering.setTwoSided(True)
        if frame.material_hands!=self.hand_kinds:
            for node in self.hand_nodes:
                node.removeNode()
            self.hand_nodes=[]
            self.hand_kinds=frame.material_hands
            for i,(kind,fire) in enumerate(frame.material_hands):
                node=self.accessory.attachNewNode("carried "+kind)
                node.setPos((-.42 if i==0 else .42),.04,.78)
                node.setScale(.75)
                node.attachNewNode(self.hand_mesh[kind].makeCopy()).setTwoSided(True)
                if fire:
                    flame=node.attachNewNode(self.hand_flame.makeCopy())
                    flame.setColorScaleOff(10)
                self.hand_nodes.append(node)
        if frame.shivering and not frame.sleeping and frame.alive:
            self.node.setR(.5*sin(time_seconds*23.))
        else:
            self.node.setR(0.)


class WeatherVisual:
    def __init__(self,parent,region):
        self.parent=parent
        self.region=region
        self.root=parent.attachNewNode("weather and wildfire")
        self.root.setLightOff()
        self.flames=self.root.attachNewNode("emissive flames")
        self.flames.setColorScaleOff(10)
        self.smoke=self.root.attachNewNode("smoke columns")
        self.scars=self.root.attachNewNode("burned ground")
        self.bolts=self.root.attachNewNode("lightning")
        self.bolts.setColorScaleOff(10)
        self.rain=self.root.attachNewNode("rain")
        self.rain.setColorScaleOff(10)
        self.rain.setTransparency(TransparencyAttrib.MAlpha)
        self.last_char=()
        self.last_fires=()
        self.nodes={}
        self.last_flash=None
        rng=np.random.default_rng(5152)
        self.flame_models=[]
        for variant in range(3):
            batch=SceneryBatch()
            for j in range(11):
                x,y=rng.uniform(-2.8,2.8,2)
                h=float(rng.uniform(.6,2.4))
                r=float(rng.uniform(.16,.42))
                bend=rng.uniform(-.35,.35,2)
                batch.tube((x,y,.04),(x+bend[0]*.5,y+bend[1]*.5,h*.43),r,r*.50,(1.,.34,.045),6)
                batch.tube((x+bend[0]*.5,y+bend[1]*.5,h*.43),(x+bend[0],y+bend[1],h),r*.50,.01,(1.,.62,.12),6)
                batch.ellipsoid((x,y,h*.18),(r*.55,r*.55,h*.29),(1.,.88,.37),rng,7,5,.12)
            self.flame_models.append(batch.node("flame tongues"))
        batch=SceneryBatch()
        batch.ellipsoid((0,0,0),(1,1,1.3),(.22,.22,.21),rng,12,8,.28)
        self.smoke_model=batch.node("smoke volume")
        self.rain_offsets=rng.uniform((-12,-12,0),(12,12,12),(420,3))
        self.rain_tick=-1

    def update(self,frame,second,camera):
        wanted={(x,y):intensity for x,y,intensity in frame.fires}
        for key in list(self.nodes):
            if key not in wanted:
                flame,puffs=self.nodes.pop(key)
                flame.removeNode()
                for puff in puffs:
                    puff.removeNode()
        for (x,y),intensity in wanted.items():
            z=float(self.region.ground(x,y))
            if (x,y) not in self.nodes:
                v=int(abs(x*11+y*7))%3
                flame=self.flames.attachNewNode(self.flame_models[v].copySubgraph())
                flame.setTwoSided(True)
                puffs=[]
                for j in range(6):
                    puff=self.smoke.attachNewNode(self.smoke_model.copySubgraph())
                    puff.setTransparency(TransparencyAttrib.MAlpha)
                    puff.setDepthWrite(False)
                    puffs.append(puff)
                self.nodes[x,y]=(flame,puffs)
            flame,puffs=self.nodes[x,y]
            flame.setPos(x,y,z+.08)
            flame.setScale(1.,1.,max(.35,intensity*(1.15+.22*sin(second*11+x))))
            for j,puff in enumerate(puffs):
                age=(j*2.7+second*.46)%16.
                drift=age*.46
                puff.setPos(x+frame.wind[0]*drift*.48,y+frame.wind[1]*drift*.48,z+1.5+age*.9)
                puff.setScale(1.1+age*.24)
                puff.setColorScale(.76,.76,.76,max(.025,.34*(1-age/16)*intensity))
        if frame.charred!=self.last_char:
            new=set(frame.charred)-set(self.last_char)
            self.last_char=frame.charred
            batch=SceneryBatch()
            for x,y in new:
                half=FIRE_CELL*.5
                q=[]
                for dx,dy in ((-half,-half),(half,-half),(half,half),(-half,half)):
                    xx,yy=x+dx,y+dy
                    q.append(batch.vertex((xx,yy,float(self.region.ground(xx,yy))+.055),(.12,.10,.075)))
                batch.faces.extend(((q[0],q[1],q[2]),(q[0],q[2],q[3])))
            if new:
                self.scars.attachNewNode(batch.node("scorched litter")).setTwoSided(True)
        if frame.flash!=self.last_flash:
            self.bolts.getChildren().detach()
            self.last_flash=frame.flash
            if frame.flash:
                stamp,x,y=frame.flash
                rng=np.random.default_rng(int(stamp)+int(x+1000)*997+int(y+1000))
                z=float(self.region.ground(x,y))
                lines=LineSegs("cloud to ground discharge")
                lines.setThickness(2.5)
                lines.setColor(.82,.88,1.,1.)
                lines.moveTo(x,y,z)
                for j in range(1,13):
                    lines.drawTo(x+float(rng.uniform(-8,8))+j*1.1,y+float(rng.uniform(-8,8)),z+j*13.)
                self.bolts.attachNewNode(lines.create())
        tick=int(perf_counter()*16)
        if tick!=self.rain_tick:
            self.rain_tick=tick
            self.rain.getChildren().detach()
            if frame.rain>.05:
                cx,cy,cz=map(float,camera.getPos(self.parent))
                if not self.region.cave_walkable(cx,cy):
                    lines=LineSegs("falling rain")
                    lines.setThickness(1.)
                    lines.setColor(.65,.73,.81,.27)
                    n=min(len(self.rain_offsets),int(35+frame.rain*28))
                    for dx,dy,dz in self.rain_offsets[:n]:
                        h=(dz-second*7.5)%12.-2.
                        x,y,z=cx+dx,cy+dy,cz+h
                        lines.moveTo(x,y,z)
                        lines.drawTo(x-frame.wind[0]*.08,y-frame.wind[1]*.08,z+.55)
                    self.rain.attachNewNode(lines.create())


class PopulationViewer(EcosystemViewer):
    worker_type=PopulationWorker

    def __init__(self,world,output,days,seed):
        self.tracking=None
        self.human_visuals=[]
        self.cache_nodes={}
        self.fire_seek_until=0.
        self.material_seek_until=0.
        self.material_seek_label=""
        self._graphics_refresh={}
        self._follow_key=None
        self.nearby_residents=0
        self._hud_text_key=None
        self._render_limit=False
        self._clock_state=None
        print("Genesis | preparing resident body models...",flush=True)
        people_data=prepare_people()
        children_data=(prepare_child(1.02,0),prepare_child(1.28,1))
        super().__init__(world,output,days,seed)
        self.human_visuals=[HumanVisual(self.local_scene,p.name,
                                  children_data[p.number-20] if p.child else people_data[p.number%2],
                                  child=p.child,scale=1. if p.child else .95+.025*(p.number%5))
                            for p in self.worker.population.people]
        self.selected=0
        self.cache_geom=SceneryBatch()
        rng=np.random.default_rng(515)
        for i in range(10):
            angle=i*2*pi/10
            self.cache_geom.ellipsoid((.13*cos(angle),.13*sin(angle),.055),(.045,.037,.036),(.45,.32,.16),rng,7,5,.12)
        self.cache_mesh=self.cache_geom.node("gathered food")
        self.weather_visual=WeatherVisual(self.local_scene,self.region)
        self.material_visual=MaterialVisual(self.local_scene,self.region)
        self.human_info=OnscreenText(text="",parent=self.a2dTopLeft,pos=(.055,-.68),scale=.030,
                                     align=TextNode.ALeft,fg=(.95,.98,.93,1),shadow=(0,0,0,.94),mayChange=True)
        self.resident_info=OnscreenText(text="",parent=self.aspect2d,pos=(.055,.865),scale=.026,
                                        align=TextNode.ALeft,fg=(.95,.98,.93,1),shadow=(0,0,0,.94),mayChange=True)
        self.resident_info.hide()
        self.eco_labels.extend((self.human_info,self.resident_info))
        clock=ClockObject.getGlobalClock()
        self._clock_state=(clock.getMode(),ConfigVariableDouble("clock-frame-rate").getValue())
        self.help.setText("WASD fly | Q/E height | Arrows look | Shift boost | Ctrl precision | 1 Adam | 2 Eva | Click resident / J next | [ / ] all | V free view\nG habitat | C cave | R river | T animals | P food | L fire | K objects | HOME continent | SPACE pause | F time | 0 real time | N next day | F1-F8 map | H HUD | ESC save")
        self.accept("1",self.follow,[0])
        self.accept("2",self.follow,[1])
        self.accept("[",self.cycle_person,[-1])
        self.accept("]",self.cycle_person,[1])
        self.accept("j",self.next_person)
        self.accept("mouse1",self.pick_resident)
        self.accept("v",self.free)
        self.accept("0",self.worker.realtime)
        self.accept("l",self.seek_fire)
        self.accept("k",self.seek_material)
        for i in range(8):
            self.accept("f"+str(i+1),self._layer,[i])
        props=WindowProperties()
        props.setTitle("Genesis | Population "+VERSION+" - Community")
        if hasattr(self.win,"requestProperties"):
            self.win.requestProperties(props)
        self.follow(0)
        self.worker.pause()
        print(f"Genesis Population {VERSION} | {len(self.human_visuals)} independent learners | seed {self.worker.model.seed}",flush=True)

    def _enter_local(self):
        self._graphics_refresh.clear()
        self._follow_key=None
        self.tracking=None
        result=super()._enter_local()
        self._sync_ecology_overlay()
        return result

    def _exit_local(self):
        self.tracking=None
        super()._exit_local()
        self._sync_ecology_overlay()

    def _sync_ecology_overlay(self):
        for name in ("overview","map_legend","map_image"):
            item=getattr(self,name,None)
            if item is not None:
                item.show() if self.hud and not self.local_mode else item.hide()
        detail=getattr(self,"resident_info",None)
        if detail is not None:
            detail.show() if self.hud and self.local_mode and self.tracking is not None else detail.hide()

    def _hud(self):
        super()._hud()
        self._sync_ecology_overlay()

    def free(self):
        self.tracking=None
        self._hud_text_key=None
        self._sync_ecology_overlay()

    def pick_resident(self):
        if not self.local_mode or not self.mouseWatcherNode.hasMouse():
            return
        mouse=self.mouseWatcherNode.getMouse()
        self.pick_resident_at(mouse[0],mouse[1])

    def pick_resident_at(self,x,y):
        if not self.local_mode:
            return None
        start,end=Point3(),Point3()
        if not self.camLens.extrude(Point2(x,y),start,end):
            return None
        origin=self.local_scene.getRelativePoint(self.cam,start)
        target=self.local_scene.getRelativePoint(self.cam,end)
        rays=[]
        for index,visual in enumerate(self.human_visuals):
            if visual.node.isHidden():
                continue
            a=visual.node.getRelativePoint(self.local_scene,origin)
            b=visual.node.getRelativePoint(self.local_scene,target)
            height=2*visual.half_length
            if visual.index==10:
                height*=.72
            width=.23*2*visual.half_length
            rays.append((index,tuple(a),tuple(b),(-width,-width,-.06),(width,width,height+.06)))
        index=nearest_resident(rays)
        if index is not None:
            self.follow(index)
        return index

    def seek_fire(self):
        fires=(*self.worker.weather_frame.fires,*self.worker.material_fire_frame)
        if not fires:
            self.fire_seek_until=perf_counter()+4.
            return
        if not self._enter_local():
            return
        cx,cy,_=map(float,self.camera.getPos(self.local_scene))
        x,y,_=min(fires,key=lambda f:hypot(f[0]-cx,f[1]-cy))
        r=self.region.radius-2.
        px,py=float(np.clip(x+13.,-r,r)),float(np.clip(y+10.,-r,r))
        self._position_at(px,py,8.,(x,y,self._view_ground(x,y)+2.))

    def seek_material(self):
        frames=self.worker.material_frame
        if not frames or not self._enter_local():
            return
        cx,cy,_=map(float,self.camera.getPos(self.local_scene))
        material=min(frames,key=lambda v:(v.kind!="carcass",hypot(v.x-cx,v.y-cy),v.identity))
        x,y=material.x,material.y
        r=self.region.radius-2.
        px,py=float(np.clip(x+3.1,-r,r)),float(np.clip(y+2.6,-r,r))
        self._position_at(px,py,2.4,(x,y,self._view_ground(x,y)+.12))
        self.material_seek_label=f"{material.species or material.kind}: {material.mass:.2f} kg dry" if material.kind!="carcass" else f"Animal remains ({material.species or material.guild}), {material.mass:.2f} kg dry"
        self.material_seek_until=perf_counter()+5.

    def next_person(self):
        index=next_living_index(self.worker.human_frame,self.selected)
        if index is not None:
            self.follow(index)
        else:
            self.tracking=None

    def cycle_person(self,direction):
        self.follow((self.selected+direction)%len(self.human_visuals))

    def follow(self,index):
        self.selected=index
        if not self._enter_local():
            return
        self.tracking=index
        self._hud_text_key=None
        self._sync_ecology_overlay()
        self._follow_pose()
        self._update_people()

    def _follow_pose(self):
        if self.tracking is None or not self.local_mode:
            return
        f=self.worker.human_frame[self.tracking]
        key=(self.tracking,f.x,f.y,f.heading,f.shelter,f.sleeping,f.alive)
        if key==self._follow_key:
            return
        self._follow_key=key
        x,y=f.x,f.y
        angle=radians(f.heading)
        behind=(sin(angle),-cos(angle))
        sheltered=f.shelter
        target_z=float(self.region.ground(x,y))+(.6 if f.sleeping or not f.alive else 1.12)
        directions=(behind,(-behind[1],behind[0]),(behind[1],-behind[0]),(-behind[0],-behind[1]))
        for distance in ((2.8,1.7,.9) if sheltered else (4.,2.8,1.7,.9)):
            for ux,uy in directions:
                px,py=x+ux*distance,y+uy*distance
                if all(self.region.can_stand(x+(px-x)*part,y+(py-y)*part) for part in (.25,.5,.75,1.)):
                    self._position_at(px,py,1.65 if sheltered else 2.45,(x,y,target_z))
                    return
        self._position_at(x,y,1.55 if sheltered else 1.85,(x+behind[0]*.1,y+behind[1]*.1,target_z))

    def _graphics_due(self,kind,interval,observer=None):
        now=perf_counter()
        old=self._graphics_refresh.get(kind)
        if old is not None and observer is not None and old[1] is not None:
            moved=hypot(observer[0]-old[1][0],observer[1]-old[1][1])>=8.
        else:
            moved=False
        if old is None or moved or now-old[0]>=interval:
            self._graphics_refresh[kind]=(now,observer)
            return True
        return False

    def _render_local_fauna(self,dt,mx,my):
        fast=SPEEDS[self.worker.speed_index]>=3600
        old=self._graphics_refresh.get("animals")
        if self._graphics_due("animals",.10 if fast else 0.,(mx,my)):
            if fast and old is not None:
                dt=min(.10,self._graphics_refresh["animals"][0]-old[0])
            super()._render_local_fauna(dt,mx,my)

    def _render_food_plants(self,foliage,snow):
        fast=SPEEDS[self.worker.speed_index]>=3600
        if self._graphics_due("plants",.20 if fast else .10):
            super()._render_food_plants(foliage,snow)
            for i in self.worker.burned_sites:
                self.food_plants.plants[i][0].hide()

    def _update_people(self):
        if not self.human_visuals or not self.local_mode:
            return
        cx,cy,_=map(float,self.camera.getPos(self.local_scene))
        fast=SPEEDS[self.worker.speed_index]>=3600
        if not self._graphics_due("people",.10 if fast else 0.,(cx,cy)):
            return
        frames=self.worker.human_frame
        day,fraction=self.worker.clock
        lat=float(self.worker.model.latitude[self.worker.model.start])
        vector,_,_,_=sun_state(self.worker.model.calendar_time(day+fraction),lat)
        time_seconds=(day+fraction)*DAY_SECONDS
        colocated={}
        self.nearby_residents=0
        for index,(visual,frame) in enumerate(zip(self.human_visuals,frames)):
            if index!=self.tracking and hypot(frame.x-cx,frame.y-cy)>350.:
                visual.node.hide()
                continue
            visual.node.show()
            self.nearby_residents+=int(frame.alive)
            key=(round(frame.x,1),round(frame.y,1))
            previous=colocated.get(key,0)
            colocated[key]=previous+1
            off=(.42*cos(previous*2.4),.42*sin(previous*2.4)) if previous else (0.,0.)
            if off!=(0.,0.) and not self.region.can_stand(frame.x+off[0],frame.y+off[1]):
                off=(0.,0.)
            visual.update(frame,self.region,time_seconds,vector,off)
        if self._graphics_due("materials",.10,(cx,cy)):
            self.material_visual.update(self.worker.material_frame,self.camera,time_seconds)
        wanted={}
        for (x,y),amount in self.worker.cache_frame:
            key=(x,y)
            wanted[key]=amount
            if key not in self.cache_nodes:
                self.cache_nodes[key]=self.local_scene.attachNewNode(self.cache_mesh.copySubgraph())
            node=self.cache_nodes[key]
            node.setPos(x,y,float(self.region.ground(x,y)))
            node.setScale(max(.35,min(2.4,(amount/.15)**.33)))
        for key in list(self.cache_nodes):
            if key not in wanted:
                self.cache_nodes.pop(key).removeNode()

    def _solar_view(self):
        super()._solar_view()
        if self.local_mode and hasattr(self,"weather_visual"):
            frame=self.worker.weather_frame
            self.clouds.setShaderInput("cloudCover",frame.cloud)
            self.cloud_cover=frame.cloud
            from .solar import light_colors
            day,fraction=self.worker.clock
            _,elevation,_,_=sun_state(self.worker.model.calendar_time(day+fraction),float(self.worker.model.latitude[self.worker.model.start]))
            color,sky=light_colors(elevation)
            dark=1-.55*frame.cloud if frame.storm else 1-.27*frame.cloud
            flash=frame.flash is not None
            self.local_scene.setColorScale(*(min(1.3,v*dark+(.65 if flash else 0.)) for v in color),1.)
            if frame.storm or flash:
                self.setBackgroundColor(*(min(1.,v*dark+(.55 if flash else 0.)) for v in sky),1.)
                self.clouds.setShaderInput("skyColor",*(min(1.,v*dark+(.55 if flash else 0.)) for v in sky))
            fast=SPEEDS[self.worker.speed_index]>=3600
            if self._graphics_due("weather",.20 if fast else 0.):
                self.weather_visual.update(frame,(day+fraction)*DAY_SECONDS,self.camera)

    def _update_render_limit(self):
        fast=SPEEDS[self.worker.speed_index]>=3600 and not self.worker.paused and not self.worker.done
        if fast==self._render_limit or self._clock_state is None:
            return
        clock=ClockObject.getGlobalClock()
        if fast:
            clock.setMode(ClockObject.MLimited)
            clock.setFrameRate(15.)
        else:
            mode,rate=self._clock_state
            if rate>0.:
                clock.setFrameRate(rate)
            clock.setMode(mode)
        self._render_limit=fast

    def destroy(self):
        if getattr(self,"_render_limit",False) and self._clock_state is not None:
            mode,rate=self._clock_state
            clock=ClockObject.getGlobalClock()
            if rate>0.:
                clock.setFrameRate(rate)
            clock.setMode(mode)
        super().destroy()

    def update(self,task):
        if hasattr(self,"worker"):
            self._update_render_limit()
        if self.tracking is not None and self.keys.intersection(("w","a","s","d","q","e","arrow_left","arrow_right","arrow_up","arrow_down")):
            self.free()
        if self.tracking is not None:
            self._follow_pose()
        result=super().update(task)
        if not self.human_visuals or not hasattr(self,"human_info"):
            return result
        self._update_people()
        status="ERROR" if self.worker.error else "FINISHED" if self.worker.done else "PAUSED" if self.worker.paused else "RUNNING"
        title=f"GENESIS / POPULATION {VERSION} | {status}"
        if self.text.getText()!=title:
            self.text.setText(title)
        if self.local_mode:
            day,fraction=self.worker.clock
            rate=SPEEDS[self.worker.speed_index]
            measured=0. if self.worker.paused or self.worker.done else self.worker.actual_rate*DAY_SECONDS
            lines=[self.time_label,
                   f"Day {day+fraction+1:.2f} | {'REAL TIME 1x' if rate==1 else f'TIME x{rate:,}'} | {measured:.1f}x measured",
                   f"Observer | {('following '+self.worker.human_frame[self.tracking].name+f' ({self.tracking+1}/{len(self.human_visuals)})'+(' [deceased]' if not self.worker.human_frame[self.tracking].alive else '')) if self.tracking is not None else 'free flight'} | J next living resident"]
            if perf_counter()<self.material_seek_until:
                lines.append(self.material_seek_label)
            if perf_counter()<self.fire_seek_until:
                lines.append("No active wildfire in the detailed habitat")
            if self.worker.error:
                lines.append(self.worker.error[:150])
            description="\n".join(lines)
            if self.info.getText()!=description:
                self.info.setText(description)
        if not self.hud:
            return result
        aspect=self.getAspectRatio()
        if self.tracking is not None and self.local_mode:
            frames,details=self.worker.resident_frame
            key=("resident",self.tracking,id(frames),aspect)
            if key!=self._hud_text_key:
                self._hud_text_key=key
                left,right=resident_panels(frames[self.tracking],details[self.tracking])
                text,scale=fit_panel(left,aspect,top=.47,bottom=.15,maximum=.030,columns=66)
                self.human_info.setPos(.055,-.47)
                self.human_info.setScale(scale)
                self.human_info.setText(text)
                text,scale=fit_panel(right,aspect,top=.135,bottom=.15,maximum=.029,columns=66)
                self.resident_info.setScale(scale)
                self.resident_info.setText(text)
            self.resident_info.show()
            return result
        self.resident_info.hide()
        progress=self.worker.progress_frame
        key=("summary",id(progress),self.nearby_residents,aspect,self.local_mode)
        if key==self._hud_text_key:
            return result
        self._hud_text_key=key
        self.human_info.setPos(.055,-.68)
        self.human_info.setScale(.030)
        d,f,t,w,c=(progress[k] for k in ("development","fire","tools","warmth","community"))
        clothing,fire=w["clothing"],w["ground_fire"]
        rows=[f"Population: {d['alive']} / {d['initial_population']} alive | {d['dead']} deceased"+(f" | {self.nearby_residents} nearby" if self.local_mode else ""),
              f"Fire: {f['successful_ignitions']} human ignitions | {f['spark_ignitions']} new from sparks",
              f"Tools: {t['sharp_flakes_produced']} flakes made | {t['distinct_manufactured_tools_used']} used | {t['successful_tool_uses']} successful uses",
              f"Warmth: {clothing['effective_items']} effective covers | {fire['effective_sources']} helpful ground fires",
              f"Community: {c['contact_encounters']} encounters | {c['distinct_contact_pairs']} pairs",
              f"Sharing: {c['food_shares']} | Successful imitation: {c['successful_imitations']}"]
        research=d.get("research",{})
        rows.append(f"Research: {research.get('open_questions',0)} open | {research.get('intentional_tests',0)} tests | {research.get('reproduced_results',0)} repeated | {research.get('repeated_contrasts',0)} contrasts")
        display,scale=fit_panel("\n".join(rows),aspect,top=.68,bottom=.15,maximum=.030,columns=74)
        self.human_info.setText(display)
        self.human_info.setScale(scale)
        return result
