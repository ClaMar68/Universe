from collections import Counter
from dataclasses import dataclass, field
import re
import unicodedata

from .experiment import STICK, FOCUS, TAKE, DROP
from .learning import TURN_RIGHT
from .planning import Goal
from .fear_trial import CAUTION_THRESHOLD

RECIPIENT = 1
INSTRUCTION_TICKS = 288
MAX_MESSAGE = 200

INTENTS = (
    ("status", r"(?:wie (?:geht(?: es| s|s)?|gehs) dir|wie fuehlst du dich|wie ist dein zustand)"),
    ("held", r"(?:was (?:haeltst|hast) du (?:in der hand|gerade fest)|was traegst du)"),
    ("cancel", r"(?:abbrechen|vergiss den auftrag|stopp|stop)"),
    ("take_burning_branch", r"(?:(?:nimm|nehme|nehme auf|hole|heb(?:e)?) (?:dir )?(?:(?:den|einen) )?brennenden (?:stock|ast|zweig)(?: auf)?|(?:nimm|nehme) brennendes holz)"),
    ("take_stick", r"(?:(?:nimm|nehme|hole|such(?:e)?|heb(?:e)?) (?:dir )?(?:(?:den|einen) )?(?:stock|ast|zweig)(?: auf)?)"),
    ("drop", r"(?:leg(?:e)? (?:(?:den |deinen )?(?:stock|ast|zweig|gegenstand)|es|ihn|das) (?:ab|hin)|lass(?:e)? (?:es|ihn|das) fallen|ablegen)"),
    ("drink", r"(?:trink(?:e)?(?: wasser| etwas wasser)?|trinke etwas)"),
    ("eat", r"(?:iss(?: etwas| nahrung| futter| essen)?|esse(?: etwas| nahrung| futter| essen)?)"),
    ("rest", r"(?:ruh(?:e)? dich aus|mach(?:e)? eine pause|rast(?:e)?)"),
)

LABELS = {
    "take_stick": "einen Stock aufzunehmen",
    "take_burning_branch": "einen brennenden Ast aufzunehmen",
    "drop": "den Gegenstand abzulegen",
    "drink": "Wasser zu trinken",
    "eat": "etwas zu essen",
    "rest": "mich auszuruhen",
}


def parse_message(text):
    if not isinstance(text,str) or len(text)>MAX_MESSAGE:
        return None
    s=unicodedata.normalize("NFC",text).casefold()
    s=s.translate(str.maketrans({"ä":"ae","ö":"oe","ü":"ue","’":"", "'":""}))
    s=re.sub(r"[?!.,;:]+"," ",s)
    s=" ".join(s.split())
    s=re.sub(r"^eva\s+","",s)
    s=re.sub(r"^bitte\s+|\s+bitte$","",s)
    for intent,pattern in INTENTS:
        if re.fullmatch(pattern,s):
            return intent
    return None


def cue_matches(intent,cue):
    if intent=="take_stick":
        return cue.startswith((f"object:{STICK}:",f"held:{STICK}:"))
    return (intent=="take_burning_branch"
            and cue.startswith(("object:16:","held:16:"))
            and ":branch:" in cue and ":hot:" in cue)


def held_description(obj):
    if obj is None:
        return "Ich habe nichts in der Hand."
    if obj.kind==STICK:
        return "Ich halte einen Stock."
    if obj.kind==16:
        return "Ich halte glühendes Holz." if getattr(obj,"ember",False) else "Ich halte brennendes Holz."
    from .experiment import KINDS
    labels={"stone":"einen Stein","nut":"eine Nuss","fruit":"eine Frucht","vessel":"ein Gefäß",
            "loose_food":"Nahrung","meat":"Fleisch","natural_part":"ein Pflanzenteil"}
    return "Ich halte "+labels.get(KINDS.get(obj.kind),"einen Gegenstand")+"."


@dataclass
class Instruction:
    number: int
    intent: str
    received: int
    expires: int
    status: str = "pending"
    steps: list = field(default_factory=list)
    visits: Counter = field(default_factory=Counter)
    last_notice: str = ""

    def snapshot(self):
        return {"id":self.number,"intent":self.intent,"received_tick":self.received,
                "expires_tick":self.expires,"status":self.status,"steps":list(self.steps)}


