# Genesis Population 1.2 – Rohstoffe und erste Technologie

Seit diesem Stand gibt es neben dem unveränderten Laborversuch (`--life-test`), der bewohnerlosen Ökologie (`--ecosystem`) und der manuellen Körperansicht (`--inhabitant`) den Experimentmodus `--population`. Er verwendet den gespeicherten Kontinent und das Habitat aus Ecosystem 2.1, nicht eine zusätzliche künstliche Testarena. Start: 01.07.2026, 08:00 lokale mittlere Sonnenzeit (Sommer am nördlichen Standardstandort). Der bewohnerlose Ökosystemmodus beginnt weiterhin am 01.01.2026. Die Kontinentdatei wird nicht verändert.

```powershell
Set-Location C:\programming\Universe
cmd.exe /d /c "git pull --ff-only origin main 2>&1"
Set-Location Genesis
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --population --days 730 2>&1"
```

Adam und Eva starten als Erwachsene (Modellalter 20 Jahre) in derselben natürlichen Felshöhle, ohne bereitgestellte Vorräte oder Werkzeuge. Beide verwenden die vorhandenen individuellen Körpernetze. Zwei getrennte Instanzen des bewährten Merkmals-Q-Lerners starten mit leeren Gewichten, unterschiedlichen reproduzierbaren Zufallsseeds und individuellen Antriebsstärken. Es werden keine im Labor erlernten Gewichte, Orte oder Gegenstände als Weltwissen übernommen. Der Standardseed der Ökologie bleibt reproduzierbar; `--seed` erlaubt andere Versuche. Eine laufende Welt kann noch nicht aus den Auswertungsdateien fortgesetzt werden.

## Schnittstelle und Lernmodell

- Eigenständige Entscheidungen jeweils alle 30 simulierten Sekunden; eine Bewegung besteht aus bis zu fünf 2-m-Schritten auf dem tatsächlichen Gelände. Die Darstellung interpoliert mit 1,15 m/s bis zum Ziel des Schritts. Nicht zurückgelegte Zeit bleibt Beobachtungs- bzw. Entscheidungszeit. Das ist keine detaillierte biomechanische Bewegungsintegration.
- Höhen, Flussufer, Höhlenwand, Bodenhindernisse und Neigung werden geprüft; die Figuren dürfen sich dieselben Wegzellen teilen. Die Beobachtung erfolgt in einem 512 × 512 m großen Detailgebiet; darüber hinaus ist der Kontinent nur als Landschaft und aggregiertes Ökosystem vorhanden.
- Wahrnehmung durch begrenztes Sichtfeld, Entfernung und modellierte Verdeckung am Gelände/Höhlenraum und Baumstämmen. Tageslicht, Dämmerung und Höhlentiefe begrenzen die Sicht. Der Fluss ist im erreichbaren akustischen Bereich als Richtung wahrnehmbar; keine allwissende Wegkarte. Ortsgedächtnis und Routenbildung nutzen wahrgenommene Zellen und erfahrene Hindernisse. Die unmittelbare Standprüfung verhindert Bewegungen durch feste Geometrie.
- Körperbedürfnisse, angeborene Aufmerksamkeits-/Erkundungsantriebe, körperliche Konsequenzen, beobachtete Handlungserfolge, eigenes Lernen, abstrakte soziale Bindungs- und Nachwuchsangebote, Affekt-/Furchtsignale. Keine vollumfängliche Umsetzung des V37-Labors: die Spezialhandlungen für Gefäße, Jagd/Verteidigung und Prophetendialog sowie komplexe Werkzeuge fehlen weiterhin. Die Materialinteraktionen der großen Welt werden eigenständig gelernt. Wiederholte Beobachtung ist kein eigener erfolgreicher Versuch. Soziale Nähe kann Bedürfnisrelief auslösen; beobachtete Handlungen können am entsprechenden Ort nachgeahmt werden, ohne Erfolg vorab zu garantieren.
- Eine Kombination aus gelerntem Merkmalswert und bedürfnis-/neugierabhängigen Versuchs- und Suchimpulsen entscheidet. Suchimpulse sind angeborene modellierte Aufmerksamkeit für wahrgenommene Wasser-/Pflanzenreize, keine vortrainierte Karte oder vorgegebene Folge von Aufgaben. Erfolg und Enttäuschung beeinflussen die lernbaren Werte. Die Tiere verwenden ihre bisherige individuelle regelbasierte Steuerung. Kleine Säuger, Landvögel und größere Pflanzenfresser reagieren zusätzlich auf wahrgenommene Menschen in ihrer Nähe; jagende Tiere greifen Menschen noch nicht an.
- Hunger, Durst, Müdigkeit, Schlaf, vereinfachte Wärmelast und Gesundheit basieren auf derselben Simulationsuhr. Kälte kann bei längerem Aufenthalt außerhalb der Höhle Gesundheit kosten. Wärme, Nahrung und Schlaf können zur Erholung beitragen; eine Rückkehr in die Höhle wird nicht erzwungen. Physiologische Schwellen, Trockenmassebedarf, Sichtreichweiten, Temperaturkomfort und Schadensraten sind experimentelle Modellannahmen, keine medizinisch oder paläoanthropologisch kalibrierten Werte. Kein garantierter Überlebenszeitraum; Tod ist endgültig.
- Nahrung, die wirklich von einer Pflanze entnommen wird, wird auch aus dem lokalen und kontinentalen Bestand abgezogen. Nahrungsaufnahme und Trinken sind reale Modelltransaktionen, keine intrinsischen Punkte. Trinken entnimmt Wasser aus demselben Budget wie die Tiere. Sammeln, Tragen, Ablegen, erneutes Aufnehmen und Verfall sind mengenbilanziert. Vorräte regenerieren nicht; markierte Haufen stehen stellvertretend für aktuell gelagerte Trockenmasse. Die Welt hat noch keine vollständige Nährstoff-, Krankheits-, Trinkwasserqualitäts-, Material- oder Mikrobiologie-Simulation. Die gegenseitige Nahrungskonkurrenz ist modelliert, nicht die Verwertung jeder konkreten Pflanzenart.
- Die beiden Personen können sterben, werden nicht ersetzt und entscheiden unabhängig. Bindung und Nachwuchsangebote bleiben abstrakte soziale Signale. Fortpflanzung, Kinder, Generationenwechsel, Vererbung und genetische Körperentwicklung sind in diesem ersten Weltversuch noch nicht implementiert.

