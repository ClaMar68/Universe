from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field
from math import exp


def bounded(value, low=0., high=1.):
    return min(high,max(low,value))


@dataclass
class Skill:
    confidence: float = .5
    trials: int = 0
    successes: int = 0
    results: Counter = field(default_factory=Counter)
    last_tick: int = 0
    usefulness: float = 0.


@dataclass(frozen=True)
class Focus:
    action: int
    result: str
    materials: tuple
    cell: tuple
    context: tuple
    tick: int


@dataclass
class JointInquiry:
    leader: int
    partner: int
    focus: Focus
    expires: int
    demonstrated: bool = False
    completed: bool = False
    last_demo: int = -10000


class Cognition:
    def __init__(self):
        self.skills=OrderedDict()
        self.progress=0.
        self.frustration=0.
        self.last_tick=0
        self.persistence=.5
        self.focus=None
        self.offer=None
        self.joint=None
        self.next_offer=0
        self.stats=Counter()
        self.environment=OrderedDict()
        self.last_environment_slot=-1
        self.temperature_trend=0.
        self.food_trend=0.
        self.last_temperature_comparison=-100000
        self.last_food_comparison=-100000
        self.cold_experienced=False
        self.hunt_target=None
        self.next_hunt=0
        self.hunting_drive=.5

    def advance(self,tick):
        elapsed=max(0,tick-self.last_tick)
        if elapsed:
            self.progress*=exp(-elapsed/120.)
            self.frustration*=exp(-elapsed/180.)
            self.last_tick=tick
        if tick-self.last_temperature_comparison>5760:
            self.temperature_trend=0.
        if tick-self.last_food_comparison>5760:
            self.food_trend=0.
        if self.focus is not None and tick-self.focus.tick>120:
            self.focus=None
        if self.offer is not None and tick-self.offer[1]>4:
            self.offer=None
        if self.joint is not None and (tick>=self.joint.expires or self.joint.completed):
            self.joint=None

    def confidence(self,action=None):
        values=[s.confidence for (a,_),s in self.skills.items() if action is None or a==action]
        return sum(values)/len(values) if values else .5

    def motivation(self):
        return bounded(.78+.36*self.confidence()+.8*self.progress-.50*self.frustration,.48,1.55)

    def test_limit(self):
        return 6+round(10*self.persistence+4*self.progress)

    def record(self,action,materials,result,context,cell,tick,*,usefulness=0.,meaningful=False,expected=None,focus_allowed=False):
        if result is None:
            return 0.
        self.advance(tick)
        key=(action,tuple(materials))
        skill=self.skills.get(key)
        if skill is None:
            if len(self.skills)>=128:
                victim=min(self.skills,key=lambda k:(self.skills[k].usefulness>.03,self.skills[k].successes>=2,
                                                      self.skills[k].last_tick))
                del self.skills[victim]
            skill=self.skills[key]=Skill()
        self.skills.move_to_end(key)
        skill.trials+=1
        skill.last_tick=tick
        observed=result!="no_effect"
        success=observed and (expected is None or result==expected)
        old=skill.confidence
        skill.confidence=bounded(old+.14*((1. if success else 0.)-old),.03,.97)
        bonus=0.
        if observed:
            skill.successes+=int(success)
            previous=skill.results[result]
            skill.results[result]+=1
            skill.usefulness=max(skill.usefulness,usefulness)
            if meaningful and previous<2:
                self.stats["discovery_successes" if previous==0 else "confirmed_successes"]+=1
                gain=.12 if previous==0 else .19
                self.progress=bounded(self.progress+gain+.3*max(0.,skill.confidence-old))
                self.frustration=max(0.,self.frustration-.10)
                bonus=.022 if previous==0 else .032
                if usefulness>.03:
                    self.stats["useful_successes"]+=1
                if focus_allowed:
                    self.focus=Focus(action,result,tuple(materials),cell,tuple(context),tick)
            elif meaningful and usefulness>.03 and skill.confidence-old>.04:
                self.progress=bounded(self.progress+.03)
        if not success and (meaningful or expected is not None):
            self.stats["failed_attempts"]+=1
            self.frustration=bounded(self.frustration+.045*(1.15-.6*self.persistence))
            if expected is not None:
                bonus-=.008
        return bonus

    def observe_environment(self,tick,cell,sheltered,ambient,food_visible,plant_visible,cold):
        self.cold_experienced|=cold>.07
        slot=tick//720
        if slot==self.last_environment_slot:
            return
        self.last_environment_slot=slot
        phase=slot%4
        key=(cell[0]//16,cell[1]//16,bool(sheltered),phase)
        samples=self.environment.get(key)
        if samples is None:
            if len(self.environment)>=32:
                self.environment.popitem(last=False)
            samples=self.environment[key]=deque(maxlen=7)
        self.environment.move_to_end(key)
        fraction=food_visible/max(1,plant_visible)
        samples.append((slot,float(ambient),min(1.,fraction) if plant_visible else None))
        if len(samples)<3:
            return
        temp=[(b[1]-a[1])/((b[0]-a[0])/4.) for a,b in zip(samples,list(samples)[1:])]
        change=sum(temp)/len(temp)
        self.temperature_trend=bounded(change,-8.,8.)
        self.last_temperature_comparison=tick
        food=[(b[2]-a[2])/((b[0]-a[0])/4.) for a,b in zip(samples,list(samples)[1:]) if a[2] is not None and b[2] is not None]
        if len(food)>=2:
            self.food_trend=bounded(sum(food)/len(food),-1.,1.)
            self.last_food_comparison=tick
        self.stats["environment_comparisons"]+=1

    def anticipate(self,needs,short_forecast):
        result=list(short_forecast)
        if self.cold_experienced and self.temperature_trend<-.35:
            result[3]=min(1.,needs[3]+.24,max(result[3],needs[3]+min(.18,-self.temperature_trend*.045)))
        if self.food_trend<-.04:
            result[0]=min(1.,needs[0]+.24,max(result[0],needs[0]+min(.18,-self.food_trend*.65)))
        return tuple(result)

    def snapshot(self,details=False):
        report={"confidence":round(self.confidence(),4),"learning_progress":round(self.progress,4),
                "frustration":round(self.frustration,4),"persistence":round(self.persistence,4),
                "hunting_drive":round(self.hunting_drive,4),"skills":len(self.skills),
                "temperature_trend_c_per_day":round(self.temperature_trend,3),"food_trend_per_day":round(self.food_trend,4),
                "joint_active":bool(self.joint and not self.joint.completed),**dict(self.stats)}

        if details:
            report["skill_evidence"]=[{"action":a,"materials":list(m),"confidence":round(v.confidence,4),
                "attempts":v.trials,"expected_successes":v.successes,"results":dict(v.results),
                "usefulness":round(v.usefulness,4),"last_tick":v.last_tick} for (a,m),v in self.skills.items()]
        return report
