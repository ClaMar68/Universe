from math import isfinite
from .ecosystem import GUILDS
from .localization import display,term

DIRECTIONS=("N","E","S","W","here")
SOURCES=("none","seen/touched","sensed","remembered")
BANDS=("here","near","mid","far","unknown")


def cue_text(cue,language="en"):
    direction,band,source=cue
    if not source:
        return "none"
    return f"{SOURCES[source]} {'O' if language=='de' and DIRECTIONS[direction]=='E' else DIRECTIONS[direction]} ({BANDS[band]})"


def resident_snapshot(population,person):
    p=person
    b=p.body
    stats=p.counters
    inquiry=p.inquiry.stats
    q=tuple((p.bot.action_names[a],
             item.reason,item.attempts) for a,item in p.inquiry.questions.items())
    peers=tuple(population.people[i].name for i in p.family)
    local=p.material_candidate
    return {
        "sex":p.sex,"death":p.death,"drives":tuple(vars(p.bot.drives).values()),
        "needs":(b.intimacy_need,b.offspring_need,b.attachment_need),
        "cues":tuple(b.resource_cues),"sight":(2.1,7.,26.)[p.light_band],
        "food_sites":len(b.memory.food),"water_sites":len(b.memory.water),
        "shelter_sites":len(p.known_shelter),"blocked":len(p.blocked),
        "family":peers,"known_peers":len(p.peer_memories),"route":len(p.route),
        "goal":p.goal,"threat":p.threat,"known_peer":p.known_peer,
        "animal":None if p.animal_seen is None else (p.animal_seen[2],p.animal_seen[4]),
        "target_material":None if local is None else (local.kind,local.mass),
        "water_vessels":tuple((v.kind,v.water_l,v.capacity_l) for v in population.materials.hands(p) if v.capacity_l>0.),
        "water_known":(len(p.water_fills),len(p.water_uses)),
        "water_collected":stats["water_collected_l"],"water_from_vessels":stats["vessel_water_l_drunk"],
        "counters":{key:stats[key] for key in ("food_kg_eaten","water_l_drunk","food_eaten","water_drunk",
                    "eat_attempts","drink_attempts","sleep_seconds","rest_seconds","walking_seconds",
                    "navigation_idle_seconds","activity_seconds","distance_m","blocked_moves","gathered_kg",
                    "stored_kg","gather_success","drop_success","food_shared_kg","sharing_successes",
                    "social_contact_seconds","family_contact_seconds","heard_peer_seconds","reunions",
                    "observed_successes","imitation_attempts","imitation_successes","observed_material_successes",
                    "material_imitation_successes","need_signals","fire_heat_seconds","smoke_seconds",
                    "shivering_seconds","cold_wakeups","fire_wakeups","sheltered_seconds","meat_kg_eaten")},
        "damage":tuple((k,v) for k,v in sorted(b.cumulative_damage.items())),
        "research":{key:inquiry[key] for key in ("questions_opened","intentional_tests","successful_tests",
                    "changed_condition_tests","reproduced_results","repeated_contrasts","effects_lost",
                    "preparation_steps","animal_observations","peer_examples","targeted_peer_examples")},
        "forecast":p.anticipated or population._needs(p),
        "cognition":p.cognition.snapshot(),"practices":len(p.foresight.practices)+len(p.foresight.consolidated),"reproduced_practices":p.foresight.stats["practical_reproductions"],
        "forecast_choices":p.foresight.stats["choices_with_forecast"],
        "questions":q,"contexts":sum(len(v) for v in p.inquiry.evidence.values()),
        "weights":len(p.bot.weights),"experience_states":len(p.bot.observations),
        "material_trials":sum(p.material_trials.values()),"last_material_result":p.last_material_result,
        "warmth_types":tuple(sorted((k,v) for k,v in p.warmth_memory.items())),
    }


