from threading import Condition, Thread
from time import perf_counter
import numpy as np
from direct.gui.OnscreenText import OnscreenText
from direct.gui.OnscreenImage import OnscreenImage
from panda3d.core import TextNode, Texture, WindowProperties
from .ecosystem import Ecosystem, GUILDS, VERSION, new_run_directory
from .viewer import ContinentViewer


SPEEDS = (1,3,10,30)
LAYERS = ("Plant food","Small mammals","Birds","Large herbivores","Fish","Predators","Insects","Water")
LAYER_ANIMAL = {1:2,2:3,3:4,4:5,5:6,6:0}


class EcosystemWorker:
    def __init__(self,world,output,days,seed):
        self.model=Ecosystem(world,seed)
        self.directory=new_run_directory(output)
        self.days=days
        self.condition=Condition()
        self.paused=False
        self.stopping=False
        self.done=False
        self.once=False
        self.speed_index=0
        self.snapshot=self.model.snapshot()
        self.error=None
        self.path=None
        self.elapsed=0.
        self.actual_rate=0.
        self.thread=Thread(target=self._run,name="genesis-ecosystem",daemon=True)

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
        try:
            while self.model.day<self.days:
                with self.condition:
                    self.condition.wait_for(lambda:self.stopping or not self.paused or self.once)
                    if self.stopping:
                        break
                    once=self.once
                    self.once=False
                    speed=SPEEDS[self.speed_index]
                tick=perf_counter()
                self.model.step()
                now=perf_counter()
                if once or self.paused or now-published>=.24 or self.model.day==self.days:
                    snapshot=self.model.snapshot()
                    self.actual_rate=(self.model.day-published_day)/max(.001,now-published)
                    self.snapshot=snapshot
                    published=now
                    published_day=self.model.day
                with self.condition:
                    if not self.stopping and not self.paused:
                        delay=max(0,1/speed-(perf_counter()-tick))
                        self.condition.wait(timeout=delay)
            self.snapshot=self.model.snapshot()
        except Exception as error:
            self.error=str(error)
        finally:
            self.elapsed=perf_counter()-started
            try:
                self.path=self.model.save(self.directory,self.elapsed)
                print("Final observation:",self.path,flush=True)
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
    def __init__(self,world,output,days,seed):
        self.worker=EcosystemWorker(world,output,days,seed)
        self.layer=0
        self.last_ecology=-100.
        self.last_map_key=None
        self.eco_labels=[]
        super().__init__(world)
        props=WindowProperties()
        props.setTitle("Genesis | Ecosystem "+VERSION+" - Continent without humans")
        if hasattr(self.win,"requestProperties"):
            self.win.requestProperties(props)
        self.help.setText("WASD fly | Q/E lower/raise | Arrows look | Wheel / +/- fly speed | G start | HOME continent | H HUD\nSPACE pause | F simulation speed | N one day | 1-8 map layer | ESC save and exit")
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
        self.accept("space",self.worker.pause)
        self.accept("f",self.worker.faster)
        self.accept("n",self.worker.next_day)
        for i in range(len(LAYERS)):
            self.accept(str(i+1),self._layer,[i])
        self.worker.start()
        print(f"Genesis Ecosystem {VERSION} | {self.worker.model.n:,} habitat cells | no humans | seed {self.worker.model.seed}",flush=True)

    def _layer(self,index):
        self.layer=index
        self.last_ecology=-100.

    def _hud(self):
        super()._hud()
        for item in self.eco_labels:
            item.show() if self.hud else item.hide()

    def update(self,task):
        result=super().update(task)
        if not hasattr(self,"map_texture"):
            return result
        snap=self.worker.snapshot
        summary=snap["summary"]
        day=summary["day"]
        x,y,z=self.camera.getPos()
        selected=self.terrain.cell_index(x,y)
        status="ERROR" if self.worker.error else "FINISHED" if self.worker.done else "PAUSED" if self.worker.paused else "RUNNING"
        self.text.setText(f"GENESIS / ECOSYSTEM {VERSION} | {status}")
        if task.time-self.last_ecology>.23:
            self.last_ecology=task.time
            i=int(self.worker.model.inverse[selected])
            year=summary["year"]
            doy=summary["day_of_year"]
            speed=SPEEDS[self.worker.speed_index]
            start_text="Start region" if selected==self.world["meta"]["start"] else self.world["biome_names"][self.world["biome"][selected]]
            lines=[f"Year {year}  Day {doy} | {day:,}/{self.worker.days:,} simulated days",
                   f"Requested {speed} days/s | {0. if self.worker.paused or self.worker.done else self.worker.actual_rate:.1f} days/s measured",
                   f"{start_text} | X {x:+.2f} km  Y {y:+.2f} km",
                   f"Cell: {self.terrain.cell**2:.2f} km2 | no individual animals rendered"]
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
            if self.worker.error:
                lines.append(f"Error: {self.worker.error[:140]}")
            self._ecology_info="\n".join(lines)
            g=summary["animal_counts"]
            self.overview.setText("CONTINENT | estimated population\n"+"\n".join(f"{label}: {g[key]:,.0f}" for label,key in
                (("Insects","insects"),("Aquatic invertebrates","aquatic_invertebrates"),("Small mammals","small_mammals"),("Birds","birds"),
                 ("Large herbivores","large_herbivores"),("Fish","fish"),("Predators","predators"))))
            key=(day,self.layer,selected)
            if key!=self.last_map_key:
                rgb,hi=heatmap(snap,self.layer,selected)
                self.map_texture.setRamImageAs(np.ascontiguousarray(rgb[::-1]).tobytes(),"RGB")
                unit="kg dry" if self.layer==0 else "L/day" if self.layer==7 else "estimated count"
                self.map_legend.setText(f"{self.layer+1} {LAYERS[self.layer]}\nRelative density | bright >= {hi:,.0f} {unit}/cell\nWhite brackets: observer cell")
                self.last_map_key=key
        if hasattr(self,"_ecology_info"):
            self.info.setText(self._ecology_info)
        return result

    def destroy(self):
        if hasattr(self,"worker"):
            self.worker.stop()
        super().destroy()
