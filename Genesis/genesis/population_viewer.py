from math import hypot, sin, cos, radians, pi
from time import perf_counter
import numpy as np
from panda3d.core import WindowProperties, TextNode, ClockObject
from direct.gui.OnscreenText import OnscreenText

from .ecosystem_viewer import EcosystemViewer, EcosystemWorker, SPEEDS
from .inhabitant import archaic_adam, archaic_eva, eye_start
from .inhabitant_viewer import person_geometry, skin_shader, SceneryBatch
from .population import Population, VERSION, population_directory
from .solar import DAY_SECONDS, calendar_time, sun_state


class PopulationWorker(EcosystemWorker):
    def __init__(self,world,output,days,seed):
        super().__init__(world,output,days,seed)
        self.population=Population(self.model)
        self.directory=population_directory(output)
        self.human_frame=self.population.frame()
        self.cache_frame=()
        self.speed_index=1
        self.paused=True

    def _publish(self,second):
        self.human_frame=self.population.frame(second)
        self.cache_frame=tuple((self.population.nav.xy(cell),float(stock.sum())) for cell,stock in self.population.cache.items()
                               if stock.sum()>.001)
        self.plant_frame=self.model.wildlife.plant_frame()
        self.wildlife_frame=self.model.wildlife.frame(second)
        self.clock=(self.model.day,second/DAY_SECONDS)

    def _run(self):
        started=last=published=perf_counter()
        published_time=0.
        backlog=0.
        second=0.
        one_day=False
        try:
            while self.model.day<self.days and not self.population.all_dead:
                with self.condition:
                    if self.paused and not self.once and not one_day:
                        self.condition.wait_for(lambda:self.stopping or not self.paused or self.once)
                        last=perf_counter()
                        backlog=0.
                    if self.stopping:
                        break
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
                self.model.save(self.directory,self.elapsed)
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
        result.append((tuple(person_geometry(mesh,pose,threshold)[0] for pose in posing),
                       float(neutral[:,2].max()-neutral[:,2].min())*.5,
                       max(.07,-float(neutral[:,1].min())+.07)))
    return result


class HumanVisual:
    def __init__(self,parent,name,data):
        self.node=parent.attachNewNode(name)
        self.node.setTwoSided(True)
        self.node.setShader(skin_shader())
        self.node.setShaderInput("worldSun",0.,0.,1.)
        poses,self.half_length,self.clearance=data
        self.poses=[]
        for body,head in poses:
            node=self.node.attachNewNode("pose")
            node.attachNewNode(body)
            node.attachNewNode(head)
            node.hide()
            self.poses.append(node)
        self.poses[0].show()
        self.index=0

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
        if index!=self.index:
            self.poses[self.index].hide()
            self.poses[index].show()
            self.index=index


