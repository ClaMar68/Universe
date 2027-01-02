from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field

CONTEXT_LIMIT=40
QUESTION_LIMIT=8
TEST_LIMIT=10
EFFECT_LIMIT=4
RETRY_DELAY=240
NO_EFFECT="no_effect"


def difference(a,b):
    return sum(x!=y for x,y in zip(a,b))


@dataclass
class Evidence:
    results: Counter=field(default_factory=Counter)
    location: tuple|None=None
    tick: int=0

    @property
    def count(self):
        return sum(self.results.values())


@dataclass
class Question:
    action: int
    context: tuple
    result: str
    expected: str|None
    reason: str
    created: int
    attempts: int=0
    compared: bool=False
    reproduced: bool=False
    prepared: int=0
    next_test: int=0
    tested_contexts: Counter=field(default_factory=Counter)


@dataclass(frozen=True)
class Study:
    kind: str
    action: int
    question: int
    location: tuple|None=None


@dataclass(frozen=True)
class Effect:
    action: int
    context: tuple
    outcome: str
    index: int
    before: int
    after: int
    location: tuple
    tick: int


class InquiryMemory:
    def __init__(self):
        self.evidence={}
        self.questions=OrderedDict()
        self.transitions={}
        self.effects=deque(maxlen=EFFECT_LIMIT)
        self.last_opened={}
        self.witnessed=deque(maxlen=32)
        self.stats=Counter()
        self.findings={}

    def _open(self,action,context,result,expected,reason,tick):
        if action in self.questions:
            return False
        if reason!="effect_lost" and tick-self.last_opened.get(action,-RETRY_DELAY)<RETRY_DELAY:
            return False
        if len(self.questions)>=QUESTION_LIMIT:
            self.questions.popitem(last=False)
            self.stats["deferred_questions"]+=1
        self.questions[action]=Question(action,context,result,expected,reason,tick,next_test=tick+1)
        self.last_opened[action]=tick
        self.stats["questions_opened"]+=1
        self.stats["question_"+reason]+=1
        return True

    def _evidence(self,action,context,location,tick):
        entries=self.evidence.setdefault(action,OrderedDict())
        entry=entries.get(context)
        if entry is None:
            if len(entries)>=CONTEXT_LIMIT:
                entries.popitem(last=False)
            entry=entries[context]=Evidence()
        entries.move_to_end(context)
        entry.location=location
        entry.tick=tick
        return entry

    def _known_result(self,action):
        entries=self.evidence.get(action,{})
        known=Counter()
        for e in entries.values():
            known.update(e.results)
        known.pop(NO_EFFECT,None)
        return known.most_common(1)[0][0] if known else None

    def remember_transition(self,action,before,after):
        if before==after:
            return
        recent=self.transitions.setdefault(action,deque(maxlen=8))
        transition=(before,after)
        if transition not in recent:
            recent.append(transition)

    def _finding(self,action,materials,outcome):
        return self.findings.setdefault((action,tuple(materials),outcome),Counter())

    def record(self,action,context,outcome,location,tick,*,study=None,verify_novel=False,materials=(),test_limit=TEST_LIMIT,retry_delay=RETRY_DELAY,allow_question=True):
        if outcome is None:
            return
        finding=self._finding(action,materials,outcome)
        if not finding["observations"]:
            finding["first_tick"]=tick
        finding["observations"]+=1
        entries=self.evidence.get(action,{})
        entry=entries.get(context)
        new_result=entry is None or not entry.results[outcome]
        known_result=self._known_result(action) if outcome==NO_EFFECT and action not in self.questions else None
        previously_seen=any(e.results[outcome] for e in entries.values()) if verify_novel and new_result else True
        entry=self._evidence(action,context,location,tick)
        entry.results[outcome]+=1
        q=self.questions.get(action)
        if q is None and allow_question:
            if outcome==NO_EFFECT and (known_result is not None or entry.count>=2):
                self._open(action,context,outcome,known_result,"failure",tick)
            elif verify_novel and outcome!=NO_EFFECT and new_result and not previously_seen:
                self._open(action,context,outcome,outcome,"novel_result",tick)
        if study is None or study.kind!="test" or study.question!=action or q is None:
            return
        q.attempts+=1
        q.tested_contexts[context]+=1
        self.questions.move_to_end(action)
        q.next_test=tick+3
        self.stats["intentional_tests"]+=1
        finding["tests"]+=1
        changed=difference(q.context,context)
        if changed:
            self.stats["changed_condition_tests"]+=1
            if changed==1:
                self.stats["single_condition_tests"]+=1
                reference=self.evidence.get(action,{}).get(q.context)
                if outcome!=q.result and reference and reference.results[q.result]>=2 and entry.results[outcome]>=2 and not q.compared:
                    q.compared=True
                    self.stats["repeated_contrasts"]+=1
        if q.expected is None and outcome!=NO_EFFECT:
            q.expected=outcome
        if q.expected and outcome==q.expected:
            self.stats["successful_tests"]+=1
            finding["successful_tests"]+=1
            if entry.results[outcome]>=2 and not q.reproduced:
                q.reproduced=True
                self.stats["reproduced_results"]+=1
                finding["reproductions"]+=1
        if q.compared or (q.reproduced and (q.reason in ("novel_result","observed_example") or q.reason=="failure" and changed and outcome==q.expected)):
            self.questions.pop(action,None)
            self.stats["questions_with_evidence"]+=1
        elif q.attempts>=test_limit:
            self.questions.move_to_end(action)
            q.attempts=0
            q.prepared=0
            q.next_test=tick+retry_delay
            self.stats["deferred_questions"]+=1

    def observe_effects(self,context,location,tick):
        retained=deque(maxlen=EFFECT_LIMIT)
        for e in self.effects:
            if tick-e.tick>120:
                continue
            if location==e.location and tick-e.tick>=2 and context[e.index]==e.before:
                self.stats["effects_lost"]+=1
                self._open(e.action,e.context,e.outcome,e.outcome,"effect_lost",tick)
            else:
                retained.append(e)
        self.effects=retained

    def remember_effect(self,action,before,after,outcome,location,tick,indices):
        if outcome in (None,NO_EFFECT):
            return
        for i in indices:
            if after[i]>before[i]:
                e=Effect(action,before,outcome,i,before[i],after[i],location,tick)
                if not any(t.action==action and t.index==i and t.location==location for t in self.effects):
                    self.effects.append(e)

    def hear_example(self,action,outcome,location,tick,*,materials=()):
        self._finding(action,materials,outcome)["witnessed"]+=1
        item=(action,outcome,location)
        if not any(v[:3]==item for v in self.witnessed):
            self.witnessed.append((*item,tick))
            self.stats["peer_examples"]+=1

    def propose(self,context,allowed,location,tick,priority=None):
        questions=list(self.questions.items())
        if priority is not None:
            questions.sort(key=lambda pair:priority(pair[0]),reverse=True)
        for action,q in questions:
            if tick<q.next_test:
                continue
            entries=self.evidence.get(action,{})
            entry=entries.get(context)
            trials=entry.count if entry else 0
            wanted=entry.results.get(q.expected,0) if entry and q.expected else 0
            if allowed[action] and q.tested_contexts[context]<2 and (
                trials<3 or (wanted and (wanted<2 or q.reason!="novel_result")) or
                (context!=q.context and not wanted and not q.tested_contexts[context])):
                return Study("test",action,action)
            targets=[(ctx,e) for ctx,e in entries.items() if ctx!=context and e.location is not None and
                     (q.expected is None or e.results[q.expected]>0 or e.count<3)]
            goal=min(targets,key=lambda pair:(0 if q.expected and pair[1].results[q.expected] else 1,
                                             difference(context,pair[0]),-pair[1].tick),default=None)
            if goal is not None:
                target_ctx,e=goal
                if q.prepared<4:
                    candidates=[]
                    start_distance=difference(context,target_ctx)
                    for prep,changes in self.transitions.items():
                        if prep==action or not allowed[prep]:
                            continue
                        for before,after in changes:
                            if before==context and difference(after,target_ctx)<start_distance:
                                candidates.append((difference(after,target_ctx),prep))
                    if candidates:
                        return Study("prepare",min(candidates)[1],action)
                if q.prepared<4 and e.location!=location:
                    return Study("seek",action,action,e.location)
            if q.prepared<4:
                examples=[v for v in reversed(self.witnessed) if v[0]==action and v[2]!=location and
                          (q.expected is None or v[1]==q.expected)]
                if examples:
                    return Study("seek",action,action,examples[0][2])
                candidates=[]
                for prep,changes in self.transitions.items():
                    if prep==action or not allowed[prep]:
                        continue
                    for before,after in changes:
                        if before==context and after not in entries:
                            candidates.append((difference(context,after),prep))
                if candidates:
                    return Study("prepare",min(candidates)[1],action)
        return None

    def mark_preparation(self,study,tick):
        q=self.questions.get(study.question)
        if q is not None:
            q.prepared+=1
            q.next_test=tick+1
            self.questions.move_to_end(study.question)
            self.stats["preparation_steps"]+=1

    def snapshot(self):
        return {**self.stats,"open_questions":len(self.questions),
                "remembered_contexts":sum(len(v) for v in self.evidence.values())}