def resident_panels(f,d,language="en"):
    c=d["counters"]
    r=d["research"]
    learning=d.get("cognition",{})
    survival,curiosity,sexual_drive,children,attachment=d["drives"]
    intimate,offspring,bond=d["needs"]
    hours=lambda seconds:seconds/3600.
    status=("DECEASED ("+(d["death"] or "unknown")+")" if not f.alive else
            "ASLEEP" if f.sleeping else "MOVING" if f.moving else "AWAKE")
    hand=", ".join(k+(" (burning)" if burning else "") for k,burning in f.material_hands) or "empty"
    target=d["target_material"]
    goal=d["goal"]
    threat=d["threat"]
    animal=d["animal"]
    left=[
        f"{f.name} | {d['sex']} | age {f.age_days/365.2422:.1f} y | {status}",
        f"Health {f.health:.0%} | energy {1-f.fatigue:.0%} | fear {f.fear:.0%}",
        f"Hunger {f.hunger:.0%} | thirst {f.thirst:.0%} | fatigue {f.fatigue:.0%}",
        f"Mood {f.mood:+.2f} | survival drive {survival:.0%} | curiosity {curiosity:.0%}",
        f"Intimacy {intimate:.0%} | offspring {offspring:.0%} | attachment {bond:.0%}" if not f.child else f"Attachment need {bond:.0%}",
        f"Drives: intimacy {sexual_drive:.0%} | children {children:.0%} | bond {attachment:.0%}" if not f.child else f"Bond drive {attachment:.0%}",
        f"Ambient {f.ambient:.1f} C | felt {f.felt:.1f} C | {'shivering' if f.shivering else 'not shivering'}",
        f"Cold load {f.thermal_load:.0%} | heat load {f.heat_load:.0%} | smoke {f.smoke:.0%}",
        f"Fire warmth {f.fire_heat:.1f} C | shelter {'inside' if f.shelter else 'outside'}",
        f"Vision {d['sight']:.1f} m (nominal) | shelter places {d['shelter_sites']}",
        f"Food cue: {cue_text(d['cues'][0],language)}",
        f"Water cue: {cue_text(d['cues'][1],language)}",
        f"Eaten {c['food_kg_eaten']:.3f} kg | drunk {c['water_l_drunk']:.3f} L",
        f"Eat {c['food_eaten']}/{c['eat_attempts']} | drink {c['water_drunk']}/{c['drink_attempts']} successes",
        "Carried water: "+(", ".join(f"{kind} {amount:.2f}/{cap:.2f} L" for kind,amount,cap in d["water_vessels"]) or "none"),
        f"Collected {d['water_collected']:.2f} L | drank from vessels {d['water_from_vessels']:.2f} L | known fills/uses {d['water_known'][0]}/{d['water_known'][1]}",
        f"Carried food {f.food_kg:.3f} kg | gathered {c['gathered_kg']:.3f} | stored {c['stored_kg']:.3f} kg",
        f"Sleep {hours(c['sleep_seconds']):.1f} h | rest {hours(c['rest_seconds']):.1f} h | shelter {hours(c['sheltered_seconds']):.1f} h",
        f"Walking {hours(c['walking_seconds']):.1f} h | idle between steps {hours(c['navigation_idle_seconds']):.1f} h",
        f"Distance {c['distance_m']:.0f} m | blocked moves {c['blocked_moves']} | activity {hours(c['activity_seconds']):.1f} h",
        f"Shared {c['food_shared_kg']:.3f} kg ({c['sharing_successes']} times) | meat eaten {c['meat_kg_eaten']:.3f} kg",
    ]
    if d["damage"]:
        injuries=[f"{k} {v:.0%}" for k,v in d["damage"] if v>0.001]
        if injuries:
            left.append("Cumulative damage: "+", ".join(injuries))
    right=[
        f"INDIVIDUAL LEARNING | {f.decisions:,} decisions",
        f"Action: {term(f.action,language)} | intent: {term(f.goals,language)}",
        f"Position {f.x:+.1f}, {f.y:+.1f} m | heading {f.heading:.0f} deg",
        f"Goal {goal if goal is not None else 'none'} | route {d['route']} steps",
        f"Known cells {f.learned_cells:,} | food {d['food_sites']} | water {d['water_sites']} | barriers {d['blocked']}",
        f"Learning: {d['weights']:,} weights | {d['experience_states']:,} observed states",
        f"Confidence {learning.get('confidence',.5):.0%} | progress {learning.get('learning_progress',0):.0%} | frustration {learning.get('frustration',0):.0%}",
        f"Joint results {learning.get('joint_reproductions',0)} | captures {learning.get('captures',0)}/{learning.get('capture_attempts',0)} | persistence {learning.get('persistence',.5):.0%}",
        f"Threat: {threat if threat is not None else 'none'} | fires seen {f.fires_seen} | fire cue {f.fire_cue or 'none'}",
        f"Animal sighting: {(GUILDS[animal[0]].replace('_',' ')+' | '+('moving' if animal[1] else 'still')) if animal else 'none'}",
        f"Peer: {f.peer_name or 'none'} | affinity {f.peer_affinity:.0%} | known peers {d['known_peers']}",
        f"Family: {', '.join(d['family']) or 'none'} | signals {c['need_signals']} | reunions {c['reunions']}",
        f"Social contact {hours(c['social_contact_seconds']):.1f} h | family {hours(c['family_contact_seconds']):.1f} h | heard {hours(c['heard_peer_seconds']):.1f} h",
        f"Observed successes {c['observed_successes']} | imitation {c['imitation_successes']}/{c['imitation_attempts']}",
        f"Materials seen {f.materials_seen} | tests {d['material_trials']} | observed successes {c['observed_material_successes']}",
        f"Hands: {hand} | last result: {term(d['last_material_result'],language) or '-'}",
        f"Nearby material: {target[0]+' '+format(target[1],'.2f')+' kg' if target else 'none'}",
        f"Cover: {f.wrapped_material or 'none'} | area {f.wrapped_area:.2f} m2 | insulation {f.insulation:.0%}",
        f"Fire warmth {hours(c['fire_heat_seconds']):.1f} h | smoke {hours(c['smoke_seconds']):.1f} h | shivering {hours(c['shivering_seconds']):.1f} h",
        "3 h forecast: hunger {:.0%} | thirst {:.0%} | fatigue {:.0%} | cold {:.0%} | heat {:.0%}".format(*d["forecast"]),
        f"Practices: {d['practices']} remembered | {d['reproduced_practices']} reproduced | {d['forecast_choices']} forecast choices",
        f"Open research {len(d['questions'])} | created {r['questions_opened']} | remembered contexts {d['contexts']}",
        f"Research tests {r['intentional_tests']} | successes {r['successful_tests']} | repeated {r['reproduced_results']}",
        f"Changed conditions {r['changed_condition_tests']} | contrasts {r['repeated_contrasts']} | lost effects {r['effects_lost']}",
        f"Preparation {r['preparation_steps']} | animal observations {r['animal_observations']} | peer examples {r['peer_examples']}",
    ]
    if d["questions"]:
        right.append("Open: "+", ".join(a+" ("+reason.replace("_"," ")+")" for a,reason,_ in d["questions"]))
    return display("\n".join(left),language),display("\n".join(right),language)


def ray_box_fraction(origin,end,lower,upper):
    lo,hi=0.,1.
    for a,b,mn,mx in zip(origin,end,lower,upper):
        if not all(isfinite(v) for v in (a,b,mn,mx)):
            return None
        delta=b-a
        if abs(delta)<1e-12:
            if a<mn or a>mx:
                return None
            continue
        first,second=sorted(((mn-a)/delta,(mx-a)/delta))
        lo=max(lo,first)
        hi=min(hi,second)
        if lo>hi:
            return None
    return lo


def nearest_resident(rays):
    hits=[]
    for index,origin,end,lower,upper in rays:
        hit=ray_box_fraction(origin,end,lower,upper)
        if hit is not None:
            hits.append((hit,index))
    return min(hits)[1] if hits else None