class PopulationViewer(EcosystemViewer):
    worker_type=PopulationWorker

    def __init__(self,world,output,days,seed):
        self.tracking=None
        self.human_visuals=[]
        self.cache_nodes={}
        print("Genesis | preparing resident body models...",flush=True)
        people_data=prepare_people()
        super().__init__(world,output,days,seed)
        self.human_visuals=[HumanVisual(self.local_scene,name,data) for name,data in zip(("Adam","Eva"),people_data)]
        self.cache_geom=SceneryBatch()
        rng=np.random.default_rng(515)
        for i in range(10):
            angle=i*2*pi/10
            self.cache_geom.ellipsoid((.13*cos(angle),.13*sin(angle),.055),(.045,.037,.036),(.45,.32,.16),rng,7,5,.12)
        self.cache_mesh=self.cache_geom.node("gathered food")
        self.human_info=OnscreenText(text="",parent=self.a2dTopLeft,pos=(.055,-.59),scale=.034,
                                     align=TextNode.ALeft,fg=(.95,.98,.93,1),shadow=(0,0,0,.94),mayChange=True)
        self.eco_labels.append(self.human_info)
        self.help.setText("WASD fly | Q/E height | Arrows look | Shift boost | Ctrl precision | 1 follow Adam | 2 follow Eva | V free view\nG habitat | C cave | R river | T animals | P food | HOME continent | SPACE pause | F time | N next day | F1-F8 map | H HUD | ESC save")
        self.accept("1",self.follow,[0])
        self.accept("2",self.follow,[1])
        self.accept("v",self.free)
        for i in range(8):
            self.accept("f"+str(i+1),self._layer,[i])
        props=WindowProperties()
        props.setTitle("Genesis | Population "+VERSION+" - Adam and Eva")
        if hasattr(self.win,"requestProperties"):
            self.win.requestProperties(props)
        self.follow(0)
        self.worker.pause()
        print(f"Genesis Population {VERSION} | two independent learners | seed {self.worker.model.seed}",flush=True)

    def _enter_local(self):
        self.tracking=None
        return super()._enter_local()

    def _exit_local(self):
        self.tracking=None
        super()._exit_local()

    def free(self):
        self.tracking=None

    def follow(self,index):
        if not self._enter_local():
            return
        self.tracking=index
        self._follow_pose()

    def _follow_pose(self):
        if self.tracking is None or not self.local_mode:
            return
        f=self.worker.human_frame[self.tracking]
        x,y=f.x,f.y
        angle=radians(f.heading)
        behind=(sin(angle),-cos(angle))
        sheltered=f.shelter
        options=[(behind[0]*2.8,behind[1]*2.8),(-behind[1]*2.5,behind[0]*2.5),
                 (behind[1]*2.5,-behind[0]*2.5),(-behind[0]*2.3,-behind[1]*2.3)]
        if not sheltered:
            options.insert(0,(behind[0]*4.,behind[1]*4.))
        for dx,dy in options:
            px,py=x+dx,y+dy
            if self.region.can_stand(px,py):
                self._position_at(px,py,1.65 if sheltered else 2.45,(x,y,float(self.region.ground(x,y))+(.6 if f.sleeping or not f.alive else 1.12)))
                return
        self._position_at(x+.3,y+.3,1.85,(x,y,float(self.region.ground(x,y))+.65))

    def _update_people(self):
        if not self.human_visuals:
            return
        frames=self.worker.human_frame
        day,fraction=self.worker.clock
        lat=float(self.worker.model.latitude[self.worker.model.start])
        vector,_,_,_=sun_state(calendar_time(day+fraction),lat)
        time_seconds=(day+fraction)*DAY_SECONDS
        same=hypot(frames[0].x-frames[1].x,frames[0].y-frames[1].y)<.7
        for index,(visual,frame) in enumerate(zip(self.human_visuals,frames)):
            off=((.34 if index==0 else -.34),0.) if same and all(f.alive for f in frames) else (0.,0.)
            if off!=(0.,0.) and not self.region.can_stand(frame.x+off[0],frame.y):
                off=(0.,0.)
            visual.update(frame,self.region,time_seconds,vector,off)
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

    def update(self,task):
        if self.tracking is not None and self.keys.intersection(("w","a","s","d","q","e","arrow_left","arrow_right","arrow_up","arrow_down")):
            self.tracking=None
        if self.tracking is not None:
            self._follow_pose()
        result=super().update(task)
        if not self.human_visuals or not hasattr(self,"human_info"):
            return result
        self._update_people()
        status="ERROR" if self.worker.error else "FINISHED" if self.worker.done else "PAUSED" if self.worker.paused else "RUNNING"
        self.text.setText(f"GENESIS / POPULATION {VERSION} | {status}")
        if self.local_mode:
            day,fraction=self.worker.clock
            rate=SPEEDS[self.worker.speed_index]
            available=sum(v for v in self.worker.plant_frame)
            lines=[self.time_label,
                   f"Day {day+fraction+1:.2f} | Time x{rate:,} | {self.worker.actual_rate:.3f} days/s measured",
                   f"Observer | {('following '+self.worker.human_frame[self.tracking].name) if self.tracking is not None else 'free flight'}",
                   f"Plant food in habitat {available:.1f} kg dry | River {self.river_velocity:.2f} m/s",
                   f"Wildlife {len(self.worker.wildlife_frame)} individuals | Gathered food caches {len(self.worker.cache_frame)}"]
            if self.worker.error:
                lines.append(self.worker.error[:150])
            self.info.setText("\n".join(lines))
        rows=[]
        for f in self.worker.human_frame:
            state="dead" if not f.alive else "sleeping" if f.sleeping else f.action
            rows.extend((f"{f.name} | {state} | {'cave' if f.shelter else 'outside'}",
                         f"Health {f.health:.0%} | Hunger {f.hunger:.0%} | Thirst {f.thirst:.0%} | Fatigue {f.fatigue:.0%}",
                         f"{f.goals} | Knowledge {f.learned_cells:,} cells | Decisions {f.decisions:,}",
                         f"Carried {f.food_kg:.3f} kg | Affect {f.mood:+.2f} | Fear {f.fear:.0%} | Cold {f.thermal_load:.0%}"))
        self.human_info.setText("\n".join(rows))
        return result