class ProphetDialogue:
    def __init__(self):
        self.history=[]
        self.orders=[]
        self.active=None
        self.proposed=None

    def append(self,tick,speaker,text,kind,order=None):
        msg={"tick":tick,"speaker":speaker,"text":text,"kind":kind}
        if order is not None:
            msg["order_id"]=order.number
        self.history.append(msg)
        return msg

    def reply(self,env,text,kind="reply",order=None):
        return self.append(env.ticks,"Eva",text,kind,order)

    def close_order(self,env,status,text):
        if self.active is None:
            return
        order=self.active
        order.status=status
        self.active=None
        self.proposed=None
        if env.bodies[RECIPIENT].alive:
            self.reply(env,text,status,order)
        else:
            self.append(env.ticks,"System",text,status,order)

    def submit(self,env,text):
        if not isinstance(text,str) or not text.strip():
            return self.append(env.ticks,"System","Bitte eine Nachricht eingeben.","empty")
        if len(text)>MAX_MESSAGE:
            return self.append(env.ticks,"System",f"Maximal {MAX_MESSAGE} Zeichen.","rejected")
        self.append(env.ticks,"Beobachter",text,"message")
        b=env.bodies[RECIPIENT]
        if not b.alive:
            return self.append(env.ticks,"System","Eva ist verstorben. Keine Antwort möglich.","unavailable")
        if not b.sleeping and parse_message(text)=="status":
            needs=[]
            for value,high,medium in ((b.hunger,"Ich habe großen Hunger.","Ich habe etwas Hunger."),
                                      (b.thirst,"Ich habe großen Durst.","Ich habe etwas Durst."),
                                      (b.fatigue,"Ich bin sehr müde.","Ich bin etwas müde.")):
                if value>=.7: needs.append(high)
                elif value>=.4: needs.append(medium)
            if b.health<.4: needs.insert(0,"Mir geht es sehr schlecht.")
            elif b.health<.8: needs.insert(0,"Ich fühle mich nicht ganz wohl.")
            if env.fear_memory[RECIPIENT].level>=CAUTION_THRESHOLD:
                needs.append("Ich habe Angst.")
            return self.reply(env," ".join(needs) if needs else "Mir geht es im Moment gut.")
        if b.sleeping:
            return self.append(env.ticks,"System","Eva schläft. Die Nachricht wird nicht als Handlung ausgeführt.","unavailable")
        intent=parse_message(text)
        if intent=="held":
            return self.reply(env,held_description(env.held(RECIPIENT)))
        if intent=="cancel":
            if self.active is not None:
                self.close_order(env,"cancelled","Ich lasse den Auftrag sein.")
                return self.history[-1]
            return self.reply(env,"Ich habe keinen offenen Auftrag.")
        if intent not in LABELS:
            return self.reply(env,"Das kann ich nicht umsetzen. Diese Anweisung kenne ich nicht.","unsupported")
        if self.active is not None:
            self.close_order(env,"replaced","Ich beende den bisherigen Auftrag.")
        order=Instruction(len(self.orders)+1,intent,env.ticks,env.ticks+INSTRUCTION_TICKS)
        self.orders.append(order)
        self.active=order
        return self.reply(env,"Ich versuche, "+LABELS[intent]+".", "accepted",order)

    def notice(self,env,text):
        if self.active is not None and self.active.last_notice!=text:
            self.active.last_notice=text
            self.reply(env,text,"progress",self.active)

    def choose(self,env,bot,state,view):
        self.proposed=None
        order=self.active
        if order is None:
            return None
        if view.tick>=order.expires:
            self.close_order(env,"expired","Ich konnte den Auftrag bisher nicht ausführen.")
            return None
        intent=order.intent
        if (not view.awake or view.elevated or view.health<.3
                or view.noticed_threat is not None or view.fear>=CAUTION_THRESHOLD):
            self.notice(env,"Im Moment muss ich auf meine Sicherheit achten.")
            return None
        needs=list(view.needs)
        if intent in ("eat","drink","rest"):
            needs[("eat","drink","rest").index(intent)]=0.
        if max(needs)>=.75:
            self.notice(env,"Ich muss mich zuerst um meine eigenen Bedürfnisse kümmern.")
            return None
        session=bot.session
        if session.trip or session.food_trip or session.pending_sequence:
            self.notice(env,"Ich bin gerade mit etwas anderem beschäftigt.")
            return None
        if intent.startswith("take") and cue_matches(intent,view.held_cue):
            self.close_order(env,"completed","Ich halte den gewünschten Gegenstand bereits in der Hand.")
            return None
        if intent.startswith("take") and view.held_cue:
            self.notice(env,"Meine Hand ist nicht frei.")
            return None
        if intent=="drop" and not view.held_cue:
            self.close_order(env,"completed","Ich halte bereits nichts mehr in der Hand.")
            return None
        session.perceive(view)
        paths=session.paths(view)
        def select(cell,action,cue,route=()):
            if route and not bot.safe_route(view,route):
                return None
            if not route and session.blocked(view,action):
                return None
            action=bot.select(session,Goal(cell,cue,action,"prophet"),route,"prophet")
            self.proposed=(order.number,action,view.position,view.held_id,
                           env.contacts[RECIPIENT]["food_eaten"],env.contacts[RECIPIENT]["water_drunk"],view.needs[2])
            return action
        if intent=="drop":
            return select(view.position,DROP,view.held_cue)
        if intent=="rest":
            return select(view.position,6,view.surface_cue)
        if intent=="drink" and (view.source_reachable or view.held_water or view.selected_water):
            return select(view.position,5,"water")
        if intent=="eat" and (view.loose_here or view.carrying_food or "food" in view.tags):
            return select(view.position,4,"food")
        if intent.startswith("take"):
            local=[(oid,cue) for oid,cue in view.local_objects if cue_matches(intent,cue)]
            if local:
                if cue_matches(intent,view.selected_cue):
                    return select(view.position,TAKE,view.selected_cue)
                return select(view.position,FOCUS,local[0][1])
            options=[(paths[o.cell][0],o.cell,o.cue,paths[o.cell][1]) for o in view.objects
                     if cue_matches(intent,o.cue) and ":high:" not in o.cue and o.cell in paths
                     and paths[o.cell][1] and bot.safe_route(view,paths[o.cell][1])]
        else:
            tag="water" if intent=="drink" else "food"
            options=[(paths[c][0],c,tag,paths[c][1]) for c,t in view.sites
                     if t==tag and c in paths and paths[c][1] and bot.safe_route(view,paths[c][1])]
        if options:
            _,cell,cue,route=min(options)
            return select(cell,TAKE if intent.startswith("take") else 5 if intent=="drink" else 4,cue,route)
        self.notice(env,"Ich kenne gerade keinen passenden erreichbaren Ort oder Gegenstand. Ich suche weiter.")
        if view.light_level<.018:
            return None
        order.visits[view.position]+=1
        explore=[(order.visits[c],cost,c,route) for c,(cost,route) in paths.items()
                 if route and cost<=12 and bot.safe_route(view,route)]
        if explore:
            _,_,cell,route=min(explore)
            return select(cell,route[-1],"search",route)
        return select(view.position,TURN_RIGHT,"look")

    def after_step(self,env,actions):
        order=self.active
        p=self.proposed
        self.proposed=None
        if order is None:
            return
        b=env.bodies[RECIPIENT]
        if not b.alive:
            self.close_order(env,"interrupted","Eva ist verstorben; der Auftrag endet.")
            return
        if p is not None and p[0]==order.number and actions[RECIPIENT]==p[1]:
            from .state_trial import object_cue
            _,action,origin,held_id,food,water,fatigue=p
            held=env.held(RECIPIENT)
            cue=object_cue(held,True)
            done=(order.intent.startswith("take") and cue_matches(order.intent,cue)
                  or order.intent=="drop" and held_id is not None and held is None
                  or order.intent=="eat" and env.contacts[RECIPIENT]["food_eaten"]>food
                  or order.intent=="drink" and env.contacts[RECIPIENT]["water_drunk"]>water
                  or order.intent=="rest" and (b.sleeping or b.fatigue<fatigue))
            order.steps.append({"tick":env.ticks,"action":env.action_names[action],
                                "position":list(b.position),"held_id":held.id if held is not None else None,
                                "moved":b.position!=origin,"goal_reached":bool(done)})
            if done:
                messages={"take_stick":"Ich habe einen Stock aufgenommen.",
                          "take_burning_branch":"Ich habe einen brennenden Ast aufgenommen.",
                          "drop":"Ich habe den Gegenstand abgelegt.","eat":"Ich habe etwas gegessen.",
                          "drink":"Ich habe Wasser getrunken.","rest":"Ich ruhe mich aus."}
                self.close_order(env,"completed",messages[order.intent])
                return
        if env.ticks>=order.expires:
            self.close_order(env,"expired","Ich konnte den Auftrag bisher nicht ausführen.")

    def snapshot(self):
        return {"schema":"genesis-prophet-v1","recipient":"Eva","language":"de",
                "simulation_base":"37","seed_alone_replays_interventions":False,
                "active_order":self.active.number if self.active else None,
                "messages":list(self.history),"orders":[o.snapshot() for o in self.orders]}
