from multiprocessing import get_context
from pathlib import Path
from queue import Empty, Full
from threading import Lock, Thread
from time import perf_counter
from types import SimpleNamespace
import os

from .ecosystem import Ecosystem
from .local_weather import SUMMER_START
from .population import COMMUNITY_RADIUS, Population, population_directory
from .population_hud import resident_snapshot
from .solar import DAY_SECONDS
from .system_awake import SystemAwake
from .localization import display

SPEEDS = (1,60,600,3600,86400,259200,864000,2592000)


def make_population(world,seed):
    model=Ecosystem(world,seed,calendar_offset_days=SUMMER_START,habitat_radius=COMMUNITY_RADIUS)
    return model,Population(model,community=True)


def frame_payload(model,population,second,full=False,material=False):
    humans=population.frame(second)
    frame={
        "human_frame":humans,
        "resident_frame":(humans,tuple(resident_snapshot(population,p) for p in population.people)),
        "cache_frame":tuple((population.nav.xy(cell),float(stock.sum())) for cell,stock in population.cache.items() if stock.sum()>.001),
        "material_fire_frame":population.weather.material_fires,
        "plant_frame":model.wildlife.plant_frame(),
        "wildlife_frame":model.wildlife.frame(second),
        "weather_frame":population.weather.frame(second),
        "burned_sites":tuple(sorted(population.weather.burned_sites)),
        "progress_frame":population.progress(),
        "clock":(model.day,second/DAY_SECONDS),
        "ready":True,
    }
    if full:
        frame["snapshot"]=model.snapshot()
    if material:
        frame["material_frame"]=population.materials.frame()
    return frame


def _simulation_main(world,seed,days,directory,control,wake,queue,language="en"):
    started=perf_counter()
    model=population=None
    error=None
    path=None
    second=0.
    actual_rate=0.
    awake=SystemAwake()
    try:
        awake.set_active(True)
        model,population=make_population(world,seed)
        population.performance["simulation_pid"]=os.getpid()
        population.performance["startup_seconds"]=perf_counter()-started
        last=published=attempted=perf_counter()
        published_time=0.
        backlog=0.
        one_day=False
        revision=-1
        sent_day=sent_material=-1
        ready=False
        published_idle=None
        while model.day<days and not population.all_dead:
            with control.get_lock():
                speed,paused,once,stopping,current_revision,cancel,graphics_idle=control[:]
                control[2]=control[5]=0
            if stopping:
                break
            if cancel:
                one_day=False
            if revision!=current_revision:
                revision=current_revision
                last=perf_counter()
                backlog=0.
            if once:
                one_day=True
            awake.set_active(not paused or one_day)
            now=perf_counter()
            rate=SPEEDS[speed]
            if paused and not one_day:
                last=now
                backlog=0.
            else:
                backlog=min(DAY_SECONDS,backlog+max(0.,now-last)*rate)
                last=now
                amount=min(DAY_SECONDS-second,600.,DAY_SECONDS if one_day else backlog)
                backlog=max(0.,backlog-amount)
                if amount>0.:
                    old_ticks=population.ticks
                    phase=perf_counter()
                    population.advance(second+amount)
                    prefix="graphics_idle" if graphics_idle else "graphics_active"
                    population.performance[prefix+"_advance_wall_seconds"]+=perf_counter()-phase
                    population.performance[prefix+"_ticks"]+=population.ticks-old_ticks
                    second=population.frame_time
                    if second>=DAY_SECONDS-1e-8 and not population.all_dead:
                        phase=perf_counter()
                        model.step()
                        population.new_day()
                        population.performance["daily_ecosystem_seconds"]+=perf_counter()-phase
                        second=0.
                        if one_day:
                            one_day=False
                            backlog=0.
            now=perf_counter()
            publish_interval=2. if graphics_idle else (.1 if rate<=600 else .40)
            if not ready or published_idle!=graphics_idle or now-attempted>=publish_interval:
                attempted=now
                phase=perf_counter()
                day=model.day
                material=population.materials.revision
                waking=published_idle==1 and not graphics_idle
                payload=frame_payload(model,population,second,waking or day!=sent_day,waking or material!=sent_material)
                absolute=day+second/DAY_SECONDS
                if now-published>.05:
                    actual_rate=(absolute-published_time)/max(.001,now-published)
                payload["actual_rate"]=actual_rate
                payload["graphics_idle_active"]=bool(graphics_idle)
                try:
                    queue.put_nowait(payload)
                    published,published_time=now,absolute
                    sent_day,sent_material=day,material
                    ready=True
                    published_idle=graphics_idle
                    population.performance["published_frames"]+=1
                    if graphics_idle:
                        population.performance["graphics_idle_frames"]+=1
                except Full:
                    population.performance["skipped_frames"]+=1
                population.performance["publication_seconds"]+=perf_counter()-phase
            if (paused and not one_day) or (rate<=3600 and not one_day):
                wake.wait(.025)
                wake.clear()
        if population.all_dead:
            second=population.frame_time
    except Exception as exc:
        import traceback
        traceback.print_exc()
        error=str(exc)
    finally:
        elapsed=perf_counter()-started
        payload={}
        if population is not None:
            try:
                payload=frame_payload(model,population,second,True,True)
            except Exception as exc:
                error=(error+"; " if error else "")+str(exc)
            try:
                path=population.save(directory,elapsed,language=language)
                print(display("Final observation",language)+":",path,flush=True)
            except Exception as exc:
                error=(error+"; " if error else "")+str(exc)
        awake.close()
        payload.update(done=True,error=error,path=str(path) if path else None,elapsed=elapsed,actual_rate=0.)
        try:
            queue.put(payload,timeout=10.)
        finally:
            queue.close()
            queue.join_thread()


