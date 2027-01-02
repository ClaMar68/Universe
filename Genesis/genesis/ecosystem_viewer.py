from threading import Condition, Thread
from time import perf_counter
from math import hypot, sin, cos, radians, pi
import numpy as np
from direct.gui.OnscreenText import OnscreenText
from direct.gui.OnscreenImage import OnscreenImage
from panda3d.core import TextNode, Texture, WindowProperties, TransparencyAttrib, ClockObject, Fog
from .ecosystem import Ecosystem, GUILDS, VERSION, new_run_directory
from .viewer import ContinentViewer
from .habitat import HabitatRegion
from .inhabitant_viewer import prepare_geography, SceneryBatch, terrain_season_shader, cave_rock_shader
from .habitat_fauna import HabitatFauna
from .habitat_plants import HabitatPlants, FOOD_NAMES
from .nature_render import water_shader, make_cloud_layer
from .weather import atmosphere, river_speed
from .celestial_render import CelestialVisual
from .localization import display
from .observer_geometry import visual_ground
from .solar import calendar_time, sun_state, season_name, light_colors, year_phase, DAY_SECONDS


SPEEDS = (1,60,600,3600,86400,259200,864000,2592000)
LAYERS = ("Plant food","Small mammals","Birds","Large herbivores","Fish","Predators","Insects","Water")
LAYER_ANIMAL = {1:2,2:3,3:4,4:5,5:6,6:0}


class EcosystemWorker:
    calendar_offset_days=0
    habitat_radius=256.

    def __init__(self,world,output,days,seed,language="en"):
        self.language=language
        self.model=Ecosystem(world,seed,calendar_offset_days=self.calendar_offset_days,habitat_radius=self.habitat_radius)
        self.directory=new_run_directory(output)
        self.days=days
        self.condition=Condition()
        self.paused=False
        self.stopping=False
        self.done=False
        self.once=False
        self.speed_index=0
        self.clock=(0,0.)
        self.snapshot=self.model.snapshot()
        self.wildlife_frame=self.model.wildlife.frame(0.) if self.model.wildlife else ()
        self.plant_frame=self.model.wildlife.plant_frame() if self.model.wildlife else ()
        self.error=None
        self.path=None
        self.elapsed=0.
        self.actual_rate=0.
        self.thread=Thread(target=self._run,name="genesis-ecosystem",daemon=True)

    def _view_ground(self,x,y):
        if max(abs(x),abs(y))<=self.region.radius:
            return visual_ground(self.region,x,y)
        return float(self.region.elevation(x,y))

    def start(self):
        self.thread.start()

    def pause(self):
        with self.condition:
            self.paused=not self.paused
            self.condition.notify_all()

    def faster(self):
        with self.condition:
            self.speed_index=(self.speed_index+1)%len(SPEEDS)
            self.condition.notify_all()

    def next_day(self):
        with self.condition:
            self.paused=True
            self.once=True
            self.condition.notify_all()

    def _run(self):
        started=perf_counter()
        published=started
        published_day=0
        last=started
        fraction=0.
        try:
            while self.model.day<self.days:
                with self.condition:
                    if self.paused and not self.once:
                        self.condition.wait_for(lambda:self.stopping or not self.paused or self.once)
                        last=perf_counter()
                    if self.stopping:
                        break
                    once=self.once
                    self.once=False
                    rate=SPEEDS[self.speed_index]
                now=perf_counter()
                fraction=1. if once else min(1.,fraction+max(0.,now-last)*rate/DAY_SECONDS)
                last=now
                if fraction>=1.:
                    self.model.step()
                    fraction=0.
                    now=perf_counter()
                    if once or self.paused or now-published>=.24 or rate<DAY_SECONDS or self.model.day==self.days:
                        self.snapshot=self.model.snapshot()
                        self.actual_rate=(self.model.day-published_day)/max(.001,now-published)
                        published=now
                        published_day=self.model.day
                if self.model.wildlife is not None:
                    self.wildlife_frame=self.model.wildlife.advance(fraction*DAY_SECONDS)
                    self.plant_frame=self.model.wildlife.plant_frame()
                self.clock=(self.model.day,fraction)
                with self.condition:
                    if not self.stopping and not self.paused:
                        delay=.025 if rate<DAY_SECONDS else max(0.,DAY_SECONDS/rate-(perf_counter()-last))
                        self.condition.wait(timeout=min(.04,delay))
            self.snapshot=self.model.snapshot()
            self.clock=(self.model.day,fraction)
        except Exception as error:
            self.error=str(error)
        finally:
            self.elapsed=perf_counter()-started
            try:
                self.path=self.model.save(self.directory,self.elapsed)
                print(display("Final observation",self.language)+":",self.path,flush=True)
            except Exception as error:
                self.error=(self.error+"; " if self.error else "")+str(error)
            self.done=True

    def stop(self):
        with self.condition:
            self.stopping=True
            self.condition.notify_all()
        if self.thread.ident is not None:
            self.thread.join()


