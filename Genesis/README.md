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

## Adam und Eva – gemeinsame 3D-Testumgebung, Version 2

Aus dem Verzeichnis `Genesis`:

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --no-open
..\.venv\Scripts\python.exe -m genesis --life-test
```

Der erste Lauf misst KI und Testwelt im Python-Prozess; der zweite startet den nativen Panda3D-Viewer mit zwei detaillierten Erwachsenenmodellen in **einem gemeinsamen 18 × 18 m Testfeld**. Die beiden KI-Modelle, Besuchszähler, Körperzustände und Zufallszahlengeneratoren sind unabhängig. Beide erleben dieselbe Testwelt. Sie beobachten vorhandene Nahrung, Wasser sowie die Richtung eines lebenden Nachbarn innerhalb der lokalen Sensorreichweite. Beide wählen ihre Aktion vor der gemeinsamen Zustandsaktualisierung. Bewegung in die bisherige Zelle der anderen Person, direkte Platzwechsel und ein gleichzeitiger Anspruch auf dieselbe Zielzelle werden blockiert. Nahrung wird aus demselben endlichen Versorgungsvorrat verbraucht. Dies ist eine vereinfachte räumliche Interaktion, keine vollständige Körperkollision, Sprache oder Gesellschaftssimulation. Eine Person erhält keinen direkten Zugriff auf die internen Werte oder das Lernmodell der anderen.

Adam (1,79 m Modellhöhe) und Eva (1,67 m Modellhöhe) beruhen auf den CC0-Kernmodellen von MakeHuman. Die importierten anatomischen Netze verwenden unterschiedlich geformte erwachsene Körper, Gesichter, Ohren, Hände, Augen mit Iris/Pupille, Kopfhaar- und Hautfarben, neutrale Testbekleidung und vereinfachte Gelenkgewichte. Die beiden sichtbaren Modelle haben zusammen 49.120 Dreiecke; zu Laufzeit werden acht Bewegungsphasen und eine neutrale Stellung pro Modell vorberechnet. Das ist eine deutlich detailliertere Grafiklast als beim vorherigen Kugelmodell, keine fotorealistische Aufnahme und noch kein vollständiges anatomisches, hautphysikalisches oder dynamisches Kleidungsmodell. Die Kleidung dient ausschließlich als grafische Testoberfläche, nicht als vorgegebene gesellschaftliche Entscheidung. Die mitgelieferten Assets benötigen weder MakeHuman noch einen Internetzugang. Quelle und Reproduktion: [genesis/assets/humans/SOURCES.md](genesis/assets/humans/SOURCES.md).

Die Trainingsphase umfasst in beiden Fällen 50.000 identische, reproduzierbare Welt-Zeitschritte, höchstens 50.000 Entscheidungen je Person. Verstorbene Testpersonen treffen bis zum Ende des gemeinsamen Versuchs keine Entscheidungen mehr. Daher kann die Anzahl tatsächlicher Entscheidungen unter 100.000 liegen. Die 3D-Ansicht gruppiert bis zu 25 Welt-Zeitschritte pro Frame; die Positionen werden am Ende jeder Gruppe angezeichnet. Nach dem Abschluss bleibt der Viewer offen. Die Ansicht ist während der Messung fest; danach erlaubt sie Nahaufnahmen und langsame Live-Beobachtung:

| Taste | Funktion |
| --- | --- |
| 1 | Adam in Nahansicht |
| 2 | Eva in Nahansicht |
| Home | Gemeinsames Feld |
| Mausrad | Näher heran / weiter weg in Nahansicht |
| Pfeil links / rechts | Kamera um die ausgewählte Person drehen |
| Leertaste | Langsame Live-Beobachtung starten/pausieren |
| Esc | Viewer beenden |

Die Live-Beobachtung interpoliert die Bewegung visuell und schaltet zwischen vorab berechneten Gangphasen um; die Gitterbewegung selbst ist weiterhin diskret. Sie wird nicht den abgeschlossenen Benchmarkwerten zugerechnet.

Das tabellarische Q-Learning nutzt zufällige Exploration und aktualisiert die Aktionswerte anhand der beobachteten Folgen. Eingaben: diskretisierte interne Zustände (Hunger, Durst, Erschöpfung), lokale Ressourcen und benachbarte sensorische Hinweise sowie ein grober Hinweis auf die andere Person. Aktionen: vier Bewegungsrichtungen, Essen, Trinken und Ruhen. Die Werte der Aktionen sind nicht vortrainiert; die Wahrnehmungs- und Aktionskanäle, Lernrate, Bewertungsfunktion und vereinfachte Körperdynamik sind jedoch durch uns definiert. Die Bewertung basiert auf Veränderung des körperlichen Zustands plus kleinem abnehmenden Neugierbonus für wenig erprobte Zustands-Aktions-Paare. Die drei Fortpflanzungs-/Bindungsparameter sind im Modell gespeichert, in diesem Test aber noch wirkungslos.

Die künstliche Testumwelt endet erst beim Tod beider Personen oder nach 360 Schritten. Für das festgelegte Rechenbudget wird dann die gesamte Testwelt neu initialisiert, während die beiden Lernmodelle erhalten bleiben. Das sind wiederholte Laborversuche, keine Wiedergeburt innerhalb der späteren Genesis-Bevölkerung. Die Körperwerte und Schritte stellen keine kalibrierte menschliche Physiologie oder biologische Zeit dar. Nach dem Training wird das Paar gemeinsam in 30 zuvor nicht verwendeten Testumwelten ohne Lernupdates mit einem untrainierten Paar verglichen.

Messgrößen: Prozess-CPU-Zeit, reale Laufzeit, tatsächliche Entscheidungen pro Sekunde, CPU-Zeit im Hauptthread während der einzelnen Bot-Schritte und separat während der gemeinsamen Weltaktualisierung, Prozess-RAM (Windows Working Set bzw. Linux RSS), Prozess-RAM-Spitzenwert, Anzahl gelernter Zustände und Zustands-Aktions-Paare, Größe der gespeicherten Modelle. Der 3D-Test erfasst zusätzlich Bildrate, Frame-Zeiten (einschließlich 95. Perzentil), Fensterauflösung, Treiberbezeichnung und die Modell-Dreieckszahlen. Die Bildrate ist die gemessene Rate der Render-Schleife; sie ist keine direkte Messung der GPU-Auslastung oder des VRAM. Die Grafikinitialisierung wird beim RAM-Anfangswert berücksichtigt, liegt aber außerhalb der zeitlich gemessenen Trainingsphase. Es wird kein künstliches FPS-Limit angefordert; Treiber oder Fensterverwaltung können trotzdem begrenzen. Unter Windows können GPU-Auslastung und dedizierter/gemeinsamer GPU-Speicher zusätzlich im Task-Manager verfolgt werden.

Die jeweils letzten vollständig durchgeführten Tests schreiben separate Dateien in `output/life-test/headless/` und `output/life-test/3d/`: `report.json`, `adam-model.json`, `eva-model.json`. Ein neuer Lauf trainiert wieder von null; die gespeicherten Modelle sind Diagnose-Snapshots und werden noch nicht für die Bevölkerung geladen. Wegen der zusätzlichen Peer-Wahrnehmung und der gemeinsamen Umwelt ist das neue Modellschema nicht unmittelbar mit V1 kompatibel. Der Vergleich zweier Testbots ist kein Maß für die Kosten von 1.000 Einwohnern, fotorealistischen Körpern, Tierwelt oder vollständiger 3D-Sinneswahrnehmung. Die native Kontinentansicht und der Universe Simulator bleiben unverändert.

Quellen: [Watkins & Dayan (1992), Q-learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html); [Keramati & Gutkin (2014), Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/); [MakeHuman CC0-Kernassets](https://static.makehumancommunity.org/about/license.html); [Panda3D](https://docs.panda3d.org/1.10/python/). Der konkrete Benchmark, Körperparameter und Neugierbonus sind eigene vereinfachte Implementierungen.

Tests: `python -m unittest discover -s tests -v`. Der optionale Grafiktest benötigt unter Linux Panda3D mit EGL (`GENESIS_RENDER_TESTS=1`).