class PopulationWorker:
    def __init__(self,world,output,days,seed,language="en"):
        self.model,initial=make_population(world,seed)
        self.population=SimpleNamespace(people=tuple(SimpleNamespace(name=p.name,number=p.number,child=p.child) for p in initial.people))
        self.directory=population_directory(output)
        self.days=days
        self.__dict__.update(frame_payload(self.model,initial,0.,True,True))
        self.model.wildlife.carcass_sink=None
        self.ready=False
        self.done=False
        self.error=None
        self.path=None
        self.elapsed=0.
        self.actual_rate=0.
        self.graphics_idle_active=False
        ctx=get_context("spawn")
        self.control=ctx.Array("q",[0,1,0,0,0,0,0],lock=True)
        self.wake=ctx.Event()
        self.queue=ctx.Queue(maxsize=1)
        self.process=ctx.Process(target=_simulation_main,args=(world,self.model.seed,days,self.directory,self.control,self.wake,self.queue,language),name="genesis-population-simulation",daemon=True)
        self._lock=Lock()
        self._pending={}
        self.thread=Thread(target=self._receive,name="genesis-population-frames",daemon=True)

    @property
    def speed_index(self):
        return self.control[0]

    @speed_index.setter
    def speed_index(self,value):
        with self.control.get_lock():
            self.control[0]=int(value)%len(SPEEDS)
            self.control[4]+=1
        self.wake.set()

    @property
    def paused(self):
        return bool(self.control[1])

    @paused.setter
    def paused(self,value):
        with self.control.get_lock():
            self.control[1]=int(bool(value))
            self.control[4]+=1
        self.wake.set()

    @property
    def graphics_idle(self):
        return bool(self.control[6])

    def set_graphics_idle(self,value):
        with self.control.get_lock():
            self.control[6]=int(bool(value))
        self.wake.set()

    def start(self):
        self.process.start()
        self.thread.start()

    def pause(self):
        self.paused=not self.paused

    def faster(self):
        self.speed_index=self.speed_index+1

    def realtime(self):
        with self.control.get_lock():
            self.control[0]=self.control[1]=self.control[2]=0
            self.control[4]+=1
            self.control[5]=1
        self.wake.set()

    def next_day(self):
        with self.control.get_lock():
            self.control[1]=self.control[2]=1
            self.control[4]+=1
        self.wake.set()

    def _receive(self):
        while True:
            try:
                frame=self.queue.get(timeout=.1)
            except Empty:
                if self.process.exitcode is not None:
                    with self._lock:
                        self._pending.update(done=True,error=f"Simulation exited without final report (code {self.process.exitcode})")
                    return
                continue
            except (OSError,EOFError) as exc:
                with self._lock:
                    self._pending.update(done=True,error=str(exc))
                return
            with self._lock:
                self._pending.update(frame)
            if frame.get("done"):
                return

    def poll(self):
        with self._lock:
            pending,self._pending=self._pending,{}
        if pending.get("path"):
            pending["path"]=Path(pending["path"])
        self.__dict__.update(pending)

    def stop(self):
        if self.process.pid is None:
            return
        with self.control.get_lock():
            self.control[3]=1
        self.wake.set()
        self.process.join(timeout=60.)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()
        self.thread.join(timeout=10.)
        self.poll()
        if not self.done:
            self.done=True
            self.error="Simulation stopped without final report"
        self.queue.close()
