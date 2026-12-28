# Genesis – Artificial Evolution Simulator

Eigenständiges Forschungsprojekt zur Entstehung und Entwicklung einer künstlichen Population in einer simulierten Umgebung.

## Ziele

- Individuelles Lernen ohne vortrainiertes menschliches Fachwissen
- Fortpflanzung, Vererbung, Mutation und begrenzte Lebensdauer
- Eigenständige Wissensentwicklung und generationenübergreifende Wissensweitergabe
- Beobachtung und Protokollierung ohne Vorgabe eines technologischen Entwicklungswegs

## Projektgrenze

Genesis wird unabhängig vom Universe Simulator entwickelt. Eine spätere Anbindung für die Erforschung des Weltraums ist denkbar, aber derzeit nicht vorgesehen.

## Physik – erste Entwicklungsstufe

Genesis verwendet zunächst klassische Newtonsche Mechanik in drei räumlichen Dimensionen. Intern werden SI-Einheiten verwendet. Die physikalischen Profile dienen dem Simulator und sollen später nicht direkt von den lernenden Individuen gelesen werden können.

Implementiert:

- Newtons Bewegungsgesetze: Kraft, Beschleunigung, Position und Geschwindigkeit; Schrittintegration (Velocity Verlet) für ortsabhängige Beschleunigung.
- Newtonsche Gravitation zwischen idealisierten Punktmassen; radiale Gravitation außerhalb eines sphärischen Planeten und lokal näherungsweise konstante Fallbeschleunigung.
- Impuls und kinetische sowie gravitative potenzielle Energie.
- Idealisierter reibungsfreier Stoß entlang einer vorgegebenen Kontaktnormalen mit einem Rückprallkoeffizienten zwischen 0 und 1. Bei unelastischen Stößen wird der Verlust mechanischer Energie separat bilanziert. Keine automatische Kollisionsdetektion oder thermische Weiterverarbeitung.
- Freier Fall aus der Ruhe, ohne Atmosphäre, innerhalb der lokalen Näherung.
- Unveränderliches Profil während seiner Verwendung, Validierung der Eingabewerte und ein SHA-256-Prüfwert des Szenarios zur Zuordnung von Experimenten.

Die Standardfallbeschleunigung (9,80665 m/s²) ist ein Referenzwert, kein überall auf der Erde gültiger Messwert. Das erdähnliche Standardprofil verwendet einen idealisierten Radius von 6.371 km und leitet die Masse aus der vorgegebenen Fallbeschleunigung ab. Es ist kein präzises Erdmodell.

### Physikalische Profile

| Datei | Oberflächengravitation | Beschreibung |
| --- | ---: | --- |
| config/earth.json | 9,80665 m/s² | Erdähnlicher Referenzplanet |
| config/low_gravity.json | 1,44 m/s² | Hypothetischer Planet mit niedriger Gravitation |

Beide verwenden dasselbe Newtonsche Gravitationsgesetz und denselben CODATA-Referenzwert für G. Bei gleichem Radius und geänderter Fallbeschleunigung wird die Planetenmasse konsistent neu berechnet.

In einer Kopie eines Profils kann `surface_gravity_m_s2` oder alternativ `mass_kg` angegeben werden (genau eines der beiden Felder). In der massenbasierten Variante ergibt sich g aus G, Masse und Radius. Wird dort die Gravitationskonstante `gravitational_constant_m3_kg_s2` geändert, ändert sich g bei unveränderter Masse und Radius. Bei direkter Vorgabe von g dagegen passt Genesis die abgeleitete Planetenmasse an. Eine Abweichung von CODATA-G wird als experimentelle Konstante ausgegeben.

Naturgesetze und ihre Parameter sind getrennt: Die Auswahl `gravity_law` verweist auf registrierte Implementierungen. Derzeit ist nur `newtonian` implementiert. Andere Gesetze erfordern in Zukunft eine eigene explizite Implementierung und Prüfung, statt stillschweigend unbekannte Formeln zu akzeptieren.