def heatmap(snapshot,layer,selected):
    w,h=snapshot["width"],snapshot["height"]
    idx=snapshot["indices"]
    if layer==0:
        data=snapshot["food"]
    elif layer==7:
        data=snapshot["water"]
    else:
        data=snapshot["animals"][LAYER_ANIMAL[layer]]
    positive=data>0
    threshold=max(.001,float(np.quantile(data[positive],.97))) if positive.any() else 1.
    level=np.sqrt(np.clip(data/threshold,0,1))
    rgb=np.zeros((h*w,3),dtype=np.uint8)
    rgb[:]=(16,31,45)
    base=np.array([34,39,34])
    low=np.array([40,90,94])
    high=np.array([242,211,89])
    tint=np.where(level[:,None]<.5,base+(low-base)*(level[:,None]*2),
                  low+(high-low)*((level[:,None]-.5)*2))
    rgb[idx]=tint.astype(np.uint8)
    y,x=divmod(selected,w)
    if 0<=y<h and 0<=x<w:
        image=rgb.reshape(h,w,3)
        for dx,dy in ((-2,0),(2,0),(0,-2),(0,2),(-2,-2),(2,-2),(-2,2),(2,2)):
            if 0<=x+dx<w and 0<=y+dy<h:
                image[y+dy,x+dx]=(255,255,255)
    return rgb.reshape(h,w,3),threshold


