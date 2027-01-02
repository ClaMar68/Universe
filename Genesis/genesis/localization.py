import re
from pathlib import Path

PHRASES={
"GENESIS / POPULATION":"GENESIS / BEVÖLKERUNG","GENESIS / ECOSYSTEM":"GENESIS / ÖKOSYSTEM","GENESIS RPI / POPULATION":"GENESIS RPI / BEVÖLKERUNG",
"INDIVIDUAL LEARNING":"INDIVIDUELLES LERNEN","RUNNING":"LÄUFT","FINISHED":"BEENDET","PAUSED":"PAUSIERT","INITIALIZING":"STARTET","ERROR":"FEHLER",
"REAL TIME":"ECHTZEIT","TIME":"ZEIT","GRAPHICS STANDBY":"GRAFIK-RUHEMODUS","Day":"Tag","local solar":"lokale Sonnenzeit","daylight":"Tageslicht",
"Winter":"Winter","Spring":"Frühling","Summer":"Sommer","Autumn":"Herbst","noon preview during fast forward":"Mittagsvorschau im Zeitraffer",
"Observer":"Beobachter","following":"folgt","free flight":"Freiflug","J next living resident":"J nächster lebender Bewohner","measured":"gemessen",
"Population":"Bevölkerung","alive":"lebend","deceased":"verstorben","nearby":"in der Nähe","Fire":"Feuer","human ignitions":"menschliche Zündungen","new from sparks":"durch Funken",
"Tools":"Werkzeuge","flakes made":"Abschläge hergestellt","used":"genutzt","successful uses":"erfolgreiche Anwendungen","Warmth":"Wärme","effective covers":"wirksame Bedeckungen","helpful ground fires":"wärmende Bodenfeuer",
"Community":"Gemeinschaft","encounters":"Begegnungen","pairs":"Paare","Sharing":"Teilen","Successful imitation":"Erfolgreiches Nachahmen","Water":"Wasser","vessels filled":"Gefäße gefüllt","L drunk":"L getrunken","L carried":"L getragen","L stored":"L gelagert",
"Experience":"Erfahrung","remembered":"erinnert","reproduced":"reproduziert","forecast choices":"vorausschauende Entscheidungen","Research":"Forschung","open":"offen","tests":"Versuche","repeated":"wiederholt","contrasts":"Vergleiche",
"Learning":"Lernen","confirmed":"bestätigt","joint":"gemeinsam","captures":"Fänge","age":"Alter","y":"J","male":"männlich","female":"weiblich","DECEASED":"VERSTORBEN","ASLEEP":"SCHLÄFT","MOVING":"BEWEGT SICH","AWAKE":"WACH",
"Health":"Gesundheit","energy":"Energie","fear":"Angst","Hunger":"Hunger","thirst":"Durst","fatigue":"Müdigkeit","Mood":"Stimmung","survival drive":"Überlebensdrang","curiosity":"Neugier",
"Intimacy":"Intimität","offspring":"Nachwuchs","attachment":"Bindung","Attachment need":"Bindungsbedürfnis","Drives":"Triebe","intimacy":"Intimität","children":"Kinder","bond":"Bindung","Bond drive":"Bindungsdrang",
"Ambient":"Umgebung","felt":"gefühlt","not shivering":"zittert nicht","shivering":"Zittern","Cold load":"Kältebelastung","heat load":"Hitzebelastung","smoke":"Rauch",
"Fire warmth":"Feuerwärme","shelter places":"Schutzplätze","shelter":"Schutz","inside":"drinnen","outside":"draußen","Vision":"Sicht","nominal":"nominell",
"Food cue":"Nahrungshinweis","Water cue":"Wasserhinweis","seen/touched":"gesehen/ertastet","sensed":"wahrgenommen","here":"hier","near":"nah","mid":"mittel","far":"fern","unknown":"unbekannt","none":"keine",
"Eaten":"Gegessen","drunk":"getrunken","Eat":"Essen","drink":"Trinken","successes":"Erfolge","Carried water":"Mitgeführtes Wasser","Collected":"Gesammelt","drank from vessels":"aus Gefäßen getrunken","known fills/uses":"bekannte Füll-/Trinkvorgänge",
"Carried food":"Mitgeführte Nahrung","gathered":"gesammelt","stored":"gelagert","Sleep":"Schlaf","rest":"Ruhen","Walking":"Gehen","idle between steps":"Leerlauf zwischen Schritten","Distance":"Strecke","blocked moves":"blockierte Bewegungen","activity":"Aktivität",
"Shared":"Geteilt","times":"Mal","meat eaten":"Fleisch gegessen","Cumulative damage":"Kumulierte Schäden","decisions":"Entscheidungen","Action":"Aktion","intent":"Absicht","heading":"Richtung","deg":"Grad",
"Goal":"Ziel","route":"Weg","steps":"Schritte","Known cells":"Bekannte Zellen","food":"Nahrung","water":"Wasser","barriers":"Hindernisse","weights":"Gewichte","observed states":"beobachtete Zustände",
"Confidence":"Zuversicht","progress":"Fortschritt","frustration":"Frustration","Joint results":"Gemeinsame Ergebnisse","persistence":"Ausdauer","Threat":"Gefahr","fires seen":"Feuer gesehen","fire cue":"Feuerhinweis",
"Animal sighting":"Tiersichtung","moving":"in Bewegung","still":"ruhig","Peer":"Mitbewohner","affinity":"Zuneigung","known peers":"bekannte Mitbewohner","Family":"Familie","signals":"Signale","reunions":"Wiedersehen",
"Social contact":"Sozialkontakt","family":"Familie","heard":"gehört","Observed successes":"Beobachtete Erfolge","imitation":"Nachahmung","Materials seen":"Materialien gesehen","observed successes":"beobachtete Erfolge",
"Hands":"Hände","last result":"letztes Ergebnis","empty":"leer","burning":"brennt","Nearby material":"Material in der Nähe","Cover":"Bedeckung","area":"Fläche","insulation":"Isolierung",
"3 h forecast":"3-h-Prognose","hunger":"Hunger","cold":"Kälte","heat":"Hitze","Practices":"Praktiken","Open research":"Offene Forschung","created":"erstellt","remembered contexts":"erinnerte Kontexte",
"Research tests":"Forschungsversuche","Changed conditions":"Veränderte Bedingungen","lost effects":"verlorene Effekte","Preparation":"Vorbereitung","animal observations":"Tierbeobachtungen","peer examples":"Beispiele anderer","Open":"Offen",
"WASD fly":"WASD fliegen","Q/E height":"Q/E Höhe","Arrows look":"Pfeile Blickrichtung","Shift boost":"Shift schneller","Ctrl precision":"Strg präzise","Click resident / J next":"Bewohner anklicken / J weiter",
"[ / ] all":"[ / ] alle","V free view":"V freie Sicht","G habitat":"G Lebensraum","C cave":"C Höhle","R river":"R Fluss","T animals":"T Tiere","T wildlife":"T Wildtiere","P food plant":"P Nahrungspflanze","P food":"P Nahrung",
"L fire":"L Feuer","K objects":"K Gegenstände","HOME continent":"POS1 Kontinent","SPACE pause":"LEERTASTE Pause","F time acceleration":"F Zeitraffer","F time":"F Zeitraffer","0 real time":"0 Echtzeit",
"N next day":"N nächster Tag","F1-F8 map":"F1-F8 Karte","F9 graphics standby":"F9 Grafik-Ruhemodus","H HUD":"H Anzeige","ESC save and exit":"ESC speichern und beenden","ESC save":"ESC speichern","Wheel +/-":"Mausrad +/-","1-8 map layer":"1-8 Kartenebene",
"No active wildfire in the detailed habitat":"Kein aktiver Waldbrand im detaillierten Lebensraum","Animal remains":"Tierreste","kg dry matter":"kg Trockenmasse","kg dry":"kg trocken",
"Starting habitat | natural cave and river":"Startgebiet | natürliche Höhle und Fluss","Completed":"Abgeschlossen","days/s":"Tage/s","days":"Tage","Time scale":"Zeitraffer","Cell":"Zelle","estimated ecological stocks":"geschätzte ökologische Bestände",
"Temperature":"Temperatur","Fruit":"Früchte","Berries":"Beeren","Nuts":"Nüsse","Roots":"Wurzeln","Mushrooms":"Pilze","Eggs":"Eier","Small mammals":"Kleine Säugetiere","Birds":"Vögel","Large herbivores":"Große Pflanzenfresser","Fish":"Fische","Predators":"Raubtiere","Insects":"Insekten",
"Food: approximate dry mass":"Nahrung: geschätzte Trockenmasse","Animals: estimated counts":"Tiere: geschätzte Anzahl","Ocean: marine ecosystem not simulated":"Ozean: Meeresökosystem nicht simuliert","Flight":"Flug","Individual animals":"Einzeltiere","mammals":"Säugetiere","birds":"Vögel","fish":"Fische","insects":"Insekten",
"River":"Fluss","estimated":"geschätzt","Wind":"Wind","Cloud index":"Wolkenanteil","Within 100 m of habitat":"Im Umkreis von 100 m","food plants with stock":"Nahrungspflanzen mit Bestand","land animals":"Landtiere","Plant":"Pflanze","Animal":"Tier","No living land animal in this local sample":"Kein lebendes Landtier in dieser Stichprobe","G: visit the detailed habitat and visible wildlife":"G: detaillierten Lebensraum mit sichtbaren Wildtieren besuchen",
"Error":"Fehler","CONTINENT":"KONTINENT","estimated population":"geschätzte Population","Aquatic invertebrates":"Wirbellose Wassertiere","Plant food":"Pflanzliche Nahrung","Relative density":"Relative Dichte","bright":"hell","estimated count":"geschätzte Anzahl","/cell":"/Zelle","White brackets: observer cell":"Weiße Klammern: Beobachterzelle",
"cold_load":"Kältebelastung","flame":"Flamme","Moon":"Mond","heat_load":"Hitzebelastung","repeated findings":"reproduzierte Ergebnisse","Final observation":"Abschlussbericht","independent learners":"unabhängig Lernende","seed":"Startwert","preparing resident body models":"Körpermodelle werden vorbereitet","Preparing connected river valley, cave and living habitat":"Flusstal, Höhle und Lebensraum werden vorbereitet",
"Habitat geometry prepared in":"Lebensraumgeometrie erstellt in","opening window":"Fenster wird geöffnet","habitat cells":"Lebensraumzellen","Graphics standby":"Grafik-Ruhemodus","simulation controls unchanged":"Simulationssteuerung unverändert","Graphics resumed; showing the current simulation.":"Grafik fortgesetzt; aktueller Simulationsstand.",
"Shared living habitat":"Gemeinsamer Lebensraum","Continent without humans":"Kontinent ohne Menschen","3D observer ready":"3D-Beobachter bereit","read-only terrain and water":"Gelände und Wasser (nur Beobachtung)","no population":"keine Bevölkerung","shared habitat":"gemeinsamer Lebensraum",
"from vessels":"aus Gefäßen","tools used":"genutzte Werkzeuge","warmth":"Wärme","covers":"Bedeckungen","fires":"Feuer","community":"Gemeinschaft","shares":"Teilungen","successful imitations":"erfolgreiche Nachahmungen","research":"Forschung","repeated findings":"reproduzierte Ergebnisse","fire":"Feuer","Ecosystem":"Ökosystem","Position":"Position",
}
TERMS={
"Ocean":"Ozean","Lake":"See","Grassland":"Grasland","Temperate forest":"Gemäßigter Wald","Dry woodland":"Trockener Wald","Steppe":"Steppe","Wetland":"Feuchtgebiet","Alpine":"Alpin","Snow and ice":"Schnee und Eis","Rocky terrain":"Felsgelände","wild fruit":"Wildfrüchte","nuts and seeds":"Nüsse und Samen","edible roots":"Essbare Wurzeln","rabbit":"Kaninchen","deer":"Hirsch","stone":"Stein","flint":"Feuerstein","pyrite":"Pyrit","wood":"Holz","bark":"Rinde","fiber":"Faser","grass":"Gras","leaf":"Blatt","clay":"Ton","hide":"Fell","bone":"Knochen","sinew":"Sehne","meat":"Fleisch","carcass":"Tierkörper","seed_shell":"Samenschale","gourd_husk":"Kürbisschale","hollow_wood":"Hohlholz","fruit":"Frucht","berries":"Beeren",
"small_mammals":"Kleine Säugetiere","large_herbivores":"Große Pflanzenfresser","small mammals":"Kleine Säugetiere","large herbivores":"Große Pflanzenfresser","aquatic_invertebrates":"Wirbellose Wassertiere","predators":"Raubtiere","wild_horse":"Wildpferd","wild_cattle":"Wildrind","wild_sheep":"Wildschaf","wild_goat":"Wildziege",
"north":"Norden","east":"Osten","south":"Süden","west":"Westen","eat":"Essen","drink":"Trinken","rest":"Ruhen","turn_left":"Links drehen","turn_right":"Rechts drehen","orient":"Orientieren","signal":"Signalisieren","bond_offer":"Bindungsangebot","offspring_offer":"Nachwuchsangebot","gather":"Sammeln","drop":"Ablegen","watch":"Beobachten","share_food":"Nahrung teilen",
"pick_material":"Material aufheben","put_material":"Material ablegen","strike_material":"Material schlagen","scrape_material":"Material schaben","wrap_material":"Material umwickeln","unwrap_material":"Bedeckung ablegen","heat_material":"Material erhitzen","taste_material":"Material probieren","shape_material":"Material formen","dip_material":"Material eintauchen","pour_material":"Ausgießen","catch_animal":"Tier fangen",
"no_effect":"Keine Wirkung","cooked":"Gegart","cut":"Geschnitten","drank_retained_water":"Gesammeltes Wasser getrunken","fracture":"Bruch","heated":"Erwärmt","heated_food":"Nahrung erwärmt","ignited_by_contact":"Durch Kontakt entzündet","ignited_by_spark":"Durch Funken entzündet","picked":"Aufgehoben","picked_fruit":"Frucht gepflückt","placed":"Abgelegt","poured_out":"Ausgegossen","retained_water":"Wasser gehalten","shaving":"Span","spark":"Funken","transferred_water":"Wasser umgefüllt","unwrapped":"Bedeckung abgelegt","wrapped":"Umwickelt","burned_food":"Nahrung verbrannt","soaked_fruit":"Frucht eingeweicht","softened_fruit":"Frucht aufgeweicht","too_hot_to_eat":"Zu heiß zum Essen","resource_changed":"Ressource verändert","moved":"Bewegt","relief":"Erleichterung","peer_present":"Mitbewohner anwesend",
"failure":"Fehlschlag","novel_result":"Neues Ergebnis","observed_example":"Beobachtetes Beispiel","effect_lost":"Wirkung verloren","effect lost":"Wirkung verloren","novel result":"Neues Ergebnis","observed example":"Beobachtetes Beispiel",
"observe_delayed_effect":"Verzögerte Wirkung beobachten","use_experienced_warmth":"Bekannte Wärme nutzen","seek_experienced_warmth":"Bekannte Wärme suchen","prepare_experienced_action":"Bekannte Aktion vorbereiten","repeat_experienced_action":"Bekannte Aktion wiederholen",
"research_seek_context":"Forschungskontext suchen","research_test":"Forschungsversuch","research_prepare":"Forschung vorbereiten","research_observe_animal":"Tier erforschen","research_observe_peer":"Mitbewohner beobachten","urgent_water_cue":"Dringender Wasserhinweis","urgent_water_search":"Dringende Wassersuche",
"remembered_water_use":"Bekannte Wassernutzung","probe_contained_liquid":"Flüssigkeit prüfen","remembered_water_collection":"Bekanntes Wassersammeln","seek_water_to_collect":"Wasser zum Sammeln suchen","recover_experienced_vessel":"Bekanntes Gefäß zurückholen","seek_experienced_vessel":"Bekanntes Gefäß suchen",
"orient_joint_peer":"Zum Partner orientieren","approach_joint_peer":"Partner aufsuchen","demonstrate_discovery":"Entdeckung vorführen","watch_joint_peer":"Partner beobachten","watch_demonstration":"Vorführung beobachten","joint_reproduce":"Gemeinsam reproduzieren","accept_discovery":"Entdeckung annehmen","invite_discovery":"Zur Entdeckung einladen","wait_discovery_response":"Auf Antwort warten","try_capture_animal":"Tierfang versuchen","pursue_visible_animal":"Sichtbares Tier verfolgen",
"sleep":"Schlafen","avoid_perceived_danger":"Wahrgenommene Gefahr meiden","imitate_observed_action":"Beobachtete Handlung nachahmen","learned_choice":"Gelernte Entscheidung","explore":"Erkunden","retain_experienced_cover":"Bekannte Bedeckung behalten","seek_sleep_space":"Schlafplatz suchen","food_contamination":"Nahrungsmittelkontamination","food_heat":"Verbrennung durch heiße Nahrung","natural_age_limit":"Natürliche Altersgrenze","thirst":"Durst","hunger":"Hunger","cold":"Kälte","heat":"Hitze","smoke":"Rauch","exhaustion":"Erschöpfung","starvation":"Verhungern","dehydration":"Verdursten",
}
# Exact word boundaries keep identifiers and names from partial replacements.
PATTERN=re.compile(r"(?<![\w])(?:"+"|".join(re.escape(k) for k in sorted(PHRASES|TERMS,key=len,reverse=True))+r")(?![\w])")
WORDS=TERMS|PHRASES