### Ausführen

Aus dem Verzeichnis `Genesis` mit einem vorhandenen Python 3.10 oder neuer (keine zusätzlichen Pakete erforderlich):

```powershell
python -m genesis --profile config/earth.json
python -m genesis --profile config/low_gravity.json
python -m unittest discover -s tests -v
```

Der Start führt eine Physikdiagnose durch, noch keine Lebens- oder Weltsimulation. Die Profilwerte und das Ergebnis eines idealisierten freien Falls aus 10 Metern werden ausgegeben.

### Grenzen und nächste Physikbereiche

Noch nicht implementiert: automatische Kollisionsdetektion, Drehbewegung und starre Körper, Reibung, Deformation, Druck, Flüssigkeiten, Gase, Thermodynamik, Elektromagnetismus, Lichtausbreitung, Chemie, Materialeigenschaften, Relativität und Quantenphysik. Es wird keine vollständige Natur oder Population simuliert. Die Modelle werden später nur soweit ergänzt, wie sie für die Umgebung benötigt werden, und mit ihren Gültigkeitsgrenzen dokumentiert.

### Fachliche Quellen

- NIST, CODATA 2022 – [Newtonian constant of gravitation](https://physics.nist.gov/cuu/pdf/RevModPhys.97.025002.pdf)
- NIST – [Standard acceleration of gravity](https://physics.nist.gov/cgi-bin/cuu/Value?gn)
- OpenStax, University Physics Vol. 1 – [Forces](https://openstax.org/books/university-physics-volume-1/pages/5-1-forces), [Work and kinetic energy](https://openstax.org/books/university-physics-volume-1/pages/7-summary), [Momentum and collisions](https://openstax.org/books/university-physics-volume-1/pages/9-summary), [Gravitation](https://openstax.org/books/university-physics-volume-1/pages/13-key-equations).

## Erster Kontinent – Beobachter v1

Aus dem vorhandenen Python-Verzeichnis starten:

```powershell
python -m genesis --world
```

Der lokale Browser öffnet die interaktive Beobachterkarte. Ein Webserver und eine Internetverbindung sind dafür nicht erforderlich. Die bisherigen Physikdiagnosen bleiben unverändert.

Der Generator schreibt `output/continent.json` (Modelldaten) und `output/continent.html` (lokaler Viewer). Beim erneuten Start wird dieses erzeugte Szenario ersetzt; andere Experimente können in getrennten Ausgabeverzeichnissen archiviert werden. Für automatisierte Ausführung ohne Browser steht `--no-open` zur Verfügung. Die Eingaben stehen in `config/continent.json`; Seed, Raster und physikalisches Profil bestimmen das Ergebnis reproduzierbar.

Das Standardraster ist 256 × 192 Zellen mit 6,25 km Kantenlänge (1.600 × 1.200 km). Die Karte ist eine regionale, ebene Näherung, noch kein kompletter kugelförmiger Planet. Die Landfläche ergibt sich aus der prozeduralen Küstenlinie. Ein abgegrenzter Kontinent umfasst Küste, Gebirge, Seen, Flüsse, Biotope und Ressourcenvorkommen. Es gibt eine anhand der Modellwerte ausgewählte, fruchtbare Startregion nahe Süßwasser, **noch keine Bewohner**.

### Modellannahmen

- Seed-basierte, versionierte Topografie; Gelände wird nicht durch die Kamera verändert. Keine echte Plattentektonik, Erosion oder geologische Vorgeschichte.
- Modellierte Jahresmitteltemperatur anhand Breitengrad/Planetenradius und pauschaler Temperaturabnahme mit Höhe. Niederschlag anhand vereinfachter westlicher Feuchtezufuhr und Regenschatten. Parameter sind heuristische Modellannahmen, keine gemessenen Werte.
- Hydrologische Abflusswege durch gefüllte Geländesenken zum Randmeer, Seen aufgrund der modellierten Senken. Ein konfigurierter Flussabfluss-Schwellenwert bestimmt sichtbare Flüsse. Mittlerer Abfluss ist aus Jahresniederschlag und angenommener Abflussquote abgeleitet; keine dynamischen Wasserstände, saisonalen Niederschläge, Grundwasser- oder Verdunstungssimulation. Die Abflussbilanz wird geprüft.
- Biotope und relative Bodeneignung aus Klima und Gelände. Ressourcen und Tierhabitate sind boolesche Potenzialindikatoren, keine vorgegebenen Tierpopulationen, Erzvorräte oder Nahrungslager.
- Die Physikprofile sind verknüpft; die veränderte Gravitation wird dokumentiert. Das vereinfachte Gelände-/Klimamodell berechnet noch keine durch alternative Gravitation verursachten geologischen oder atmosphärischen Effekte.
- Der Viewer hat keinen Einfluss auf Weltzustand oder Geografie und kann keine Ressourcen verändern. Er bietet Zoom, Verschieben, Ortsauswahl und Ebenen für Relief, Biotope, Niederschlag, Temperatur und Ressourcen. Die native 3D-Ansicht ist im nächsten Abschnitt beschrieben; ein zeitlich fortschreitendes Ökosystem folgt separat.
- Die Zukunftsarchitektur sieht eine grobe globale Geografie mit reproduzierbarer regionaler Verfeinerung vor. Die aktuelle Kontinentkarte definiert noch keine anderen Kontinente.

Fachlicher Hintergrund: [USGS – Streamflow and the water cycle](https://www.usgs.gov/media/images/streamflow-moves-water-part-natural-water-cycle), [USGS – Watersheds and Drainage Basins](https://www.usgs.gov/water-science-school/science/watersheds-and-drainage-basins). Die prozeduralen Modellparameter sind keine von USGS abgeleiteten Messdaten.

Tests: `python -m unittest discover -s tests -v`.

## Native 3D-Beobachteransicht

Aus dem Verzeichnis `Genesis`:

```powershell
..\.venv\Scripts\python.exe -m genesis --view
```

Der native Panda3D-Viewer verwendet NumPy und Panda3D, die bereits in der Windows-Umgebung des Universe Simulators installiert sind. Der Genesis-Physikkern und der bisherige HTML-Beobachter bleiben unabhängig davon verwendbar. Es ist kein Browser oder Webserver für die 3D-Ansicht erforderlich.

Der Viewer lädt `output/continent.json`, verifiziert dessen Welthash und verändert die Datei nicht. Falls noch keine gespeicherte Welt vorliegt, erzeugt er sie mit dem konfigurierten Profil. Eine bereits gespeicherte Welt wird nicht durch andere Profilargumente ersetzt; für eine ausdrücklich neu zu erzeugende Welt ist weiterhin `--world` zuständig.

| Taste | Funktion |
| --- | --- |
| W / A / S / D | Vorwärts / seitwärts / rückwärts relativ zur Blickrichtung |
| Q / E | Sinken / steigen |
| Pfeiltasten | Blickrichtung ändern |
| Mausrad oder +/- | Fluggeschwindigkeit verändern |
| Home | Kontinentübersicht |
| G | Startregion aus der Luft |
| M | Gebirgsaussicht |
| B | Ansicht eines Sees |
| V | Bodennähe (200 m über Oberfläche) |
| H | Instrumente ausblenden/einblenden |
| Esc | Viewer beenden |

Die 3D-Höhen und waagerechten Entfernungen verwenden denselben Maßstab (Kilometer intern); keine vertikale Übertreibung. Grobe Rasterpunkte stimmen mit dem bisherigen Weltmodell überein. Das Gelände wird dreieckig interpoliert und auf reproduzierbare Weise anhand des Welt-Seeds verfeinert. Die Verfeinerung ist eine prozedurale, grobe Reliefannahme und keine geologische Berechnung. Für Übergänge bleiben die Höhen an Kachelgrenzen und ursprünglichen Rasterpunkten konsistent. Die Kamera kann das kartierte Rechteck nicht verlassen; außerhalb dieses Bereichs ist noch keine Welt definiert.

Das Ozean- und Seewasser wird durch statische Oberflächen dargestellt. Flussstreifen sind optische Hinweise entlang der berechneten Abflusswege; ihre Breiten werden nur näherungsweise aus dem Abfluss abgeleitet. Keine Simulation von Wellen, Strömungen, Erosion, Jahreszeiten oder Wetter. Einfache Beleuchtung, atmosphärischer Dunst, Oberflächentextur und lokale, seed-basierte Vegetationsgeometrie dienen der Orientierung. Die Bäume stellen noch keine einzeln simulierten Pflanzen oder Rohstoffe dar; sie sind ausschließlich visuelle Platzhalter. Es existieren noch keine Tiere, Bewohner, Gebäude oder Zivilisationen, und die Kamera interagiert nicht mit dem Weltzustand.

Das bestehende Kontinentraster besitzt 6,25 km Abstand; die feinste 3D-Gitterebene beträgt rund 195 m. Details in Menschengröße sind noch nicht Bestandteil des physikalischen Weltmodells. Ein kugelförmiger Planet, begehbare Terrain- und Objektmodelle auf Metermaßstab sowie ein lebendes Ökosystem sind weitere Entwicklungsstufen. Die 3D-Auflösung hängt von der Entfernung ab, ohne die gespeicherte Geografie zu verändern.

Tests: `python -m unittest discover -s tests -v`. Optionaler Linux-Grafiktest mit `GENESIS_RENDER_TESTS=1` (EGL/Panda3D). Überprüft geometrische Maßstabstreue, Reproduzierbarkeit, Kachelgrenzen, die Ansichten und den unveränderten Weltzustand.

Technische Grundlage: [Panda3D – GeomVertexWriter](https://docs.panda3d.org/1.10/python/reference/panda3d.core.GeomVertexWriter).

## Adam und Eva – erster KI- und 3D-Leistungstest

Aus dem Verzeichnis `Genesis`:

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --no-open
..\.venv\Scripts\python.exe -m genesis --life-test
```

Der erste Lauf misst ausschließlich KI und Testumwelt im Python-Prozess; der zweite startet den nativen Panda3D-Viewer mit zwei einfachen menschlichen Figuren in getrennten, gleich großen 3D-Testfeldern. Beide Läufe beginnen mit leeren, **voneinander unabhängigen Q-Tabellen, Besuchszählern und Zufallszahlengeneratoren**. Die beiden Testpersonen besitzen gleich starke, mittlere Grundtriebe und erhalten denselben Satz reproduzierbarer Testumwelten. Sie interagieren oder kommunizieren in diesem Benchmark nicht. Es werden je 50.000 Lernentscheidungen ausgeführt. Die Testfelder sind künstliche Laborumwelten und kein Teil des Kontinents. Die 3D-Ansicht gruppiert jeweils bis zu 25 Entscheidungen pro Bot und aktualisiert die Darstellung danach. Nach dem Abschluss bleibt der Viewer offen; mit Leertaste lässt sich die langsame Live-Beobachtung starten/pausieren, ihre Ergebnisse gehören nicht zum abgeschlossenen Benchmark. Esc beendet den Viewer.

Die Software implementiert tabellarisches Q-Learning mit zufälliger Exploration und aktualisiert die Aktionswerte anhand der beobachteten Folgen. Eingaben: diskretisierte interne Zustände (Hunger, Durst, Erschöpfung), lokale Ressourcen und benachbarte sensorische Hinweise. Aktionen: vier Bewegungsrichtungen, Essen, Trinken und Ruhen. Die Werte der Aktionen sind nicht vortrainiert; die Wahrnehmungs- und Aktionskanäle, Lernrate, Bewertungsfunktion und vereinfachte Körperdynamik sind jedoch durch uns definiert. Die Bewertung basiert auf Veränderung des körperlichen Zustands plus kleinem abnehmenden Neugierbonus für wenig erprobte Zustands-Aktions-Paare. Die Neugier ist damit eine einfache intrinsische Lernmotivation, kein menschliches Denken. Die drei Fortpflanzungs-/Bindungsparameter sind im Modell gespeichert, mangels Partnerinteraktion in diesem Test aber noch wirkungslos.

Die künstliche Testumwelt endet bei Tod oder nach 360 Schritten; für ein gleich großes Rechenbudget wird der Körper dann neu initialisiert, während das Lernmodell erhalten bleibt. Das sind wiederholte Laborversuche, keine Wiedergeburt innerhalb der späteren Genesis-Bevölkerung. Die Körperwerte und Schritte stellen keine kalibrierte menschliche Physiologie oder biologische Zeit dar. Nach dem Training wird jeder Bot in 30 zuvor nicht verwendeten, identischen Testumwelten ohne Lernupdates mit einer untrainierten Zufallsreferenz verglichen. Modell und Testdaten werden nicht als Beleg für Bewusstsein oder allgemeine Intelligenz interpretiert.

Messgrößen: Prozess-CPU-Zeit, reale Laufzeit, Entscheidungen pro Sekunde, CPU-Zeit im Hauptthread während der einzelnen Bot-/Umweltschritte, Prozess-RAM (Windows Working Set bzw. Linux RSS), Prozess-RAM-Spitzenwert, Anzahl gelernter Zustände und Zustands-Aktions-Paare, Größe der gespeicherten Modelle. Der 3D-Test erfasst zusätzlich Bildrate, Frame-Zeiten (einschließlich 95. Perzentil), Fensterauflösung und Grafiktreiberbezeichnung. Die Bildrate ist die gemessene Rate der Render-Schleife; sie ist keine direkte Messung der GPU-Auslastung oder des VRAM. Die Grafikinitialisierung wird beim RAM-Anfangswert berücksichtigt, liegt aber außerhalb der zeitlich gemessenen Trainingsphase. Es wird kein künstliches FPS-Limit angefordert; Treiber oder Fensterverwaltung können trotzdem begrenzen. Prozesse sind bei beiden Läufen getrennt. Unter Windows können GPU-Auslastung und dedizierter/gemeinsamer GPU-Speicher zusätzlich im Task-Manager verfolgt werden.

Die jeweils letzten vollständig durchgeführten Tests schreiben separate Dateien in `output/life-test/headless/` und `output/life-test/3d/`: `report.json`, `adam-model.json`, `eva-model.json`. Ein neuer Lauf trainiert wieder von null; die gespeicherten Modelle sind Diagnose-Snapshots und werden noch nicht für die Bevölkerung geladen. Der parallele Vergleich zweier Testbots ist kein Maß für die Kosten von 1.000 Einwohnern, anatomisch realistischen Körpern, Tierwelt oder vollständiger 3D-Sinneswahrnehmung. Die native Kontinentansicht und der Universe Simulator bleiben unverändert.

Quellen: [Watkins & Dayan (1992), Q-learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html); [Keramati & Gutkin (2014), Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/); [Panda3D](https://docs.panda3d.org/1.10/python/). Der konkrete Benchmark, die Körperparameter und der Neugierbonus sind eigene vereinfachte Implementierungen, keine biologisch validierten Modelle.

Tests: `python -m unittest discover -s tests -v`. Der optionale Grafiktest benötigt unter Linux Panda3D mit EGL (`GENESIS_RENDER_TESTS=1`).