class EcosystemViewer(ContinentViewer):
    worker_type=EcosystemWorker

    def __init__(self,world,output,days,seed,language="en"):
        self.language=language
        self.worker=self.worker_type(world,output,days,seed,language=language)
        self.layer=0
        self.last_ecology=-100.
        self.last_map_key=None
        self.eco_labels=[]
        self.local_mode=False
        self.local_scene=None
        self.region=self.worker.model.wildlife.region if self.worker.model.wildlife else None
        started=perf_counter()
        print(display("Genesis | Preparing connected river valley, cave and living habitat...",language),flush=True)
        geography=prepare_geography(self.region) if self.region is not None else None
        print(display(f"Genesis | Habitat geometry prepared in {perf_counter()-started:.2f} s | opening window",language),flush=True)
        self.wildlife_index=0
        self.inspected_animal=None
        self.inspected_plant=None
        self.plant_index=0
        self.last_seek=-1.
        super().__init__(world)
        self.sunlight=.8
        self.local_flight_speed=0.
        self.time_label=""
        self.sun_disc=self.render.attachNewNode("sun disc")
        sun=SceneryBatch()
        sun.ellipsoid((0,0,0),(1,1,1),(1.,.98,.83),np.random.default_rng(42),18,10,0.)
        self.sun_disc.attachNewNode(sun.node("solar photosphere"))
        self.sun_disc.setLightOff()
        self.sun_disc.setFogOff()
        self.celestial=CelestialVisual(self.render)
        self.moon_light=0.
        if self.region is not None:
            self.local_scene=self.render.attachNewNode("detailed river and cave habitat")
            self.local_scene.setPos(*self.region.origin_km,self.region.origin_elevation/1000)
            self.local_scene.setScale(.001)
            self.local_scene.setLightOff()
            self.local_fog=Fog("habitat haze")
            self.local_fog.setExpDensity(.0010)
            self.local_scene.setFog(self.local_fog)
            grounds,scenery=geography
            self.local_grounds=[]
            self.local_foliage=None
            self.local_grass=None
            self.local_water=None
            self.clouds=make_cloud_layer(self.local_scene)
            self.river_velocity=river_speed(world["flow"][self.region.site.river_cell],self.region.site.river_width_m)
            seasonal_shader=terrain_season_shader()
            for mesh in grounds:
                ground=self.local_scene.attachNewNode(mesh)
                ground.setTexture(self.ground_texture)
                ground.setShader(seasonal_shader)
                ground.setShaderInput("snowCover",0.)
                self.local_grounds.append(ground)
            for mesh in scenery:
                n=self.local_scene.attachNewNode(mesh)
                n.setTwoSided(True)
                if mesh.getName()=="natural rock shelter and open cave":
                    n.setShader(cave_rock_shader())
                if mesh.getName()=="deciduous foliage":
                    self.local_foliage=n
                    n.setTransparency(TransparencyAttrib.MAlpha)
                elif mesh.getName()=="grass":
                    self.local_grass=n
                if mesh.getName()=="mapped river surface":
                    n.setTransparency(TransparencyAttrib.MAlpha)
                    n.setDepthWrite(False)
                    self.local_water=n
                    n.setShader(water_shader())
                    n.setShaderInput("downstream",*map(float,self.region.axis_s))
            self.clouds.setShaderInput("cloudOffset",0.,0.)
            self.clouds.setShaderInput("cloudCover",.4)
            self.clouds.setShaderInput("sunDirection",0.,0.,1.)
            self.clouds.setShaderInput("skyColor",.5,.65,.76)
            if self.local_water is not None:
                self.local_water.setShaderInput("waterPhase",0.)
                self.local_water.setShaderInput("cameraLocal",0.,0.,5.)
                self.local_water.setShaderInput("sunDirection",0.,0.,1.)
                self.local_water.setShaderInput("skyColor",.5,.65,.76)
            self.fauna=HabitatFauna(self.local_scene,self.region,self.worker.model)
            self.food_plants=HabitatPlants(self.local_scene,self.region,self.worker.model.wildlife.food_sites)
            self.food_plants.update(self.worker.plant_frame,.25,0.)
            self.local_scene.hide()

        props=WindowProperties()
        props.setTitle(display("Genesis | Ecosystem "+VERSION+(" - Shared living habitat" if hasattr(self.worker,"population") else " - Continent without humans"),language))
        if hasattr(self.win,"requestProperties"):
            self.win.requestProperties(props)
        self.help.setText(display("WASD fly | Q/E height | Arrows look | Shift boost | Ctrl precision | Wheel +/- | G habitat | C cave | R river | T wildlife | P food | HOME continent\nSPACE pause | F time acceleration | N next day | 1-8 map layer | H HUD | ESC save and exit",language))
        self.overview=OnscreenText(text="",parent=self.a2dTopRight,pos=(-.055,-.065),scale=.031,
                                  align=TextNode.ARight,fg=(.96,.98,.95,1),shadow=(0,0,0,.94),mayChange=True)
        self.map_legend=OnscreenText(text="",parent=self.a2dTopRight,pos=(-.055,-.84),scale=.028,
                                    align=TextNode.ARight,fg=(.96,.98,.95,1),shadow=(0,0,0,.94),mayChange=True)
        w,h=self.terrain.w,self.terrain.h
        self.map_texture=Texture("ecosystem-distribution")
        self.map_texture.setup2dTexture(w,h,Texture.TUnsignedByte,Texture.FRgb8)
        self.map_texture.setMinfilter(Texture.FTNearest)
        self.map_texture.setMagfilter(Texture.FTNearest)
        self.map_image=OnscreenImage(image=self.map_texture,parent=self.a2dTopRight,
                                      pos=(-.34,0,-.585),scale=(.285,1,.215))
        self.eco_labels=[self.overview,self.map_legend,self.map_image]
        for key in ("shift","control"):
            self.accept(key,self._key,[key,True])
            self.accept(key+"-up",self._key,[key,False])
        for key in ("w","a","s","d","q","e"):
            for modifier in ("shift","control"):
                self.accept(modifier+"-"+key,self._key,[key,True])
                self.accept(modifier+"-"+key+"-up",self._key,[key,False])
        self.accept("c",self.cave)
        self.accept("r",self.river)
        self.accept("t",self.wildlife)
        self.accept("p",self.food_site)
        self.accept("space",self.worker.pause)
        self.accept("f",self.worker.faster)
        self.accept("n",self.worker.next_day)
        for i in range(len(LAYERS)):
            self.accept(str(i+1),self._layer,[i])
        if self.region is not None:
            self.start()
        self.worker.start()
        residents=f"{len(self.worker.population.people)} inhabitants" if hasattr(self.worker,"population") else "no humans"
        print(display(f"Genesis Ecosystem {VERSION} | {self.worker.model.n:,} habitat cells | {residents} | seed {self.worker.model.seed}",language),flush=True)

    def movement_speed(self,altitude):
        boost=5. if "shift" in self.keys else .20 if "control" in self.keys else 1.
        return max(.025,min(600.,.25*altitude))*self.speed_factor*boost

    def _exit_local(self):
        self.local_mode=False
        if self.local_scene is not None:
            self.local_scene.hide()
        if hasattr(self,"scene"):
            self.scene.show()

    def home(self):
        self._exit_local()
        super().home()

    def mountains(self):
        self._exit_local()
        super().mountains()

    def lake(self):
        self._exit_local()
        super().lake()

    def _enter_local(self):
        if self.local_scene is None:
            return False
        self.local_mode=True
        self.scene.hide()
        self.local_scene.show()
        self.speed_factor=1.
        self.camLens.setNearFar(.00004,11.)
        self.last_ecology=-100.
        return True

    def _position_at(self,x,y,above,target=None):
        wx,wy=self.region.global_xy(x,y)
        z=self.region.origin_elevation+self._view_ground(x,y)+above
        self.camera.setPos(float(wx),float(wy),z/1000.)
        if target is not None:
            tx,ty,tz=target
            gx,gy=self.region.global_xy(tx,ty)
            self.camera.lookAt(float(gx),float(gy),(self.region.origin_elevation+tz)/1000.)
            self.heading=float(self.camera.getH())
            self.pitch=float(self.camera.getP())

    def _view_ground(self,x,y):
        if max(abs(x),abs(y))<=self.region.radius:
            return visual_ground(self.region,x,y)
        return float(self.region.elevation(x,y))

    def start(self):
        if not self._enter_local():
            return super().start()
        x,y=map(float,self.region.xy(33.,-10.))
        tx,ty=map(float,self.region.xy(-25.,-37.))
        self._position_at(x,y,14.,(tx,ty,float(self.region.ground(tx,ty))+1.))

    def cave(self):
        if not self._enter_local():
            return
        x,y=map(float,self.region.xy(0.,self.region.site.cave_mouth_m-7))
        tx,ty=map(float,self.region.xy(0.,self.region.site.cave_mouth_m+4))
        self._position_at(x,y,1.65,(tx,ty,float(self.region.ground(tx,ty))+1.4))

    def river(self):
        if not self._enter_local():
            return
        choice=0.
        for s in (0.,8.,-8.,16.,-16.,24.,-24.,32.,-32.,40.):
            n=float(self.region.river_center(s)+self.region.site.river_width_m/2+5.)
            x,y=map(float,self.region.xy(s,n))
            tx,ty=map(float,self.region.xy(s,self.region.river_center(s)+self.region.site.river_width_m/2))
            if all(hypot(obj.x-x,obj.y-y)>obj.radius+2. and hypot(obj.x-tx,obj.y-ty)>obj.radius+2. for obj in self.region.obstacles):
                choice=s
                break
        n=float(self.region.river_center(choice)+self.region.site.river_width_m/2+5.)
        x,y=map(float,self.region.xy(choice,n))
        tx,ty=map(float,self.region.xy(choice+85.,self.region.river_center(choice+85.)))
        self._position_at(x,y,2.15,(tx,ty,float(self.region.water_level(choice+85.))+1.1))

    def wildlife(self):
        if not self._enter_local():
            return
        self.fauna.update(self.worker.wildlife_frame,0.,self.sunlight)
        animals=self.fauna.visible_land()
        if not animals:
            self.last_seek=perf_counter()
            return
        animals.sort(key=lambda node:hypot(float(node.getX()),float(node.getY())))
        node=animals[self.wildlife_index%len(animals)]
        self.wildlife_index+=1
        self.inspected_animal=next((i for i,n in self.fauna.animals.items() if n==node),None)
        x,y,z=map(float,node.getPos())
        r=self.region.radius-2
        px=float(np.clip(x+3.3,-r,r))
        py=float(np.clip(y+3.,-r,r))
        self._position_at(px,py,1.55,(x,y,z+.23))

    def food_site(self):
        if not self._enter_local():
            return
        stock=self.worker.plant_frame
        candidates=[(i,p) for i,p in enumerate(self.food_plants.sites) if i<len(stock) and stock[i]>.002]
        if not candidates:
            self.inspected_plant=None
            return
        candidates.sort(key=lambda v:hypot(v[1].x,v[1].y))
        index,p=candidates[self.plant_index%len(candidates)]
        self.plant_index+=1
        self.inspected_plant=index
        self._position_at(p.x+2.7,p.y+2.7,1.65,(p.x,p.y,self._view_ground(p.x,p.y)+.65))

    def near_ground(self):
        if not self.local_mode:
            return super().near_ground()
        x,y,_=self.camera.getPos()
        mx,my=(x-self.region.origin_km[0])*1000,(y-self.region.origin_km[1])*1000
        self._position_at(mx,my,1.65)
        self.pitch=-5.
        self.camera.setHpr(self.heading,self.pitch,0.)

    def _update_local(self,task):
        dt=min(.10,max(0.,ClockObject.getGlobalClock().getDt()))
        x,y,z=map(float,self.camera.getPos())
        mx,my=(x-self.region.origin_km[0])*1000,(y-self.region.origin_km[1])*1000
        mz=z*1000-self.region.origin_elevation
        clearance=max(.18,mz-self._view_ground(mx,my))
        self.heading+=65*dt*(("arrow_left" in self.keys)-("arrow_right" in self.keys))
        self.pitch=max(-89.,min(88.,self.pitch+65*dt*(("arrow_up" in self.keys)-("arrow_down" in self.keys))))
        forward=("w" in self.keys)-("s" in self.keys)
        lateral=("d" in self.keys)-("a" in self.keys)
        vertical=("e" in self.keys)-("q" in self.keys)
        boost=5. if "shift" in self.keys else .20 if "control" in self.keys else 1.
        speed=max(7.,min(150.,7.+clearance*.65))*self.speed_factor*boost
        self.local_flight_speed=speed
        length=max(1.,hypot(forward,lateral,vertical))
        angle=radians(self.heading)
        mx+=dt*speed*(lateral*cos(angle)-forward*sin(angle))/length
        my+=dt*speed*(forward*cos(angle)+lateral*sin(angle))/length
        mz+=dt*speed*vertical/length
        r=min(2048.,self.region.far_radius*.48)-.2
        mx,my=float(np.clip(mx,-r,r)),float(np.clip(my,-r,r))
        ground=self._view_ground(mx,my)
        mz=max(ground+.18,min(mz,ground+600.))
        wx,wy=self.region.global_xy(mx,my)
        self.camera.setPos(float(wx),float(wy),(self.region.origin_elevation+mz)/1000.)
        self.camera.setHpr(self.heading,self.pitch,0.)
        self._render_local_fauna(dt,mx,my)
        return task.cont

    def _render_local_fauna(self,dt,mx,my):
        self.fauna.update(self.worker.wildlife_frame,0. if self.worker.paused or self.worker.done else dt,self.sunlight,(mx,my))

    def _render_food_plants(self,foliage,snow):
        self.food_plants.update(self.worker.plant_frame,foliage,snow)

    def _solar_view(self):
        day,fraction=self.worker.clock
        x,y,z=self.camera.getPos()
        lat=float(self.world["meta"].get("center_latitude_deg",37.))+float(y)/111.2
        anchor=self.region.origin_km[0] if self.region else 0.
        lon_offset=(float(x)-anchor)/(111.2*max(.15,cos(radians(lat))))/15
        date=self.worker.model.calendar_time(day+fraction,lon_offset)
        preview=SPEEDS[self.worker.speed_index]>=DAY_SECONDS and not self.worker.paused and not self.worker.done and not hasattr(self.worker,'population')
        display_date=date.replace(hour=12,minute=0,second=0,microsecond=0) if preview else date
        vector,elevation,azimuth,hours=sun_state(display_date,lat)
        color,sky=light_colors(elevation)
        frame=getattr(self.worker,"weather_frame",None)
        cloud=float(frame.cloud) if frame is not None else (getattr(self,"cloud_cover",.4) if self.local_mode else .0)
        distance=9.8 if self.local_mode else min(1500.,self.camLens.getFar()*.72)
        self.moon_light=self.celestial.update(display_date,lat,(x,y,z),vector,elevation,sky,distance,cloud)
        color=tuple(min(1.,v+self.moon_light*tint) for v,tint in zip(color,(.82,.88,1.)))
        self.sunlight=float(max(color))
        target=self.local_scene if self.local_mode else self.scene
        target.setColorScale(*color,1.)
        self.setBackgroundColor(*sky,1.)
        haze=tuple(min(1.,v*1.12) for v in sky)
        (self.local_fog if self.local_mode else self.fog).setColor(*haze)
        if elevation>-.7:
            distance=5. if self.local_mode else min(1500.,self.camLens.getFar()*.72)
            self.sun_disc.setPos(float(x)+vector[0]*distance,float(y)+vector[1]*distance,float(z)+vector[2]*distance)
            self.sun_disc.setScale(.00465*distance)
            self.sun_disc.show()
        else:
            self.sun_disc.hide()
        if self.local_mode:
            phase=(year_phase(date)+(0.5 if lat<0 else 0.))%1.
            warm=sin(2*pi*(phase-.22))
            foliage=float(np.clip((warm+.24)*2.1,0.,1.))
            autumn=float(np.clip((.83-phase)*8,0,1)) if .64<phase<.83 else 0.
            if self.local_foliage is not None:
                self.local_foliage.show() if foliage>.04 else self.local_foliage.hide()
                self.local_foliage.setColorScale(1.,1-.40*autumn,1-.34*autumn,foliage)
            ic=int(self.worker.model.inverse[self.region.site.cell])
            snap=self.worker.snapshot
            snow=float(snap["snow"][ic]) if ic>=0 else 0.
            rain=float(snap["local_weather"][0])
            soil=float(snap["local_weather"][1])
            wind,offset,cover=atmosphere(day,fraction,rain,soil,self.worker.model.seed)
            self.wind_speed=hypot(*wind)
            self.cloud_cover=cover
            shade=1.-.27*cover
            self.local_scene.setColorScale(*(v*shade for v in color),1.)
            self.clouds.setShaderInput("cloudOffset",float(offset[0]%3358720.),float(offset[1]%3358720.))
            self.clouds.setShaderInput("cloudCover",cover)
            self.clouds.setShaderInput("sunDirection",*vector)
            self.clouds.setShaderInput("skyColor",*sky)
            if self.local_water is not None:
                camera_local=((float(x)-self.region.origin_km[0])*1000,(float(y)-self.region.origin_km[1])*1000,float(z)*1000-self.region.origin_elevation)
                self.local_water.setShaderInput("cameraLocal",*camera_local)
                self.local_water.setShaderInput("sunDirection",*vector)
                self.local_water.setShaderInput("skyColor",*sky)
                self.local_water.setShaderInput("waterPhase",((day+fraction)*DAY_SECONDS*self.river_velocity/3.7)%220.)
            for ground in self.local_grounds:
                ground.setShaderInput("snowCover",float(np.clip(snow/18.,0,1)))
            self._render_food_plants(foliage,snow)
            if self.local_grass is not None:
                self.local_grass.show() if snow<10 else self.local_grass.hide()
                self.local_grass.setColorScale(1.,.72+.28*foliage,.75+.25*foliage,1.)
        self.time_label=f"{date:%d.%m.%Y %H:%M:%S} local solar | {season_name(date,lat)} | daylight {hours:.1f} h"
        if preview:
            self.time_label+=" | noon preview during fast forward"

    def _layer(self,index):
        self.layer=index
        self.last_ecology=-100.

    def _hud(self):
        super()._hud()
        for item in self.eco_labels:
            item.show() if self.hud else item.hide()

    def update(self,task):
        result=self._update_local(task) if self.local_mode else super().update(task)
        if not hasattr(self,"map_texture"):
            return result
        self._solar_view()
        if self.local_mode and hasattr(self.worker,"population"):
            return result
        snap=self.worker.snapshot
        summary=snap["summary"]
        day=summary["day"]
        x,y,z=self.camera.getPos()
        selected=self.terrain.cell_index(x,y)
        status="ERROR" if self.worker.error else "FINISHED" if self.worker.done else "PAUSED" if self.worker.paused else "RUNNING"
        self.text.setText(display(f"GENESIS / ECOSYSTEM {VERSION} | {status}",self.language))
        if task.time-self.last_ecology>.23:
            self.last_ecology=task.time
            i=int(self.worker.model.inverse[selected])
            year=summary["year"]
            doy=summary["day_of_year"]
            speed=SPEEDS[self.worker.speed_index]
            start_text="Starting habitat | natural cave and river" if self.local_mode else self.world["biome_names"][self.world["biome"][selected]]
            lines=[self.time_label,
                   f"Completed {day:,}/{self.worker.days:,} days | Time scale {speed:,}x | {0. if self.worker.paused or self.worker.done else self.worker.actual_rate:.2f} days/s measured".replace("\n"," "),
                   f"{start_text} | X {x:+.3f} km  Y {y:+.3f} km",
                   f"Cell: {self.terrain.cell**2:.2f} km2 | estimated ecological stocks"]
            if i>=0:
                local=snap["animals"][:,i]
                foods=snap["food_groups"][:,i]
                lines.extend((f"Temperature {snap['temperature'][i]:.1f} C | Water {snap['water'][i]/1e6:,.2f} ML today",
                              f"Fruit {foods[1]:,.0f} kg | Berries {foods[2]:,.0f} kg | Nuts {foods[3]:,.0f} kg",
                              f"Roots {foods[4]:,.0f} kg | Mushrooms {foods[7]:,.0f} kg | Eggs {snap['eggs'][i]:,.0f}",
                              f"Small mammals {local[2]:,.0f} | Birds {local[3]:,.0f} | Large herbivores {local[4]:,.0f}",
                              f"Fish {local[5]:,.0f} | Predators {local[6]:.1f} | Insects {local[0]:,.0f}",
                              "Food: approximate dry mass | Animals: estimated counts"))
            else:
                lines.append("Ocean: marine ecosystem not simulated")
            if self.local_mode:
                lines.append(f"Flight {self.local_flight_speed:.1f} m/s | Individual animals: mammals {self.fauna.visible.get(2,0)+self.fauna.visible.get(4,0)+self.fauna.visible.get(6,0)}, birds {self.fauna.visible.get(3,0)}, fish {self.fauna.visible.get(5,0)}, insects {self.fauna.visible.get(0,0)}")
                lines.append(f"River {self.river_velocity:.2f} m/s estimated | Wind {self.wind_speed:.1f} m/s | Cloud index {self.cloud_cover:.0%}")
                plant_count=sum(1 for p,q in zip(self.food_plants.sites,self.worker.plant_frame) if hypot(p.x,p.y)<100. and q>.002)
                near_animals=sum(1 for v in self.worker.wildlife_frame if v.guild in (2,3,4,6) and hypot(v.x,v.y)<100.)
                lines.append(f"Within 100 m of habitat: {plant_count} food plants with stock | {near_animals} land animals")
                lines.append("C cave | R river | T wildlife | P food plant")
                if self.inspected_plant is not None and self.inspected_plant<len(self.worker.plant_frame):
                    p=self.food_plants.sites[self.inspected_plant]
                    lines.append(f"Plant: {FOOD_NAMES[p.food]} | {self.worker.plant_frame[self.inspected_plant]:.3f} kg dry matter")
                v=self.fauna.frames.get(self.inspected_animal)
                if v is not None:
                    lines.append(f"Animal {v.identity} | {GUILDS[v.guild]} | {v.action} | hunger {v.hunger:.2f} | thirst {v.thirst:.2f} | health {v.health:.0%}")
                if perf_counter()-self.last_seek<3. and self.last_seek>=0:
                    lines.append("No living land animal in this local sample")
            elif self.region is not None:
                lines.append("G: visit the detailed habitat and visible wildlife")
            if self.worker.error:
                lines.append(f"Error: {self.worker.error[:140]}")
            self._ecology_info="\n".join(lines)
            g=summary["animal_counts"]
            self.overview.setText(display("CONTINENT | estimated population\n"+"\n".join(f"{label}: {g[key]:,.0f}" for label,key in
                (("Insects","insects"),("Aquatic invertebrates","aquatic_invertebrates"),("Small mammals","small_mammals"),("Birds","birds"),
                 ("Large herbivores","large_herbivores"),("Fish","fish"),("Predators","predators"))),self.language))
            key=(day,self.layer,selected)
            if key!=self.last_map_key:
                rgb,hi=heatmap(snap,self.layer,selected)
                self.map_texture.setRamImageAs(np.ascontiguousarray(rgb[::-1]).tobytes(),"RGB")
                unit="kg dry" if self.layer==0 else "L/day" if self.layer==7 else "estimated count"
                self.map_legend.setText(display(f"{self.layer+1} {LAYERS[self.layer]}\nRelative density | bright >= {hi:,.0f} {unit}/cell\nWhite brackets: observer cell",self.language))
                self.last_map_key=key
        if hasattr(self,"_ecology_info"):
            self.info.setText(display(self._ecology_info,self.language))
        return result

    def destroy(self):
        if hasattr(self,"worker"):
            self.worker.stop()
        super().destroy()