def display(text,language="en"):
    return PATTERN.sub(lambda m:WORDS[m.group()],str(text)) if language=="de" else str(text)


def term(value,language):
    if language!="de" or not isinstance(value,str):
        return value
    if value in TERMS:
        return TERMS[value]
    for prefix,label in (("urgent_","Dringend: "),("seek_","Suchen: "),("orient_","Orientieren: "),("investigate_","Untersuchen: "),("probe_","Prüfen: "),("experienced_","Erfahren: "),("separated_","Getrennt: "),("tasted_","Probiert: ")):
        if value.startswith(prefix):
            return label+str(term(value[len(prefix):],language))
    return display(value,language)


def save_readable_reports(path,report,findings,language):
    de=language=="de"
    d=report.get("development",{})
    rows=[f"Genesis Population {report['version']} | {display('seed',language)} {report['seed']}",
          ("Entwicklung und Forschung" if de else "Development and research"),
          f"{display('Day',language)} {report['day']+report['local_second']/86400.:.2f}",
          f"{display('Population',language)}: {d.get('alive',report.get('alive_count',0))} / {d.get('initial_population',report.get('founder_count',0))} {display('alive',language)}",
          "",("Todesfälle" if de else "Deaths")]
    for v in report.get("death_diagnostics",[]):
        rows.append(f"{v['actor']} | {display('Day',language)} {v['day']+v['second']/86400.:.2f} | {term(v['primary_cause'],language)} | {display('Action',language)}: {term(v['last_action'],language)}")
        rows.append(" | ".join(f"{display(k,language)} {v[k]:.0%}" for k in ("hunger","thirst","fatigue","cold_load","heat_load") if k in v))
    sections=(
        ("fire","Feuer","Fire",{"successful_ignitions":"Erfolgreiche Zündungen","spark_ignitions":"Zündungen durch Funken","fire_transfer_ignitions":"Zündungen durch Übertragung","sparks":"Funken","spark_no_suitable_fuel":"Funken ohne geeigneten Brennstoff","spark_with_suitable_fuel":"Funken mit geeignetem Brennstoff","human_ground_fire_hours":"Brenndauer am Boden (Objektstunden)","human_held_fire_hours":"Brenndauer in der Hand (Objektstunden)"}),
        ("tools","Werkzeuge","Tools",{"sharp_flakes_produced":"Scharfe Abschläge hergestellt","distinct_manufactured_tools_used":"Unterschiedliche hergestellte Werkzeuge genutzt","successful_tool_uses":"Erfolgreiche Werkzeuganwendungen"}),
        ("water","Wasser","Water",{"formed":"Gefäße geformt","clay_fired":"Ton gebrannt","filled_by_people":"Gefäße gefüllt","vessels_drunk_from":"Gefäße zum Trinken genutzt","vessels_transported":"Gefäße transportiert","drunk_l":"Aus Gefäßen getrunken (L)","direct_drunk_l":"Direkt getrunken (L)","carried_l":"Getragen (L)","stored_in_handled_vessels_l":"In benutzten Gefäßen gelagert (L)","critical_person_hours":"Personenstunden mit kritischem Durst","source_empty_attempts":"Versuche an leeren Wasserquellen","failed_paths":"Fehlgeschlagene Wege"}),
        ("food_processing","Nahrungsverarbeitung","Food processing",{"carcasses_from_fire":"Tierkörper durch Feuer","food_cooked_meat":"Fleisch gegart","food_cooked_carcass":"Tierkörper gegart","food_cooked_fruit":"Früchte gegart","food_cooked_berries":"Beeren gegart","food_burned_items":"Verbrannte Nahrungsobjekte","food_burned_kg":"Verbrannte Nahrung (kg)","fruit_softened":"Früchte aufgeweicht","meat_raw_kg_eaten":"Rohes Fleisch gegessen (kg)","meat_cooked_kg_eaten":"Gegartes Fleisch gegessen (kg)"}),
        ("community","Gemeinschaft","Community",{"distinct_contact_pairs":"Unterschiedliche Kontaktpaare","contact_encounters":"Begegnungen","contact_pair_hours":"Kontaktstunden (Paare)","food_shares":"Nahrung geteilt","shared_food_kg":"Geteilte Nahrung (kg)","observed_successes":"Beobachtete Erfolge","successful_imitations":"Erfolgreiche Nachahmungen"}),
    )
    for key,german,english,labels in sections:
        if key not in report:
            continue
        rows.extend(("",german if de else english))
        rows.extend(f"{labels[k] if de else k.replace('_',' ').capitalize()}: {v}" for k,v in report[key].items() if k in labels)
    if "warmth" in report:
        rows.extend(("", "Wärme" if de else "Warmth"))
        for key,label in (("clothing","Kleidung"),("ground_fire","Bodenfeuer")):
            sub=report["warmth"][key]
            rows.append(f"{label if de else key.replace('_',' ')}: "+", ".join(f"{({'effective_items':'wirksame Bedeckungen','effective_sources':'wirksame Quellen','people_warmed':'gewärmte Personen','person_hours':'Personenstunden','wrapped_actions':'erfolgreiche Umwicklungen','worn_person_hours':'Tragezeit (Personenstunden)','worn_cold_person_hours':'Tragezeit bei Kälte (Personenstunden)','insufficient_cold_person_hours':'zu geringe Wärmewirkung bei Kälte (Personenstunden)','mean_worn_heat_gain_c':'mittlerer Temperaturgewinn (°C)','exposure_person_hours':'Wärmeexposition durch Bodenfeuer (Personenstunden)','all_fire_exposure_person_hours':'Wärmeexposition durch alle Feuer (Personenstunden)'}.get(k,k)) if de else k.replace('_',' ')} {v}" for k,v in sub.items()))
    if "foresight" in d:
        rows.extend(("", "Geplante Wiederholungsversuche" if de else "Planned repetition attempts"))
        for k,label in (("practical_repeat","Versuche"),("practical_reproductions","Übereinstimmende Ergebnisse"),("useful_reproductions","Davon mit unmittelbarem Nutzen"),("practical_failed","Abweichende Ergebnisse"),("practical_missing_memory","Nicht mehr gespeicherte Erwartungen"),("practical_interrupted","Unterbrochene Versuche")):
            rows.append(f"{label if de else k.replace('_',' ')}: {d['foresight'].get(k,0)}")
    rows.extend(("",("Vollständige Messwerte und technische Kennungen: population_report.json" if de else "Complete measurements and technical identifiers: population_report.json")))
    research=[f"Genesis Population {findings['version']} | {display('seed',language)} {findings['seed']}",
              ("Forschung: Kombination aus Handlung, Material und Ergebnis" if de else "Research: combination of action, material and result"),
              (f"Unterschiedliche beobachtete Ergebnisse: {findings['distinct_observed_signatures']}" if de else f"Distinct observed signatures: {findings['distinct_observed_signatures']}"),
              (f"Unterschiedliche reproduzierte Ergebnisse: {findings['distinct_reproduced_signatures']}" if de else f"Distinct reproduced signatures: {findings['distinct_reproduced_signatures']}"),""]
    for v in findings["findings"]:
        mat=", ".join(str(term(m,language)) for m in v["materials"]) or "-"
        research.append(f"{term(v['action'],language)} | {mat} | {term(v['result'],language)}")
        research.append(" | ".join(f"{label}: {v[k]}" for k,label in (
            ("observations","Beobachtungen" if de else "Observations"),("tests","Versuche" if de else "Tests"),("successful_tests","Erfolge" if de else "Successes"),("reproductions","Wiederholungen" if de else "Reproductions"),("useful_reproductions","Nützliche Wiederholungen" if de else "Useful reproductions"))))
        research.append(("Erstbeobachter: " if de else "First observer: ")+str(v["first_observer"] or "-")+" | "+("Reproduzierende: " if de else "Reproducing: ")+(", ".join(v["reproducing_people"]) or "-"))
    if findings.get("planned_repetition_results"):
        research.extend(("", "Gezielte Wiederholungen: erwartet / tatsächlich (Anzahl)" if de else "Planned repetitions: expected / actual (count)"))
        for v in findings["planned_repetition_results"]:
            research.append(f"{term(v['action'],language)} | {term(v['expected'],language)} / {term(v['actual'],language)} | {v['count']}")
    for name,lines in (("population_report.txt",rows),("research_report.txt",research)):
        target=Path(path)/name
        temp=target.with_suffix(".txt.tmp")
        temp.write_text("\n".join(lines)+"\n",encoding="utf-8")
        temp.replace(target)
