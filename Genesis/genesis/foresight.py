from collections import Counter, OrderedDict, deque
from dataclasses import dataclass

HORIZON=360
PRACTICE_LIMIT=48
TRANSITION_LIMIT=48
PLACE_LIMIT=32
CONSOLIDATED_LIMIT=24


def signature(context):
    return tuple(context[index] for index in (6,7,8,9,10,12,13,14,15,16))+tuple(context[20:29])


@dataclass
class Practice:
    action: int
    context: tuple
    result: str
    location: tuple
    tick: int
    successes: int=1
    heat_gain: float=0.
    failures: int=0
    need_relief: tuple=(0.,0.,0.,0.,0.)
    required: tuple=(0,1,2,3)
    materials: tuple=()
    extra_context: tuple=()


class Foresight:
    def __init__(self):
        self.rates=[0.]*5
        self.samples=[0]*5
        self.practices=OrderedDict()
        self.transitions=deque(maxlen=TRANSITION_LIMIT)
        self.warm_places=OrderedDict()
        self.pending=None
        self.pending_source=None
        self.consolidated=OrderedDict()
        self.active=None
        self.active_steps=0
        self.cooldowns={}
        self.stats=Counter()
        self.repeat_results=Counter()

    def observe_needs(self,before,after):
        for i,(a,b) in enumerate(zip(before,after)):
            if a>=.995 and b>=a:
                continue
            change=max(0.,b-a)
            self.samples[i]+=1
            weight=1./min(120,self.samples[i])
            self.rates[i]+=(change-self.rates[i])*weight

    def forecast(self,needs):
        return tuple(min(1.,v+min(.24,self.rates[i]*HORIZON))
                     if self.samples[i]>=20 else v for i,v in enumerate(needs))

    def observe_transition(self,action,before,after):
        a,b=signature(before),signature(after)
        if a!=b:
            value=(action,a,b)
            if value not in self.transitions:
                self.transitions.append(value)

    def remember(self,action,context,result,cell,tick,heat_gain=0.,need_relief=(0.,0.,0.,0.,0.),required=(0,1,2,3),materials=()):
        if not result or result=="no_effect":
            return None
        key=(action,signature(context),result,tuple(materials)) if materials else (action,signature(context),result)
        item=self.practice(key)
        if item is None:
            if len(self.practices)>=PRACTICE_LIMIT:
                victim=min(self.practices,key=lambda k:(self.practices[k].heat_gain>0. or max(self.practices[k].need_relief)>.03,
                            self.practices[k].successes/(1+self.practices[k].failures),self.practices[k].tick))
                removed=self.practices.pop(victim)
                self._consolidate(victim,removed)
                self.cooldowns.pop(victim,None)
            extra=context[29] if result=="ignited_by_spark" and len(context)>29 else ()
            item=self.practices[key]=Practice(action,signature(context),result,cell,tick,required=required,materials=tuple(materials),extra_context=extra)
            self.stats["practices_learned"]+=1
        else:
            item.successes+=1
            item.location=cell
            item.tick=tick
            if key in self.practices:
                self.practices.move_to_end(key)
            else:
                self.consolidated.move_to_end(key)
        if heat_gain>.15:
            item.heat_gain=max(item.heat_gain,min(20.,heat_gain))
        item.need_relief=tuple(max(a,min(1.,b)) for a,b in zip(item.need_relief,need_relief))
        if key in self.practices and item.successes>=2 and (item.heat_gain>.15 or max(item.need_relief)>.03):
            self._consolidate(key,self.practices.pop(key))
        return key

    def _consolidate(self,key,item):
        if item.successes<2 or not (item.heat_gain>.15 or max(item.need_relief)>.03):
            return
        if len(self.consolidated)>=CONSOLIDATED_LIMIT and key not in self.consolidated:
            victim=min(self.consolidated,key=lambda k:(self.consolidated[k].successes/(1+self.consolidated[k].failures),
                                                       self.consolidated[k].tick))
            self.consolidated.pop(victim)
            self.cooldowns.pop(victim,None)
        self.consolidated[key]=item
        self.stats["consolidated_practices"]+=1

    def practice(self,key):
        return self.practices.get(key) or self.consolidated.get(key)

    def _sequence(self,current,target,required,allowed):
        graph={}
        for action,before,after in self.transitions:
            start,end=before[:4],after[:4]
            if start!=end:
                graph.setdefault(start,[]).append((action,end))
        start=current[:4]
        queue=deque([(start,None,0)])
        seen={start}
        while queue and len(seen)<=64:
            state,first,depth=queue.popleft()
            if depth and all(state[i]==target[i] for i in required):
                if depth>1:
                    self.stats["multi_step_plans"]+=1
                return first
            if depth>=4:
                continue
            for action,end in graph.get(state,()):
                if end in seen or (first is None and not allowed[action]):
                    continue
                seen.add(end)
                queue.append((end,action if first is None else first,depth+1))
        return None

    def watch_effect(self,key,cell,heat,tick,source=None):
        if key is not None:
            self.pending=(key,cell,heat,tick)
            self.pending_source=source

    def observe_delayed(self,cell,heat,tick,source_heat=None):
        if self.pending is None:
            return
        key,where,old,when=self.pending
        if where!=cell or tick-when>3:
            self.pending=None
            self.pending_source=None
            return
        gain=heat-old if self.pending_source is None else (source_heat or 0.)
        if tick>when and gain>.5:
            item=self.practice(key)
            if item is not None:
                item.heat_gain=max(item.heat_gain,min(20.,gain))
                self.stats["delayed_warmth_associations"]+=1
            self.pending=None
            self.pending_source=None

    def remember_warm_place(self,cell,heat,tick):
        if heat>=2.:
            if cell not in self.warm_places and len(self.warm_places)>=PLACE_LIMIT:
                self.warm_places.popitem(last=False)
            self.warm_places[cell]=(heat,tick)
            self.warm_places.move_to_end(cell)
        elif cell in self.warm_places:
            self.warm_places.pop(cell)
            self.stats["obsolete_places"]+=1

    def useful_practice(self,context,allowed,tick,needs=(0.,0.,0.,1.,0.)):
        current=signature(context)
        choices=[]
        for mapping in (self.practices,self.consolidated):
            for key,p in mapping.items():
                benefit=max(p.heat_gain*.2*needs[3],*(5.*a*b for a,b in zip(p.need_relief,needs)))
                if benefit<=.025 or tick<self.cooldowns.get(key,0):
                    continue
                mismatch=sum(x!=y for x,y in zip(current,p.context))
                choices.append((benefit*(1.+min(4,p.successes)*.15)/(1.+.4*mismatch+.55*p.failures),p.tick,key,p))
        if not choices:
            return None
        _,_,key,p=max(choices,key=lambda a:(a[0],a[1]))
        if self.active!=key:
            self.active,self.active_steps=key,0
        if self.active_steps>=12:
            self.cooldowns[key]=tick+120
            self.active=None
            self.stats["plans_deferred"]+=1
            return None
        here,first,second,wrap=current[:4]
        want_here,want_first,want_second,want_wrap=p.context[:4]
        required=p.required if p.required!=(0,1,2,3) else tuple(i for i in p.required if (i!=0 or not second) and (i!=3 or want_wrap))
        available=context[29] if len(context)>29 else ()
        if p.extra_context:
            # A third contacted material was present in the successful trial.
            # Only the material actually involved is required, not the entire scene.
            from .materials import CODE
            participants={v//3 for v in p.context[1:3] if v}
            if not p.context[2] and p.context[0]:
                participants.add(p.context[0]//3)
            extra={CODE[k] for k in p.materials if k in CODE}-participants
            expected={v for v in p.extra_context if v[0] in extra}
            matching=not expected or any(v in available for v in expected)
        else:
            matching=True
        direct=matching and all(current[i]==p.context[i] for i in required)
        if direct and allowed[p.action]:
            return key,"repeat",p.action,None
        sequence=self._sequence(current,p.context,required,allowed)
        if sequence is not None:
            return key,"prepare",sequence,None
        distance=sum(current[i]!=p.context[i] for i in required)
        useful=[]
        for action,before,after in self.transitions:
            if allowed[action] and before[:4]==current[:4]:
                remaining=sum(after[i]!=p.context[i] for i in required)
                if remaining<distance:
                    useful.append((remaining,action))
        if useful:
            return key,"prepare",min(useful)[1],None
        if p.location is not None:
            return key,"seek",p.action,p.location
        return None

    def attempt(self,key,kind,tick):
        if key!=self.active:
            self.active,self.active_steps=key,0
        self.active_steps+=1
        self.stats["practical_"+kind]+=1
        if kind=="repeat" and key in self.consolidated:
            self.stats["durable_recalls"]+=1
        if kind=="repeat":
            self.cooldowns[key]=tick+2

    def outcome(self,key,success,tick,useful=False,actual_result=None):
        item=self.practice(key)
        if actual_result is not None:
            self.repeat_results[key[0],key[2],actual_result,bool(success)]+=1
        if item is not None:
            if success:
                self.stats["practical_reproductions"]+=1
                if useful:
                    self.stats["useful_reproductions"]+=1
                item.failures=max(0,item.failures-1)
                self.active_steps=0
            else:
                self.stats["practical_failed"]+=1
                item.failures+=1
                if item.failures%3==0:
                    self.cooldowns[key]=tick+30
        else:
            self.stats["practical_missing_memory"]+=1