## Wetter, Feuer und Wärme (Population 1.1)

- Die Sommerstarttemperatur und saisonalen essbaren Frucht-/Beerenbestände folgen dem vorhandenen Klimamodell; die Bestände werden aus vorhandener pflanzlicher Biomasse gebildet. Herbst und Winter laufen danach unverändert im Jahreszyklus weiter. Die Höhle dämpft Temperaturschwankungen abhängig von der Tiefe; Schatten und geringere Strahlung können im Sommer kühlen. Die Körperwärmebilanz enthält jetzt auch Hitzestress, zusätzliche Verdunstungsbelastung (Durst) und laufende Temperaturprüfung im Schlaf.
- Lokale Gewitter sind reproduzierbare, probabilistische Ereignisse bei geeigneter saisonaler Temperatur und Feuchte. Regen, Böen und Wolken verändern sich; die Niederschlagsverteilung ist räumlich vereinfacht. Blitze schlagen unabhängig von den Bewohnern in Detailgebietszellen ein. Entzündung hängt von Brennstoff und Feuchte ab; Feuer breitet sich abhängig von Wind und Brennstoff aus, erlischt bei Nässe oder verbrauchtem Brennstoff. Die 8-m-Brandsimulation bucht verbrannte Trockenmasse und verbrannte Nahrung aus dem Ökosystem aus; Wasser und Höhlenfläche sind unbrennbar. Verkohlte Zellen und verlorene Nahrungsstellen bleiben sichtbar.
- Sichtbare Flammen, Rauch und Wärmeeinwirkung entstehen aus den berechneten Brandzellen. Tiere können aus der unmittelbaren Gefahrenzone fliehen. Adam und Eva nehmen Feuer über Sicht, Wärmeeinwirkung und Rauch wahr; Feuerzellen gelangen erst nach Sichtkontakt in das individuelle Gedächtnis. Bei Tageslicht können sichtbare Rauchfahnen im vereinfachten Fernsichtmodell auch eine grobe Suchrichtung liefern; kein genauer Standort ohne Sichtkontakt. Neugier kann zu einem Annäherungsversuch führen. Rauch und Hitze können schädigen und Schlaf unterbrechen. Die Körper lernen aus den Konsequenzen; keine garantierte Entdeckung oder automatische Beherrschung des Feuers. Seit 1.2 können kleine brennbare Gegenstände Feuer aufnehmen, weitertragen und auf andere Materialien übertragen.
- Das Modell ist eine qualitative, lokale Waldbrand- und Wetterannäherung, kein meteorologisch kalibrierter Vorhersagesimulator. Kein Gebäudebrand, detaillierter Rauchtransport in Höhlen, Blitzverletzungsmodell oder vollständige Regeneration abgebrannter Baumvegetation. Wetterparameter und körperliche Schadensraten sind experimentelle Modellwerte. Bei schneller Zeitbeschleunigung können kurze Blitze zwischen Bildframes liegen; Ereignisse bleiben im Bericht. Die Jahresuhr ist für alle Bewohner, Tiere und den Beobachter identisch.
- Quellen für die zugrunde liegenden Mechanismen: [NPS – Cave climate and airflow](https://www.nps.gov/grba/learn/nature/airflow-and-cave-climate.htm), [National Weather Service – Dry thunderstorms](https://www.weather.gov/abq/clifeature2010drythunderstorms).

## Materialien und größere Pflanzenfresser (Population 1.2)

- Vorhandene kontinentale Pflanzenfresser-Kohorten liefern für die gemeinsame Detailregion nach Möglichkeit sechs Individuen: Hirsch, Wildschaf, Wildziege, Wildpferd, Wildrind und einen weiteren Hirsch. Kaninchen befinden sich in der Kleinsäugergruppe. Diese Arten sind lokale Varianten der vorhandenen ökologischen Gruppen, keine vollständig artspezifische kontinentale Populationssimulation. Größe und Futter-/Wasserbedarf unterscheiden sich vereinfacht; die Tiere altern, vermehren sich bei geeigneten Partnern derselben Art und können sterben. Pflanzenfresser fliehen bei Bedrohung; keine Jagd auf Menschen.
- Ein registrierter toter Landsäuger oder Vogel bleibt mit seiner verbleibenden Trockenmasse am Todesort. Er wird nicht zugleich als Detritus gutgeschrieben. Haut, Fleisch, Knochen und Sehnen sind in vereinfachten Anteilen verfügbar; bearbeitete oder verweste Teile werden abgezogen. Verwesung führt Trockenmasse dem Nährstoffbestand wieder zu. Rohe Fleischaufnahme kann gesundheitliche Folgen haben. Kadaver werden ohne blutige Darstellung gezeigt.
- Steine, Feuerstein, Pyrit, Äste, Rinde, Fasern, trockenes Gras, Laub und Lehm werden deterministisch in der Landschaft innerhalb des 512-m-Detailgebiets verteilt, überwiegend in plausiblen Habitaten. Organisches Material wird aus der bestehenden Detritus-/Brennstoffreserve abgezogen; geologische Objekte sind angenäherte Vorkommen und keine gemessenen Lagerstätten. Kein Wiederauffüllen verschwundener Gegenstände. Langfristige natürliche Neuproduktion beweglicher Rohstoffe ist noch offen.
- Rohstoffe besitzen endliche Masse, sichtbare Materialmerkmale, Härte, Bruchneigung, Flexibilität, Fläche, Wärmeisolation, Feuchte, Alter, Brennbarkeit und Schärfe. Zwei Handplätze, ein einfacher Körperüberwurf und Ablage auf dem Boden sind modelliert. Allgemeine Aktionen aufnehmen, ablegen, schlagen, schaben, umwickeln, abnehmen, erhitzen und probieren stehen beiden Lernmodellen zur Verfügung. Feuerstein/Pyrit können Funken erzeugen, die trockenes geeignetes Material entzünden können; schlagende harte Materialien können scharfe Abschläge erzeugen. Aus einer scharfen Kante und geeignetem weichem Material können getrennte Teile entstehen. Diese Reaktionsregeln sind vereinfachte Materialphysik, keine der KI vorausbekannten Rezepte oder Erfolgsgarantien. Keine allgemeine 3D-Kollisions- oder Handfertigkeits-/Nähsimulation, keine Gerbung oder komplexe Gefäße/Werkzeugkombinationen. Lehm ist vorerst ein formbares, aufnehmbares Material.
- Bekannte Objekte ergeben sich aus Sicht und Kontakt in der eigenen Wegzelle. Ausprobieren und beobachtete Erfolge können Lernwerte beeinflussen. Neuartige erfolgreiche Wechselwirkungen geben einen einmaligen Neugierimpuls; wiederholtes Aufheben/Ablegen zählt nicht automatisch erneut als Entdeckung. Ein Körperüberwurf reduziert den effektiven Wärmeverlust gemäß seiner Fläche, Isolationsfähigkeit und Feuchte; ein nasser oder kleiner Überwurf schützt weniger. Überhitzung bleibt möglich. Bei Kälte kann Schlaf unterbrochen werden; Zittern erhöht den Energiebedarf und wirkt begrenzt gegen Kälte. Die Jahreszeiten, äußeren Temperaturen und natürlichen Ressourcenzyklen werden nicht entschärft. Kein vorgegebenes Wissen über den Winter und keine garantierte Vorbereitung.
- Kleine Feuer sind an tatsächlich brennende Gegenstände gebunden, können durch Kontakt oder Funken entstehen, Brennstoff verbrauchen, sich auf anderes Brennmaterial beziehungsweise Waldbrandzellen ausbreiten und erlöschen. Wärme und Rauch wirken auch in der Höhle vereinfacht; keine detaillierte Luftströmungs- oder Verbrennungssimulation. Ein brennender Gegenstand kann den Träger schädigen. Die Beobachtergrafik rendert getragene Gegenstände, einfache Überwürfe, sichtbare Rohstoffe und Kadaver als angenäherte 3D-Geometrien.
- Wissenschaftlicher Hintergrund: [Smithsonian – Early human tool kit](https://humanorigins.si.edu/education/fun-facts/early-human-tool-kit), [Stapert & Johansen – Flint and pyrite: making fire in the Stone Age](https://doi.org/10.1017/S0003598X00065510). Materialwerte, Tiergrößen, Bestandsdichte und Reaktionswahrscheinlichkeiten sind bewusst als experimentelle Modellannahmen zu verstehen.

## Beobachtersteuerung

| Taste | Funktion |
| --- | --- |
| 1 / 2 | Adam / Eva beobachten, mit Kameranachführung |
| V | Freier Beobachter |
| WASD, Q/E, Pfeiltasten | Freiflug; beendet gegebenenfalls die Kameranachführung |
| G / C / R | Startregion / Höhle / Fluss |
| T / P | Tier / Nahrungspflanze |
| L | Beobachterkamera zum nächstgelegenen aktiven Brand (falls vorhanden) |
| K | Nächstgelegenen Kadaver, andernfalls Rohstoff beobachten |
| Home | Kontinent |
| F1–F8 | Kartenebenen |
| F | Zeitbeschleunigung umschalten; Start 1× |
| 0 | Sofort auf Echtzeit 1× und fortsetzen; bricht Tagesvorschub ab |
| N | Einen simulierten Tag vorwärts, danach pausieren |
| Leertaste | Pause / Fortsetzen |
| H | Anzeigen ein/aus |
| Esc | Speichern und Beenden |

Der Beobachter bewegt keine Gegenstände, erzeugt kein Futter, steuert keine Person und beeinflusst deren Wahrnehmung nicht. Bei hohen Zeitskalen ist die tatsächliche Geschwindigkeit rechenleistungsabhängig; die Uhr folgt den ausgeführten Simulationsschritten. Anders als bei der Ökologie-Vorschau wird auch nachts der reale modellierte Sonnenstand gezeigt. Weder ein neuer Tag noch ein Kamerasprung löst eine Wiederbelebung aus.

## Messung und Reproduzierbarkeit

Unter `Genesis/output/population/<UTC-Lauf-ID>/`:

- `population_report.json`: Körperzustände, individuelle Lern- und Handlungscounter, Gesamtverbrauch, Nahrungstransporte, Verfall, Vorratsorte, Sozialbeobachtungen, Todesursachen, Tagesverlauf, Wetterereignisse, Feuerbeobachtungen und Brandverluste. Ab 1.2 zusätzlich Materialversuche, sichtbare Gegenstände, Körperüberwürfe, individuelle Materialerkenntnisse, verbliebene Kadaver und Materialmengenbilanz.
- `adam-world-model.json`, `eva-world-model.json`: getrennte Q-Merkmalswerte, beobachtete Zustände, Antriebe und Ortsgedächtnisse.
- `ecosystem_report.json`, `ecosystem_state.npz`: Ökosystembuchhaltung und Bestände desselben Laufs.

Abgebrochene Läufe werden ebenfalls ausgewertet. Das sind Diagnose-Schnappschüsse, keine fortsetzbaren Spielstände. Der Zeitpunkt im Population-Report kann einen noch nicht abgeschlossenen Ökosystemtag enthalten.

Fachlicher Hintergrund: [Watkins & Dayan – Q-learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html), [Keramati & Gutkin – Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/), [OpenStax – Verhaltensbiologie](https://openstax.org/books/biology/pages/45-7-behavioral-biology-proximate-and-ultimate-causes-of-behavior), [NOAA – Solar Position Calculations](https://gml.noaa.gov/grad/solcalc/solareqns.PDF), [Assetquellen](genesis/assets/humans/SOURCES.md). Die Quellen begründen allgemeine Mechanismen, nicht die konkreten Modellparameter.

Tests: `python -m unittest discover -s tests -p test_population.py -v` und `python -m unittest discover -s tests -p test_materials.py -v`. Der optionale grafische Kontrolltest ist auf Linux mit `GENESIS_RENDER_TESTS=1` aktivierbar.
