# Genesis – Artificial Evolution Simulator

Eigenständiges Forschungsprojekt zur Entstehung und Entwicklung einer künstlichen Population in einer simulierten Umgebung.

**Erster gemeinsamer Weltversuch:** [Genesis Population 1.10 – Wassertransport und bedarfsorientiertes Lernen](POPULATION.md). Der bisherige Laborversuch und das Ökosystem ohne Menschen bleiben separat verfügbar.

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

## Genesis World 1.2 – Adam und Eva, ohne KI

Die ersten beiden erwachsenen Bewohner der eigentlichen Kontinentwelt sind Adam (manuell gesteuert, Modellhöhe 1,78 m) und Eva (unbewegtes eigenständiges Modell, 1,63 m), angelehnt an die zuvor entworfene frühe afrikanische Menschenform. Eva steht beim Start gegenüber, normalerweise 3,30 m entfernt. Beide befinden sich auf derselben Geländeoberfläche. Die bisherige Adam/Eva-Labortestreihe V37/V38.1 bleibt separat und unverändert. Aus `Genesis` unter Windows starten:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --inhabitant 2>&1"
```

Die Augenperspektive startet im gemeinsamen neuen Flussufer-Habitat aus `genesis/habitat.py`. Der Standardkontinent nutzt einen geeigneten kartierten Flussabschnitt in der Nähe der ursprünglichen Startzelle; ohne geeigneten Fluss bleibt der bisherige Startpunkt als Fallback erhalten. Wie beim Kontinentbeobachter wird eine fehlende Datei einmal erzeugt; eine bestehende Welt bleibt unangetastet. Höhen und Koordinaten verwenden einen lokalen Meterursprung, der mit den Kontinentkoordinaten verknüpft ist. Der Standardkontinent erhält einen 512 × 512 m großen begehbaren Bereich mit 2 m Gitterabstand. Reproduzierbare lokale Gelände-, Gras-, Baum- und Steingeometrie ergänzt das grobe Relief; die visuellen Details sind hypothetisch, nicht zusätzliche vermessene Geografie. Ferneres Gelände folgt der bestehenden Kontinentkarte in gröberer Auflösung. Der begehbare Bereich endet an seiner Begrenzung; es gibt noch keine Streaming-Welt, kein Schwimmen und keine körperphysikalische Lauf- oder Sprungsimulation.

| Taste | Funktion |
| --- | --- |
| W / A / S / D | Gehen vorwärts / links / rückwärts / rechts |
| Umschalt (Shift) | Schneller laufen |
| Pfeiltasten | Blickrichtung ändern, auch auf den eigenen Körper hinunterblicken |
| M | Mausblick ein- bzw. ausschalten |
| V | Augenperspektive, Außenansicht von hinten, Außenansicht von vorne |
| F | Licht-/Zeitvorschau: 1×, 60×, 600×, 3.600× (Gehgeschwindigkeit unverändert) |
| H | Anzeigen ein- bzw. ausblenden |
| Esc | Fenster schließen |

Die Kamera sitzt im körperbezogenen Augenpunkt. Der Kopf wird ausschließlich in der eigenen Ansicht ausgeblendet, um Schnitte durch Haare und Gesicht zu vermeiden; der übrige Körper stammt aus derselben Geometrie wie die Außenansicht. Beide Modelle verwenden eigenständige erwachsene CC0-MakeHuman-Körpergeometrie statt der bekleideten Hilfsoberflächen der Labormodelle. Sie haben unterschiedlich geformte Köpfe, Hände, Füße, Hautfarben und kurze Locken aus 3D-Geometrie. Eigene vereinfachte Änderungen an Schädelform, Brauenpartie und Kiefer sowie ein Hautshader dienen der visuellen Annäherung an die Entwurfsgrafik. Die Modelle sind nicht bekleidet; Anatomie entspricht der verwendeten Grundgeometrie, nicht einer medizinisch vollständigen Rekonstruktion. Es handelt sich nicht um eine exakte 3D-Rekonstruktion der Entwurfsgrafik, vollständige Paläoanthropologie oder ein genetisch gesteuertes Körpermodell. Anatomischer Hintergrund: [Smithsonian – Homo erectus](https://humanorigins.si.edu/evidence/human-fossils/species/homo-erectus); Mesh-Quellen: [genesis/assets/humans/SOURCES.md](genesis/assets/humans/SOURCES.md).

Die Bewegung erfolgt ausschließlich über Eingaben, auf der tatsächlich gerenderten lokalen Geländeoberfläche, mit einfachen Hindernisradien für Bäume, Steine, Höhlenwand und Eva sowie Begrenzung an Wasser, steilen Hängen und am Rand der lokalen Region. Der manuelle Modus enthält die Höhle und den Fluss, aber keine laufende Ökologie; die sichtbaren Tiere gehören zum separaten Ökosystem-Beobachter. Es gibt keine autonom handelnden Personen, keine Bedürfnisse, keine Fortpflanzung und keine KI-Modelle in diesem Modus; die Laufgeschwindigkeit und Körperanimation sind Modellannahmen. Ein Neustart beginnt am selben Startpunkt, es wird noch kein persönlicher Spielstand gespeichert. `--inhabitant --no-open` prüft die lokale Geometrie und den menschlichen Maßstab ohne Grafikfenster. `--view` bleibt der freie Kontinentbeobachter; `--life-test` bleibt der getrennte Labortest.

## Genesis Ecosystem 2.1 – Zusammenhängendes Flusstal, Nahrungspflanzen und natürliche Felshöhle

Die Ökosystem-Erprobung ist vom manuellen Weltmodus und von der KI-Laborreihe unabhängig. Sie verwendet denselben gespeicherten Kontinent aus `output/continent.json`, ohne Geografie, Physikprofil oder die bisherigen Menschenmodelle zu ändern. Adam und Eva sind in diesem Modus **nicht vorhanden**. Die Standardkarte hat 26.175 Zellen mit Land oder Süßwasser (39,0625 km² Rasterfläche je Zelle); der Ozean wird biologisch noch nicht simuliert.

Start aus dem Verzeichnis `Genesis`:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --ecosystem --days 730 2>&1"
```

Der native freie 3D-Beobachter öffnet die 512 × 512 m detaillierte Startregion, sofern ein geeigneter Fluss im vorhandenen Kontinent existiert; der freie Beobachter kann das umgebende Tal im Standardgebiet bis rund 2 km in jede Richtung erkunden. Home schaltet zur Kontinentansicht und G zurück zum Habitat. Ein separater Rechenthread simuliert die Ökologie; die Bildrate bestimmt nicht die abgeschlossenen Tageszeitschritte. Die Kartenfarben werden für die aktuell ausgewählte Verteilung relativ skaliert. Außerhalb des detaillierten Habitats bleiben sichtbare Bäume dekorative Topografieelemente, die Tierbestände werden als Verteilungskarte angezeigt.

### Neues gemeinsames Startgebiet

Der Standort wird deterministisch an einem geeigneten kartierten Flussabschnitt nahe der ursprünglichen Startzelle gewählt. Die vorhandene Kontinentdatei bleibt unverändert. Im Standardkontinent beträgt die modellierte Flussbreite etwa 45,7 m, der Startpunkt liegt 57 m und der Höhleneingang 67 m vom Ufer entfernt. Diese Werte gelten für den Standardseed, Geländeänderungen innerhalb des Detailgebiets sind prozedurale Annahmen. Die Felsformation besitzt einen rund 5,6 m breiten Eingang, einen leicht gebogenen, 32 m tiefen trockenen Innenraum mit einer bis zu etwa 10,8 m breiten und 5,6 m hohen Kammer sowie begehbaren Boden. Die Öffnung und der Innenraum sind nicht möbliert und die tiefen Bereiche sind dunkler. Die manuell gesteuerte Figur darf nicht durch Höhlenwände oder in den Fluss laufen; der freie Beobachter kann als unsichtbarer Geist fliegen. Flussbett und Wasseroberfläche werden über die Grenzen des Detailgebiets hinaus entlang der vorhandenen, projizierbaren Hauptabflussstrecke aus der Kontinentkarte fortgesetzt. Die Geländeauflösung wird entlang des Gerinnes gezielt verfeinert, damit die Wasseroberfläche nicht durch gröbere Gelände-Dreiecke unterbrochen wird. Der Verlauf zwischen Rasterstützpunkten ist modelliert, nicht vermessen; bei scharfen Richtungsumkehrungen endet die lokale Darstellung an der letzten geeigneten kartierten Strecke. Die umgebende Ufervegetation ist auch außerhalb des Detailbereichs sichtbar, dort jedoch dekorativ. Im Ökosystem-Modus bewegen sich die Oberflächenwellen mit dem kartierten Abfluss in Fließrichtung; die mittlere Geschwindigkeit ergibt sich aus Abfluss geteilt durch den angenäherten Querschnitt (angenommene mittlere Tiefe 2,1 m). Reflexionsfarbe, Blickwinkel und Sonnenstand beeinflussen das Aussehen. Es handelt sich nicht um eine numerische Fluid- oder Erosionssimulation. Für Karten ohne geeigneten Fluss gibt es keinen künstlich erzeugten Fluss; der Beobachter fällt auf den herkömmlichen Kontinentmodus zurück.

Das Habitat enthält sichtbare prozedurale 3D-Kleinsäuger, Vögel, größere Pflanzenfresser, kleine Raubtiere, Fische und Insekten, soweit die vorhandenen Zellbestände entsprechende lokale Stichproben ergeben. Die Zahl der dargestellten Tiere wird aus Bestandsdichte, passender Land-/Wasserfläche und einer höheren modellierten Habitatattraktivität des nahrungsreichen Uferbereichs abgeleitet, mit deterministischer Rundung und Obergrenzen für die Darstellung (z. B. 24 Kleinsäuger und 32 Fische). Startpositionen werden entlang Nahrungspflanzen und Ufer gewichtet, die Tiere bewegen sich anschließend autonom; Bestände werden nicht erfunden. Ein Bestand von null führt zu null Darstellungen. Es gibt keine erzwungene Mindestzahl. Bei seltenen Tieren kann das Detailgebiet zeitweilig leer sein; T richtet den Beobachter auf das nächste der aktuell dargestellten Landtiere aus. Jedes dargestellte Tier ist nun ein persistenter unabhängiger Agent mit Identität, Alter, Geschlecht, Gesundheit, Hunger, Durst, Müdigkeit, Gefahrenreaktion und individuellem Ortsgedächtnis. In diskreten Schritten (15 Minuten bei gewöhnlicher Aktivität, eine Minute bei erkannten Raubtierbegegnungen) entscheidet es abhängig von Bedürfnissen und lokalen Sinnesreichweiten über Ruhen, Erkunden, Fressen, Trinken, Flucht oder Jagd. Die sichtbare Bewegung erfolgt zwischen diesen Schritten entlang geprüfter Wege mit modelliertem Bewegungstempo und einfachen Gelenkanimationen. Tiere merken sich erfolgreich genutzte Orte und meiden vorübergehend erkannte Gefahren. Die Erkundung orientiert sich an individuellen, bedarfsabhängig veränderlichen Streifgebieten; bei knappen Ressourcen wird der Suchradius größer. Landwirbeltiere können den breiten Fluss auch in einem größeren Sinnesradius wahrnehmen als kleine Futterobjekte (vereinfachte akustische/visuelle Wahrnehmung). Kein neuronales Netz: Die Tier-KI verwendet regelbasierte Entscheidungen und empirisches Ortsgedächtnis. Futter ist an fest platzierten Pflanzen und weiteren lokalen Flecken anteilig aus Zellbeständen verfügbar und wird tatsächlich aus dem kontinentalen Bestand abgezogen. Beerensträucher, Wildobstgehölze, Nussgehölze und Wurzelpflanzen besitzen eigene Standorte und Nahrungsvorräte; sichtbare Früchte hängen von der jeweiligen Verfügbarkeit ab. Verbrauchte Nahrung wird nicht allein durch den Tageswechsel ersetzt. Zuwachs und Abnahme folgen der Nettoänderung des kontinentalen Bestands. Zum Winterstart liegen begrenzte modellierte Beeren- und Nussreste der vorherigen Saison vor; dieser Anfangsbestand wird aus der Pflanzenbiomasse übertragen. Wurzeln bleiben unterirdisch und sind an ihren Blattrosetten zu erkennen. P führt zu einer tatsächlich verfügbaren Nahrungsquelle. Alle Mengen sind angenäherte Trockenmasse; die spätere Versorgung menschlicher Individuen ist noch nicht erprobt. Das Habitat ist eine begrenzte Stichprobe; reservierte Individuen werden aus den statistischen Kohorten entnommen und getrennt geführt, damit ihr Tod, Nachwuchs und Zu-/Abwanderung nicht doppelt gezählt werden. Zuwanderung ist nur aus vorhandenem Bestand am Rand möglich. Reproduktion erfordert einen lebenden geeigneten Partner in Reichweite, ausreichend gute Bedingungen und eine vereinfachte Trag-/Entwicklungsdauer. Seltene Tiergruppen werden nicht erzwungen. Aquatische Wirbellose bleiben aggregiert. Artspezifische Sinne, Verhalten, Genetik, Krankheiten, echte 3D-Sichtverdeckung und vollständige Anatomie fehlen noch. Der T-Beobachtungsmodus zeigt den Zustand des gewählten Landtiers im HUD.

### Kalender, Licht und Jahreszeiten

Reproduzierbarer Startzeitpunkt: 01.01.2026, 08:00 Uhr lokale mittlere Sonnenzeit am Startgebiet (keine Synchronisierung mit der PC-Uhr). Ein simulierter Tag dauert 86.400 Sekunden. Der gregorianische Kalender berücksichtigt Monatslängen und Schaltjahre; die astronomische Saison orientiert sich am tropischen Jahr von rund 365,2422 Tagen. Sonnenstand, Tageslänge und solare Tagesenergie ergeben sich näherungsweise aus Datum und Breitengrad nach NOAA; lokale Zeiten anderer Orte werden aus ihrer geschätzten Längendifferenz abgeleitet. Morgen-, Abend-, Nachtlicht sowie Laub und Schneebedeckung wechseln entsprechend Kalender und Modellzustand. Eine prozedurale Wolkenschicht über dem Detailgebiet bewegt sich mit einem deterministischen, variablen Windfeld. Wolkendichte orientiert sich am modellierten Niederschlag und der Bodenfeuchte als Näherungswert; Wolken sind in der Nacht dunkler, stärkere Bedeckung dämpft das Licht. Das ist keine volumetrische Meteorologie, keine vollständige Atmosphäre und keine Simulation von Regenpartikeln, Echtzeitschatten oder Mond. Die kontinentalen Kohorten werden weiterhin täglich aktualisiert; die individuellen Tiere und die beiden Oberflächeneffekte folgen der gleichen Simulationszeit. Standardtempo 1× Echtzeit; bei schnellerem Vorspulen bleiben die Zeiteinheiten gleich. Ab einem Tag pro Echtzeitsekunde zeigt der laufende Beobachter absichtlich eine Mittagsvorschau, um schnelle Hell-Dunkel-Wechsel zu vermeiden. In Pause und Echtzeit wird die tatsächliche simulierte Tageszeit angezeigt.

| Taste | Funktion |
| --- | --- |
| W / A / S / D, Q / E, Pfeile | Freier Flug und Blickrichtung |
| Mausrad / +/- | Bewegungsgeschwindigkeit unabhängig von der Ökologie |
| Shift / Ctrl | Flugschub ×5 / Präzisionsflug ×0,2 |
| G / Home / M / B / V | Detailliertes Startgebiet / Überblick / Gebirge / See / niedriger Flug |
| C / R / T / P | Höhle / flussabwärts am Ufer / dargestelltes Landtier / Nahrungspflanze mit verfügbarem Vorrat |
| Leertaste | Pause und Fortsetzen |
| F | Zeitfaktor 1×, 60×, 600×, 3.600×, 86.400×, 259.200×, 864.000×, 2.592.000×; tägliche Berechnung bei maximaler Beschleunigung hardwareabhängig |
| N | Pausieren und bis zur nächsten abgeschlossenen Tagesrechnung springen |
| 1–8 | Karte: pflanzliche Nahrung, Kleinsäuger, Vögel, große Pflanzenfresser, Fische, Raubtiere, Insekten, Wasser |
| H | Instrumente ein-/ausblenden |
| Esc | Lauf beenden und Auswertung speichern |

Für schnellere Langzeittests ohne Grafik:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --ecosystem --no-open --days 730 2>&1"
```

`--days` begrenzt die Laufdauer (1–36.500 Tage, Standard 730). `--seed` kann einen eigenen Ökosystem-Seed vorgeben; standardmäßig wird er aus dem Weltseed abgeleitet. Derselbe Kontinent und Seed ergeben denselben Tageszustand, unabhängig vom Beobachtertempo. Der grafische Modus speichert bei Erreichen der Laufdauer oder beim Schließen; der Headless-Modus auch nach Strg+C am Ende des aktuellen Tages.

### Modell

- Klima: Tagesmitteltemperatur und saisonaler Verlauf aus der Kartenzelle, modellierte Niederschläge, Schneeschmelze, Bodenfeuchte, Verdunstung und temporäre Oberflächenwasservorräte. Süßwasserangebot an kartierten Gewässern und Nachbarzellen ist eine vereinfachte, klimatologische Tagesmenge, kein hydrodynamischer Wasserhaushalt. Gewässerfläche wird aus See- und Flussdaten geschätzt.
- Pflanzen: Gras/Blätter, Obstbäume, Beerensträucher, Nuss- und Samenpflanzen, Wurzeln/Knollen, giftige Pflanzen und aquatische Produzenten. Lebende Biomasse, Samen, Keimung, Wachstum, Konkurrenz um modellierte Fläche, saisonale Fruchtbildung und Verfall sind getrennt. Samen können sich in geeignete benachbarte Zellen ausbreiten. Pilze wachsen aus organischem Material. Ohne vorhandene Pflanzen oder Samen entsteht in einem vollständig leeren Bestand nichts neu. Die Nahrungsbestände sind angenäherte Trockenmasse; sie sind nicht mit frischer Fruchtmasse gleichzusetzen und nicht notwendigerweise für Menschen essbar.
- Tiere: Insekten einschließlich bestäubender Arten, aquatische Wirbellose, Kleinsäuger, Vögel, größere Pflanzenfresser, Süßwasserfische und kleine Raubtiere. Gruppen besitzen altersabhängige Entwicklung, Nahrung und Wasserbedarf, Fortpflanzung, natürliche Sterblichkeit, Hunger- und Durststerblichkeit, sowie begrenzte Abwanderung innerhalb geeigneter Lebensräume. Vögel legen Eier, die in einem 21-Tage-Modell zeitverzögert schlüpfen können. Außerhalb der reservierten lokalen Individuen sind Tierbestände stetige erwartete Anzahlen und können Bruchteile enthalten; Gilden sind keine exakten Spezies. Eine kontinental ausgestorbene Gruppe wird nicht künstlich wieder eingesetzt.
- Nahrungsnetz: Tiere konkurrieren um endliche lokale Bestände; Entnahmen werden anteilig begrenzt. Räuber finden selten gewordene Beute weniger leicht; es gibt keine garantierten Mindestbestände. Tierabfälle, Verfall und natürlicher Tod liefern organisches Material für Zersetzer. Konkurrenz, Prädation und Bestäubung verändern Bestände. Das System ist offen für solare Primärproduktion und Verluste an die Umwelt, kein vollständiges Energie-, Nährstoff- oder Stoffbilanzmodell.
- Alle Dichten, Kohortenraten, Fraßmengen, saisonalen Kurven und Schwellen sind **hypothetische Modellparameter**, keine gemessenen Bestände einer realen Region. Die kontinentalen Altersklassen sind statistische Kohorten; die lokalen Individuen besitzen eigene Lebensläufe; Lebensdauer und Fortpflanzung der späteren Menschen sind davon unabhängig. Migration bei Fischen bildet nur benachbarte geeignete Gewässerzellen ab, nicht die tatsächliche Netztopologie. Krankheiten, konkrete Arten und regionale Genetik fehlen noch; individuelle Paarung wird nur im lokalen Modell simuliert. Der Jahreskalender hat entsprechend dem gregorianischen Kalender 365 oder 366 Tage.

### Auswertung

Jeder Lauf speichert getrennt unter `output/ecosystem/<UTC-Lauf-ID>/`:

- `ecosystem_report.json`: Start-/Endzustand, wöchentliche Bestands- und Nahrungsentwicklung des Kontinents sowie der vorgesehenen Startzelle, Daten zum Startgebiet einschließlich modellierter Fluss- und Höhlendistanz, Süßwasser-Zellabstand, Geburten, Todesursachen und Aussterbeereignisse sowie lokale Einzeltiere, Lern-, Verhaltens- und Wanderungsereignisse.
- `ecosystem_state.npz`: die numerischen Bestände und Umweltzustände je Rasterzelle zum Laufende. Das Array animals enthält nur nicht reservierte Kohorten, individual_counts die je Gilde und Zelle reservierten lebenden Individuen; zusammen ergeben sie den Gesamtbestand. Der analytische Schnappschuss ist noch kein fortsetzbarer Spielstand.

Ziel des ersten Modells ist das Erkennen instabiler Nahrungsnetze, nicht das Erzwingen eines konstanten Bestandes. Die lokale Nahrung, Wasserentnahme und Tierinteraktion sind erste Schritte zur späteren Integration der KI-Bewohner. Der Übergang von statistischen Beständen zu einer vollständig räumlich simulierten Welt ist noch nicht abgeschlossen. Ein gespeicherter Zustand ist weiterhin eine Auswertung, kein fortsetzbarer Spielstand.

Wissenschaftliche Grundlagen (Mechanismen, nicht Zahlenparameter): [USGS – Ufervegetation und Tierhabitat](https://www.usgs.gov/centers/southwest-biological-science-center/science/riparian-vegetation-grand-canyon-overview?page=1), [USGS – Durchfluss und Fließgeschwindigkeit](https://www.usgs.gov/water-science-school/science/how-streamflow-measured), [NOAA – Wolken und Wind](https://www.noaa.gov/jetstream/clouds), [OpenStax – Verhaltensbiologie](https://openstax.org/books/biology/pages/45-7-behavioral-biology-proximate-and-ultimate-causes-of-behavior), [OpenStax Biology 2e – Energiefluss](https://openstax.org/books/biology-2e/pages/46-2-energy-flow-through-ecosystems), [USGS – Wasserkreislauf](https://www.usgs.gov/special-topics/water-science-school/water-cycle), [Van Leeuwen et al. – Beutedichte und Räuberreaktion](https://pubmed.ncbi.nlm.nih.gov/17601148/), [Predator type influences the frequency of functional responses to prey](https://pmc.ncbi.nlm.nih.gov/articles/PMC7013479/). Astronomische Grundlagen: [NOAA – Solar Position Calculations](https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF), [US Naval Observatory – Leap Years](https://aa.usno.navy.mil/faq/leap_years). Tests: `python -m unittest discover -s tests -p test_ecosystem.py -v` und `python -m unittest discover -s tests -p test_habitat.py -v`.

## Adam und Eva – dauerhafte gemeinsame Testwelt, Version 21

Aus dem Verzeichnis `Genesis`:

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --no-open
..\.venv\Scripts\python.exe -m genesis --life-test
```

Der erste Lauf misst KI und Testwelt im Python-Prozess; der zweite startet den nativen Panda3D-Viewer mit zwei detaillierten Erwachsenenmodellen in **einem gemeinsamen 60 × 60 m Testfeld**. Die beiden KI-Modelle, Besuchszähler, Körperzustände und Zufallszahlengeneratoren sind unabhängig. Beide erleben dieselbe Testwelt. Die laufende Welt wird nie automatisch ersetzt. Von V15 bis V33 regenerierten ausschließlich die ursprünglichen losen Futterstellen alle sieben simulierten Tage. V34 ersetzt dieses Verhalten durch die saisonale Regeneration. Wenn beide Menschen sterben, bleiben der letzte Zustand, die Tiere und der verbliebene Vorrat für den Beobachter erhalten; die gemeinsame Simulation hält an. Nur ein bewusst neuer Start erzeugt einen neuen Versuch.

### V38.1 – Begriffe und Forschungsaufträge im Prophetenkanal (V37-Testwelt)

Die Figuren- und Weltphysik aus V37 bleibt unverändert. Der Prophetenkanal ist ausdrücklich ein zusätzlicher Beobachtermodus und keine Voraussetzung für die normalen unbeeinflussten Tests. Auf Windows aus dem Genesis-Verzeichnis starten:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --life-test --prophet --output output-v38-1 2>&1"
```

- P öffnet die Kommunikation mit Eva; während der Eingabe pausiert die Simulation, nach Enter oder Senden läuft sie weiter (sofern sie nicht vorher manuell pausiert war). Esc schließt zuerst das Dialogfenster. Es gibt keinen direkten Nachrichtenkanal zu Adam.
- Beispiele: „Wie geht es dir?“, „Was hast du in der Hand?“, „Nimm einen Stock“, „Nimm den brennenden Ast“, „Lege den Stock ab“, „Trink Wasser“, „Iss etwas“, „Ruh dich aus“ und „Abbrechen“.
- V38.1 trennt Worterkennung, eigene Erfahrung und erlernte Fähigkeiten. 18 Begriffe aus der vorhandenen Welt werden erkannt, darunter Feuer, Stock, Stein, Baum, Wasser, Nahrung, Möbel und Tiere. „Was weißt du über Feuer?“ antwortet mit Evas tatsächlich modellierten Beobachtungen und Erfahrungen; ohne solche kennt sie nur das Wort. Es werden keine naturwissenschaftlichen Erklärungen vorgegeben.
- „Erforsche Feuer“ oder „Untersuche einen Stein“ beauftragt Eva, ein passendes Objekt selbst zu finden und mit der vorhandenen INSPECT-Aktion zu untersuchen. Die Bestätigung dokumentiert die erste tatsächliche Untersuchung, nicht vollständiges Verständnis oder eine wissenschaftliche Entdeckung. Manche Begriffe (z. B. Wasser und Tiere) sind bereits benennbar, haben aber noch keinen eigenen Forschungsauftrag.
- „Mache Feuer“ nutzt die bestehende WORK-Aktion nur, wenn Eva ihre wirksame Anwendung bereits erlebt oder beobachtet hat. Andernfalls versucht sie Feuer zu untersuchen und lernt weiter über ihre bisherige autonome Aktionsauswahl. Der Auftrag selbst verrät keine Herstellungsmethode. Ein Waldbrand allein zählt nicht als eigene Feuererzeugung. Ohne passende Materialien oder selbst erworbene Fähigkeiten kann der Auftrag scheitern. Die Weltphysik und die normalen Lernregeln bleiben unverändert.
- Die Sprache ist eine begrenzte lokale deutsche Eingabeübersetzung, kein frei sprechendes Sprachmodell und kein Nachweis von Bewusstsein. Fragen zum Zustand werden aus Evas aktuellem Körper- und Angstzustand beantwortet. Unbekannte oder nicht implementierte Anweisungen werden vollständig abgelehnt; kein Teilbefehl wird herausgelöst. „Iss Adam“, „Iss den Löwen“ oder „Iss die Katze“ werden nicht umgesetzt.
- Ein Auftrag ist eine zeitlich begrenzte Absicht, die vorhandene lokale Wahrnehmung, Erinnerungen, Wegplanung und reguläre Aktionen verwendet. Es wird nicht teleportiert, erschaffen, automatisch gesammelt oder physisch eingegriffen. Durst, Hunger, Gefahr, Schlaf, belegte Hände und andere laufende Vorhaben können die Ausführung verhindern; unbekannte Objekte müssen erst auf normalem Weg gefunden werden. Eine erfolgreiche Ausführung wird erst nach Rückmeldung des tatsächlichen Weltzustands bestätigt. Aufträge haben maximal einen simulierten Tag Gültigkeit. Ausgeführte Aktionen durchlaufen dieselben physikalischen und Lernmechanismen wie bisher. Die vorhandene soziale Beobachtung kann weiterhin zu Lernen durch Beobachtung führen; es gibt keine automatische Wissensübertragung an Adam.
- Der Modus speichert Nachrichten, Absichten, Ablaufstatus und tatsächlich ausgeführte Handlungen in observation.json und im gegebenenfalls erstellten report.json unter prophet. Ausgabepfad: life-test/3d/prophet. Derselbe Startseed ohne dieselben intervenierenden Nachrichten gewährleistet keinen identischen Versuch. Dialogzeiten sind keine vergleichbaren reinen Leistungsbenchmarks. Der Betrachter trägt Revision 38.1, die Simulationsbasis weiterhin Revision 37.

### V37 – Mehrtägiger Waldbrand und brennende Äste

Der begrenzte V36-Waldabschnitt erhält endliche zusätzliche Totholzvorkommen. Der Brand kann dadurch mehrere simulierte Tage bestehen, ohne dass Brennstoff nachgefüllt oder das Feuer wiederholt künstlich entzündet wird. Die tatsächliche Dauer hängt vom Brennstoffbestand und den Wetterzuständen ab.

- Einzelne tragbare Äste liegen außerhalb der brennenden Fläche, auch zur Lichtung hin. Sie können bei anhaltender lokaler Feuereinwirkung zeitversetzt Feuer fangen. Unterschiedliche Expositionsschwellen sind vereinfachte Testparameter, keine real gemessenen Entzündungszeiten. Die Äste selbst verbrennen weiterhin in begrenzter Zeit.
- Ein brennender Ast erscheint mit einem Holzstück und Flamme als eigenes Objekt. Ein erreichbarer Ast kann mit der bisherigen TAKE-Aktion aufgenommen, getragen und wieder abgelegt werden. Seine verbleibende Brennstoffmasse geht mit ihm mit. Keine automatische Aufnahme, Erzeugung oder Verlängerung der Brenndauer eines getragenen Astes.
- wildfire_v37 erfasst die Dauer des Waldbrandes, alle ergänzten Brennstoffe, Randast-Entzündungen mit Herkunfts-ID, verfügbare Aufnahmegelegenheiten sowie tatsächliche Astaufnahmen. Die individuelle Beobachtung und Erreichbarkeit brennender Äste werden in wildfire_v36.individuals mitgezählt. Alle bisherigen Statistiken bleiben erhalten.
- V36 ist intern weiterhin für Vergleiche verfügbar; V37 ist die Standardversion. Die Lernregeln, Bedürfnisse, Jahreszeiten, Tierpopulation und der Kontinentgenerator bleiben unverändert.

Start: wie V36 mit dem neuen Ausgabeverzeichnis output-v37.

### V36 – Begrenzter Waldbrand

Auf der V35-Welt wird für dieses Experiment einmalig ein 64 m² großer, samenabhängig ausgewählter Waldabschnitt am Rand der Lichtung mit endlich vielen Brennstoffvorkommen ergänzt. Das Ereignis ist für 18 Uhr des ersten Testtages vorgesehen; starker Regen kann es verschieben. Die Auswahl berücksichtigt die Sichtbeziehungen zur zentralen Wasserstelle, ohne Adam oder Eva zum Brand zu versetzen. Die Ausbreitung folgt dem diskreten Brennstoff- und Wettersystem; eine bestimmte verbrannte Fläche wird nicht garantiert. Benachbarte vorhandene Brennstoffe können ebenfalls Feuer fangen. Es gibt keine unsichtbare Wand, die den Brand physisch auf das Testfeld beschränkt.

- Rauch ist hier eine vereinfachte lokale Sicht- und Gesundheitsbelastung, keine CFD-Simulation. Die Personen bekommen den wahrnehmbaren Reiz, die Wärme und gegebenenfalls Gesundheitsschäden, aber keine Brandkenntnisse, keine vorgegebene Flucht-/Löschaktion und keine Belohnung für das bloße Ansehen des Feuers. Tiere können ebenfalls Schaden nehmen; Schafe weichen bei starker lokaler Hitze oder Rauch aus.
- Der modellierte Waldboden enthält eine endliche zusätzliche Streumasse. Nach anhaltendem Brand werden Boden und betroffene Bäume als verkohlt dargestellt. Die Bäume bleiben als stehende Stämme bestehen; betroffene Früchte gehen verloren und werden als verbrannte Nahrung protokolliert. Keine vollständige Baum-Biomasse-, Brandchemie- oder Waldregenerationssimulation.
- Der Beobachter sieht Brandflächen, Flammen, Glut und modellierte Rauchschwaden. Im Bericht wildfire_v36 stehen Start, Ende, Ausbreitung, verbrannte Fläche, Bäume, Brennstoffbilanz, wahrgenommene Flammen, Bewegungen hin zu oder weg von sichtbaren Flammen, tatsächliche Entnahmen brennender Zweige, Rauchbelastung, Rauchschäden und besuchte Brandflächen. Die bisherigen V35-Statistiken bleiben erhalten. Die Tierpopulation, Jahreszeiten, Lernmodelle und normalen Ressourcenregeln werden nicht zur Überlebensgarantie verändert.

Start: wie V35 mit dem neuen Ausgabeverzeichnis output-v36.

### V35 – Dunkelheit, Tieraktivität und transportierbares Feuer

V35 war die Standardversion. Die früheren Versionen bleiben intern für Vergleichstests verfügbar. Die Zeit- und Jahreszeitenregeln aus V34 bleiben bestehen.

- Tageslicht, Dämmerung, angenäherte Mondphase, Regen, Schutzraumöffnungen und Feuer bestimmen die Sichtweite. Es gibt keine konstante Mindestreichweite im Dunkeln. Gehör, Geruch, Erinnerung und lokale Berührung bleiben als separate Wege zur Orientierung erhalten. Unbekannte Wände werden nicht mehr pauschal gemeldet. Eine versuchte Bewegung gegen eine feste Barriere liefert eine ertastete Sperrkante; bei unbekannten Baumzellen oder einer Begegnung mit einem Tier kann die Bewegung kurz stoppen. Die Rasterzelle bleibt anschließend begehbar, damit ein einzelner Baumstamm keine ganze Zwei-Meter-Zelle versperrt. Gleiche Zellen für Adam und Eva sind weiterhin erlaubt. Das ist keine kontinuierliche Körpersimulation.
- Der Löwe hat eine höhere Lichtempfindlichkeit und jagt im Modell von einer halben Stunde vor Sonnenuntergang bis eine halbe Stunde nach Sonnenaufgang. Tagsüber ruht er überwiegend, kann aber beispielsweise trinken und bei großem Hunger vorhandene Reste aufsuchen. Schafe ruhen überwiegend nachts, weichen jedoch bei wahrgenommener Gefahr aus und können bei starkem Bedarf weiterhin Nahrung oder Wasser suchen. Die Katze bleibt flexibel. Alle Tierarten berücksichtigen Licht, physische Hindernisse und Kontakt; Orientierung ist bei schwachem Licht vereinfacht und nicht als gemessene artspezifische Sehphysiologie kalibriert.
- Gewitter können zu jeder Stunde auftreten, 32 endliche Totholzvorkommen ergänzen den vorhandenen Brennstoff. Glut entsteht bei geringem Restbrennstoff und liefert weniger Licht/Wärme. Ein erreichbares Feuer kann mit der bisherigen TAKE-Aktion ein kleines brennendes Holzstück abgeben. Getragenes Feuer verbraucht weiter Brennstoff, kann seine Umgebung erhellen, abgelegt/verloren werden oder erlöschen. Kein dauerhaftes Feuer und kein Feuerwissen werden den Individuen vorgegeben. night_v35 protokolliert Licht, ertastete Kanten, Kontakte, Tieraktivität, Nachtfeuer, Glut, Brennstofftransport und Massebilanz. V34- und V33-Statistiken bleiben erhalten.
- Die Beobachteranzeige ergänzt die geschätzte individuelle Sichtweite. JSON: genesis-live-observation-v35.

### V34 – Jahreszeiten, Wärme, Feuer und anpassbare Beobachteranzeige

V34 war die Standardversion des gemeinsamen 3D-Lebenstests. V33 bleibt intern für Vergleichstests verfügbar. Der Umweltkalender ist unabhängig von der Körperzeit: 24 Stunden pro Tag, vier Jahreszeiten mit je sieben Tagen, 28 Tage je Umweltjahr. `ClimateConfig(season_days=7)` ist der veränderbare Laborparameter. Die fünf Minuten Körperzeit je Schritt und die beschleunigte Schafentwicklung aus V33 bleiben unverändert.

- Die modellierten saisonalen Temperaturbereiche (Minimum/Maximum) beginnen bei Frühling 5/15 °C, Sommer 16/28 °C, Herbst 3/12 °C und Winter -8/2 °C. Temperatur und Tageslänge ändern sich stetig; Wind und Regen sind seedabhängig. Das Sonnenlicht bestimmt sowohl die 3D-Beleuchtung als auch die tatsächliche sichtbare Umgebung der Testpersonen. Geruch, Gehör, Erinnerung und erfahrener Kontakt bleiben von der visuellen Dämmerung unterscheidbar.
- Die ursprünglichen natürlichen losen Nahrungsstellen wachsen im Frühling täglich um bis zu eine Portion und im Sommer bis zu zwei Portionen je Stelle nach; Sommerkapazität bis zum Doppelten. Drei zusätzliche natürliche Stellen sind ausschließlich im Sommer produktiv. Im Herbst und Winter wachsen weder diese Nahrung noch Gras nach. Bestehende Vorräte verschwinden nicht beim Jahreszeitenwechsel; die Tischquelle wird nicht aufgefüllt. Von Menschen abgelegte lose pflanzliche Nahrung und gelöstes Obst altern temperaturabhängig. Die Alterung wird für lokale Portionen näherungsweise erfasst, nicht als lückenloser individueller Verderbsverlauf beim Umfüllen. Nüsse und Gewebe haben weiterhin die bisherigen eigenen Modelle.
- Der vereinfachte Wärmehaushalt modelliert Körpertemperatur, Umgebungseinfluss, Aktivität, Bett, begrenzte isolierende Wirkung getragener Naturteile, Wärme aus Feuer, zusätzlichen Hunger/Durst und Gesundheitsschäden bei Unterkühlung, Überwärmung und Rauch im Schutzraum. Er ist nicht als medizinisches Modell kalibriert; der Schutzraum hat eine idealisierte Temperaturträgheit ohne aktive Heizung. Ein eigener Erfahrungswert speichert nur tatsächlich beobachtete thermische Linderung an besuchten Orten. Es wird kein Wissen um die Jahreszeit, eine Feuerstelle oder eine Wärmeschutzstrategie in die Lernmodelle geladen.
- Seedabhängige Gewitter können vorhandenen trockenen Brennstoff entzünden; die allgemeinen Materialhandlungen können durch wiederholte Reibung oder geeignete Impakte ebenfalls einen Flammenzustand auslösen. Dazu muss physischer Brennstoff vorhanden sein. Er wird beim Feuer in einen endlichen Brennstoffvorrat überführt. Wärme und sichtbares Licht nehmen mit Entfernung ab; Wände unterbrechen die direkte Wirkung. Brennstoff geht beim Brennen zurück, Regen beschleunigt das Erlöschen, Wasser kann eine Flamme löschen, nahe brennbare Gegenstände können Feuer aufnehmen. Übertragene, verbrannte, erloschene Restmasse und aktiver Vorrat werden bilanziert. Erkaltete Reste sind noch kein wiederverwendbarer Werkstoff. Feuer, Verbrennung und Rauch sind diskrete Laborapproximationen, keine CFD-/Chemiesimulation. Kochrezepte, vollständiges Bekleidungs-/Isolationsmodell, Brandverletzungsmechanik, Wiederverwendung von Asche und selbst entwickelte Fackeln sind noch nicht ausgearbeitet.
- Der Löwe erhält nach einem tatsächlichen Angriff zusätzliche Erschöpfung, Energieverbrauch und Erholungszeit. Er berücksichtigt erreichbare vorhandene Fleischreste über eine größere Entfernung, bewegt sich tagsüber bei geringerem Hunger seltener im Wald und meidet starke Wärme. Das ist keine Garantie für ein stabiles Ökosystem oder einen Schutz vor Angriffen außerhalb des Wärmeeinflusses.
- Die Beobachteranzeigen für Adam und Eva sind oben an den Seiten verankert und werden in Zeilen umgebrochen und an das Seitenverhältnis angepasst. Dazu kommen Weltzeit, Saison, Wetter, Feuer, Körpertemperatur und thermisches Unbehagen. Das JSON-Schema ist `genesis-live-observation-v34` mit `climate_v34`; V33-Tierdaten und ältere Lernstatistiken bleiben erhalten.

Start unter Windows aus dem Verzeichnis Genesis:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --life-test --output output-v34 2>&1"
```

### V33 – Nahrungskette, Schafherde und tierische Ressourcen

V33 erhält Gelände, Lernmodelle, Menschen, Werkstoffe und Regenerationsregeln von V32. Hinzu kommt eine eigenständige Tierpopulation: acht Schafe (vier weiblich, vier männlich), individuelle Gesundheit, Hunger, Durst, Müdigkeit, Herdenbewegung, Flucht und Grasen.

- Fortpflanzung setzt ein erreichbares, gesundes, fortpflanzungsfähiges Paar voraus. Ein Bock ist gleichzeitig höchstens einer laufenden Trächtigkeit zugeordnet. Die Tragzeit beträgt fünf **simulierte Testtage**; ein Lamm entsteht am Aufenthaltsort der Mutter, mit individuellen Eltern, Geschlecht, Masse und Alter. Ein verstorbenes Mutterschaf gebärt nicht. Eine Geburt wird nicht zum Auffüllen einer Sollbestandszahl ausgelöst. Die Mutter erhält einen Tag Erholungszeit. Junge Tiere bleiben zunächst drei Testtage von der Mutter abhängig und erreichen die Fortpflanzungsfähigkeit frühestens nach 14 Tagen und bei mindestens 35 kg Körpermasse; diese gezielt beschleunigten Werte sind keine realen Entwicklungsdaten.
- Gras ist ein räumlich endlicher Vorrat (1.800 g pro geeignetem Feld, Wachstum bis zu 120 g pro Feld und Tag). Schafe entnehmen Gras und Wasser physisch; Hunger, Durst und Pflege der Lämmer beeinflussen die Fortpflanzung. Die vereinfachte Gras-, Wasser- und Populationsbilanz wird getrennt ausgegeben.
- Der Löwe kann lokal wahrgenommene Schafe, aber auch die bisherigen Beutetiere verfolgen. Er bevorzugt Schafe in vergleichbarer Entfernung, wird durch das Töten nicht satt und frisst tatsächlich Fleischportionen; eine begonnene Mahlzeit endet bei Sättigung oder wenn die Quelle nicht mehr erreichbar ist. Die Reste bleiben endlich verfügbar. Andere vom Löwen erlegte Beute liefert ausschließlich ihm bzw. der Katze Nahrung, nicht den menschlichen Testbots. Ein toter Löwe ist keine neue Nahrungsquelle für Adam oder Eva.
- Ein totes Schaf erzeugt einmalig ein nicht tragbares Überbleibsel mit modelliertem nutzbarem Gewebe (42 % der Körpermasse, 250-g-Portionen). Die vorhandenen allgemeinen Handlungen erlauben Berührung, Untersuchung, Materialentnahme, Essen und Transport. Die lebenden Schafe sind wahrnehmbare, verletzliche Körper, keine bereits verfügbaren Futterportionen. Nach einem Testtag altert Gewebe, nach drei Tagen wird es als verdorben aus dem essbaren Vorrat entfernt. Diese Zeitwerte und die Nährwert-/Gesundheitswirkungen sind vereinfachte Testannahmen, keine Lebensmittel- oder Tierphysiksimulation. Fleisch bleibt auch in transportierten Portionen gleich alt. Die Gesamtbilanz umfasst Anfangsangebot, Nachwachsen, neu verfügbar gewordene tierische Portionen, Konsum, Verderb und Restbestand; ein separates Teilkonto pro Überbleibsel prüft, dass Portionen nicht dupliziert werden.
- Ein Individuum nimmt Tierfütterung nur wahr, wenn das Tier und der Vorgang tatsächlich in seinem Sichtfeld liegen. Gesehene Handlungen können Anlass für eine neugierige Untersuchung sein, werden aber nicht als Ernährungswissen gewertet. Eigener Gewebekonsum wird getrennt protokolliert; nur tatsächliche Bedürfnislinderung aktualisiert die bestehende gelernte Handlungsbewertung. Es gibt keine Jagdaufgabe, Viehzuchtstrategie oder Bauanleitung.
- Der 3D-Viewer zeigt die einzelnen Schafe, proportional verkleinerte Lämmer und den Herdenstand, sowie die Endlichkeit der tierischen Vorräte. Die JSON-Berichte enthalten `food_chain_v33`, getrennte Gras-, Wasser-, Nahrungs- und Populationsbilanzen sowie beobachtete und eigene Konsumerfahrungen. Alte Versionen bleiben als interne Testkonfigurationen vorhanden.

Die Tragzeit realer Schafe beträgt im Mittel 147 Tage ([MSD Veterinary Manual, Breeding, Parturition, and Common Lamb Diseases of Sheep](https://www.msdvetmanual.com/management-and-nutrition/preventative-health-care-and-husbandry-of-sheep/breeding-parturition-and-common-lamb-diseases-of-sheep)). Für die gegenwärtige kurze Entwicklungsphase ist die künstlich beschleunigte Fortpflanzung ausdrücklich gewollt. Milch, Stoffwechsel, Körperwachstum, Krankheit sowie Zerfall von Gewebe werden nicht vollständig biologisch oder massenenergetisch modelliert. Wolle, Haut, Knochen und weiterführende Viehzucht sind noch keine ausgearbeiteten Herstellungssysteme.

Start unter Windows aus dem Verzeichnis Genesis:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --life-test --output output-v33 2>&1"
```

### V32 – individuelle Emotionen, Werkstoffe und technische Erfahrungen

V32 behält die gemeinsame V31-Testwelt, die getrennten Lernmodelle, die Nahrungsregeneration und die bisherigen körperlichen Bedürfnisse bei. Es gibt keine vorgeschriebene Abfolge von Erfindungen.

- Sechs vorhandene Kokosnussschalen haben unterschiedliche Fassungsvermögen (220, 350 oder 500 ml). Drei zunächst geschlossene Hohlkörper (950, 1.400 oder 1.800 ml möglich), zwei bearbeitbare Tonkörper, fünf Blätter und drei Pflanzenfasern ergänzen die erreichbaren natürlichen Materialien. Die Werte sind Modellannahmen, keine gemessenen Materialdaten.
- Neue allgemeine Handlungen erlauben Bearbeiten, Verbinden und Trennen erreichbarer Materialien. Ein geschlossener Hohlkörper kann vor der Bearbeitung kein Wasser aufnehmen; Ton kann Wasser verlieren. Eine Abdeckung reduziert je nach Material und Fläche den Bewegungsverlust von Wasser. Feste Materialstücke können über begrenzt belastbare flexible Verbindungen zusammengesetzt werden. Materialmasse und Wasser werden bilanziert; Trennungen erzeugen keine neuen Ressourcen.
- Die individuellen Modelle erhalten keine Liste funktionierender Rezepte oder unbekannter Fassungsvermögen. Erst tatsächliche Erfolge und Verluste beeinflussen die Einschätzung. Eine selbst bearbeitete Höhlung wird erst nach selbst beobachtetem Wasserfüllen als funktionierendes Gefäß gezählt.
- Beobachtung, mögliche erstmalige Nachahmung, bereits zuvor bekannte Handlung, spätere selbstständige Anwendung und Transfer auf einen anderen Kontext werden getrennt protokolliert. Eine zeitliche Übereinstimmung ist kein Beweis, dass eine Handlung ursächlich durch Nachahmung erlernt wurde. Unbeobachtete Handlungen des anderen Individuums werden nicht übermittelt.
- Freude, Zufriedenheit, Hoffnung, Zuversicht, Überraschung, Frustration und Traurigkeit sind individuelle, dimensionslose und zeitlich abklingende Modellzustände. Erfolg und Misserfolg beeinflussen das Lernen, erneute Versuche und die Neugier. Tatsächlich wahrgenommener Verlust des anderen Individuums kann Traurigkeit auslösen. Diese Zustände simulieren funktionale Rückmeldungen, nicht nachgewiesenes Bewusstsein oder menschliche Gefühle.
- Das 3D-Testfeld zeigt die neuen Materialien und zusammengesetzten Gegenstände; das Beobachtungsfenster und die JSON-Berichte zeigen die individuellen Emotions- und Lernwerte. Die Gestaltungs- und Flüssigkeitsmodelle sind vereinfachte diskrete Mechanismen, keine vollständige Materialphysik oder freie 3D-Konstruktion. Das Erfinden eines Werkzeugs oder das Überleben ist nicht garantiert.

Start unter Windows aus dem Verzeichnis Genesis:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --life-test --output output-v32 2>&1"
```

### V31 – körperliche Folgen, soziale Neugier und gemeinsames Lernen

Die V30-Welt einschließlich der endlichen Tischvorräte, der beiden Ausgänge und der Tiere bleibt erhalten. V31 ergänzt das individuelle Selbstmodell; es gibt weiterhin keine gemeinsam benutzte KI und keinen gemeinsamen Wissensspeicher.

- Hunger, Durst und Müdigkeit gehen in dieselbe 24-Schritte-Abwägung ein. Eigene beobachtete Bewegungs- und Ruhekosten, Erholung auf tatsächlich erprobten Oberflächen, Weggefahr sowie beobachtete Gesundheitsverluste ergänzen die Vorhersage. Müdigkeit wird auch dann berücksichtigt, wenn noch keine Verletzung erlebt wurde. Die Energie ist weiterhin 1 minus Müdigkeit, kein zusätzliches Bedürfnis. Die Bewertung ist eine begrenzte heuristische Prognose, keine exakte biologische Rechnung.
- Soziale Motivation nutzt die vorhandenen individuellen Bindungs- und Neugierwerte. Bei geringem unmittelbarem Druck kann eine Person einen zuletzt wahrgenommenen Begleiter auf einem kurzen, bekannten Weg suchen. Der Zielort ist die letzte eigene Sichtung, nicht dessen aktuelle verborgene Position. Akute Gefahr und hohe körperliche Bedürfnisse unterbrechen die soziale Suche.
- Eine Person kann nach einer eigenen erfolgreichen Erfahrung mit Essen, Trinken, Sammeln oder Gefäßbefüllen die Aufmerksamkeit einer wahrgenommenen zweiten Person durch ein Signal suchen. Diese kann freiwillig schauen, sich zum Geräusch drehen oder das Signal ignorieren. Nur bei beobachteter Aufmerksamkeit und weiterhin passendem Handlungskontext wird der bereits erprobte Vorgang ausgeführt. Tatsächlich wahrgenommene Handlungsfolgen werden mit den bestehenden Beobachtungs- und Lernmechanismen erfasst. Kein Erfolg, kein Wissensübertrag ohne Beobachtung und keine automatische Übernahme der privaten Erinnerung. Auch Handlungen, die nach einem gewöhnlichen Signal beobachtet werden, können gelernt werden.
- Die Zähler unterscheiden gesendete Einladungen, angenommene Signale, absichtliche Demonstrationsversuche, erfolgreiche eigene Ausführung, Aufmerksamkeit vor und nach Ausführung, Beobachtungen nach einem angenommenen Signal und spätere eigene erfolgreiche Wiederholung im beobachteten Kontext. Eine zeitliche Folge beweist noch nicht, dass die Beobachtung die Ursache für die Wiederholung war.
- Der objektive Beobachter erfasst zusätzlich gemeinsame Lebenszeit, tatsächliche Abstandsdaten in Zellen, gemeinsame Zeit im Schutzraum, Nähe (höchstens zwei Zellen), Wiederannäherungen nach mindestens sechs getrennten Schritten und längste Trennung. Diese objektiven Daten stehen den KI-Bots nicht zur Verfügung. Die Beobachtungs- und Modelldateien enthalten `social_v31`; die Kontaktstatistik führt `social_group_observer`. Die 3D-Anzeige zeigt Einladungen, Demonstrationen, Beobachtungen und körperliche Abwägungen. 

Die neue Architektur ist eine Kombination aus individueller Merkmals-Q-Lernarchitektur, erfahrungsbasierten Modellen und begrenzten Handlungsheuristiken. Sie ist kein Beweis für Bewusstsein, Sprache oder ein menschliches Sozialverhalten. Eine eigenständige Vorratsanlage, soziale Verständigung und Überlebensfähigkeit sind weiterhin offen; keine Ergebnisse werden erzwungen.

**Kopflose Wiederholung mit drei V30-Master-Seeds** (288 Schritte pro Tag):

| Master-Seed | V30 Schritte Adam / Eva | V31 Schritte Adam / Eva | V31 Portionen im Schutzraum abgelegt | V31 maximaler Wasservorrat im Raum |
|---|---:|---:|---:|---:|
| 4030971610170659569 | 3052 / 1884 | 2922 / 2066 | 0 | 500 ml |
| 4348154927920183942 | 2986 / 2233 | 2385 / 3710 | 3 | 997 ml |
| 12853729618954454245 | 2978 / 1741 | 2787 / 3820 | 9 | 1480 ml |

Die durchschnittliche Lebensdauer stieg in genau diesen drei Vergleichen von 8,61 auf 10,24 Tage. Alle sechs Personen starben weiterhin. Nahrung und Wasser blieben bilanziert. Die abgelegten Portionen sind kumulierte Handlungen, keine gleichzeitig vorhandenen Bestände. Protokolliert wurden 2978 körperliche Alternativenvergleiche, 41 Suchen nach dem zuletzt gesehenen Begleiter, 98 objektive Wiederannäherungen, 11 absichtliche Einladungen, zwei erfolgreiche absichtliche Ausführungen (eine bei vor und nach der Aktion wahrgenommener Aufmerksamkeit) und zwei Beobachtungen nach angenommenen Signalen. Keine spätere eigene erfolgreiche Wiederholung im beobachteten Kontext wurde in diesen drei freien Läufen gezählt. Der kontrollierte Welt-Test bestätigt jedoch den möglichen vollständigen Ablauf vom Signal über die sichtbare Handlung bis zur selbst ausgeführten Wiederholung. Eine verlässlich funktionierende soziale Weitergabe ist damit noch nicht nachgewiesen. Die drei Durchläufe sind keine statistisch belastbare Aussage; mehrere Mechanismen wurden gleichzeitig geändert.

302 Tests der gesamten Regression liefen erfolgreich (300 bestanden, zwei übersprungen; die teuren Auswertungsaufrufe der Tests wurden auf eine Episode begrenzt). Nach den letzten Korrekturen liefen alle neun gezielten V31-Tests erfolgreich, einschließlich des zusätzlichen kontrollierten Welt-Tests. Der Windows-Panda3D-Viewer muss auf dem Zielrechner geprüft werden.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v31
```

### V30 – Erwartungsangst, Sicherheitsgefühl und Handlungsfolgen

V30 baut auf der V29-Geometrie auf. Beide Personen starten weiterhin im gemeinsamen Schutzraum. Löwe, Katze, Bewegung, Heilung, Anfangsressourcen und die natürliche siebentägige Regeneration der fünf Außenfutterstellen bleiben unverändert. **Der vorhandene Nahrungsvorrat auf dem Tisch ist jetzt endlich:** Er wird verbraucht und kann nur durch Handlungen neu ergänzt werden, nicht durch automatische Regeneration. Ältere interne Versuchsversionen behalten ihre bisherige Tischregeneration.

- Akute Angst bleibt die bisherige körperliche Gefahrenreaktion. Zusätzlich besitzt jedes Individuum einen zeitlich fortgeschriebenen Erwartungswert für mögliche Bedrohungen. Er basiert auf eigenen wahrgenommenen Begegnungen, beobachteten Verletzungen, bekannten Orten sowie der begrenzten Verallgemeinerung beobachteter Umgebungsmerkmale. Er benötigt keine aktuelle Sicht auf den Löwen und erzeugt weder eine fiktive Löwenposition noch ein zusätzliches Wissen über die Welt.
- Wiederholt beobachtete ruhige Situationen senken die geschätzte Gefahr und bilden ein subjektives Sicherheitsmodell. Die Stichproben sind zeitlich begrenzt; ein sicherer Schritt ist kein Beweis dauerhafter Sicherheit. Die Anwesenheit eines wahrgenommenen Begleiters kann sich nach hinreichend eigenen Beobachtungen günstig oder ungünstig auf das Sicherheitsgefühl auswirken. Erleichterung bezeichnet den beobachteten Rückgang des modellierten Angstwerts. Anfangs ist kein spezifisches Sicherheitswissen vorgegeben.
- Eine begrenzte Abwägung simuliert einen gemeinsamen 24-Schritte-Horizont für Warten ohne Ressourcensuche, einen bekannten Bedürfnisweg oder den Wechsel an einen empirisch ruhigeren Ort. Erlernte Bedürfnisraten, tatsächlich beobachtete Bedürfnisentlastung, die gemessene Verletzungs-/Gesundheitsrückmeldung, geschätzte Wegexposition und Aufwand gehen in die Kosten ein. Nicht ausgeführte Optionen sind Prognosen und liefern keine künstlichen Erfahrungsdaten. Bei akuter Gefahr greift unverändert die vorhandene Schutzreaktion; hohe Bedürfnisse schränken das vorsorgliche Warten ein. Die Gesundheitskosten sind heuristische Modellwerte, keine kalibrierten Wahrscheinlichkeiten.
- Die bereits in früheren Versionen vorhandenen Aktionen Sammeln und Ablegen können als mehrstufige Nahrungstransportfolge verknüpft werden, wenn die Wirkungen gelernt wurden und eigene Ernährungsbeobachtungen, die Bedürfnisprognose und die bewerteten Wege für einen Nutzen sprechen. Die Person wählt aus bekannten erreichbaren Orten und nicht nach einem fest vorgegebenen Schutzraumziel. Kein neuer Vorratstrieb, keine zusätzliche Nahrung, keine garantierte erfolgreiche Handlung. Ein Transfer kann abgebrochen werden; die neue Kette zählt eine Ablage als bestätigt, wenn ein Anstieg der wahrgenommenen losen Nahrungsportionen nach dem Ablegen die erwartete Folge stützt. Die bestehenden Community-Zähler erfassen auch sonstige tatsächliche Ablagen, einschließlich auf dem Tisch.
- Die Modell- und Beobachtungsdateien führen unter `affect` erwartete und akute Angst, gelerntes Sicherheitsgefühl und Erleichterung zum letzten wachen Wahrnehmungszeitpunkt, Stichproben und die letzte Alternativenabwägung samt unmittelbar darauf beobachtetem Resultat einer tatsächlich ausgewählten Aktion. Der Betrachter zeigt die drei neuen Werte im Personenstatus. Die Architektur modelliert affektähnliche Variablen und begrenzte Prognosen, keine nachgewiesenen Gefühle, autonome freie Fantasie oder allgemeine Intelligenz.

Die drei V29-Benutzer-Seeds wurden mit V30 kopflos wiederholt (288 Schritte pro simuliertem Tag).

| Master-Seed | V29 Lebensschritte Adam / Eva | V30 Lebensschritte Adam / Eva | V30 abgelegte Nahrung im Schutzraum | V30 maximaler Wasservorrat im Raum |
|---|---:|---:|---:|---:|
| 4348154927920183942 | 2936 / 2052 | 2986 / 2233 | 4 | 0 ml |
| 12853729618954454245 | 1611 / 3593 | 2978 / 1741 | 1 | 1963 ml |
| 17324125606478534158 | 2096 / 3707 | 1976 / 2605 | 2 | 499 ml |

In allen drei Versuchen blieben Nahrung und Wasser bilanziert, der Tisch regenerierte null Portionen. Die Community-Zähler zeigen sieben Ablagen von Nahrungsportionen im Schutzraum (V29 null); zwei Portionen wurden zusätzlich als abgeschlossene neue Nahrungstransportketten von Adam in Lauf 1 bestätigt. Die Zähler bezeichnen Handlungen und nicht den am Ende vorhandenen Bestand. 1345 wache Personen-Schritte mit modellierter Erwartungsangst ab 0,20 ohne aktuellen erkannten Bedrohungskontakt und 613 Alternativenvergleiche wurden protokolliert. Alle sechs Personen starben weiterhin, drei überlebten länger und drei kürzer als in den V29-Berichten. Die durchschnittliche Überlebenszeit sank von 9,26 auf 8,40 Tage. Wasser wurde im ersten Lauf nicht im Schutzraum eingelagert. Die andere Tischregeneration verändert zudem die Bedingungen; die Auswirkungen des Angstmodells sind damit nicht isoliert gemessen. Keine Parameter wurden anhand eines gewünschten Überlebensergebnisses nachträglich optimiert. Windows-3D-Darstellung am Zielsystem prüfen.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v30
```

### V29 – langfristige Gefahrenbewertung, zwei Ausgänge und gemeinsamer Start

Adam und Eva beginnen diesmal im geschützten Lagerraum, auf getrennten freien Zellen (3,3) und (3,4), ohne vorgegebenes Wissen über Nahrung, Wasser, Möbel oder den neuen Ausgang. Der 6 × 6 m große Raum erhält neben dem unveränderten 1,6 m breiten Ostausgang (3,2) ↔ (4,2) einen ebenso breiten Nordausgang (1,2) ↔ (1,1) an der gegenüberliegenden Seite des Raums. Das erste Bett wird um eine Zelle auf (1,3) versetzt; beide Betten, beide Stühle, der Tisch und alle vorhandenen Nahrungsvorräte bleiben erhalten. Die Öffnungen sind in der Bewegungsgeometrie, Sichtlinienprüfung und 3D-Wandgeometrie übereinstimmend umgesetzt. Menschen und Katze können beide benutzen; die bisherige Unzugänglichkeit des Raums für den Löwen und seine biologischen Parameter bleiben erhalten. Der Löwe berücksichtigt bei der Suche nach einem Durchgang nun auch den Nordausgang. Die bekannten Öffnungen werden pro Individuum aus eigenen Beobachtungen aufgebaut, nicht als zusätzlicher Karteneintrag vorgegeben.

- Das bestehende Selbstmodell wird um eine ortsgenaue Erinnerung an wahrgenommene Bedrohungen und beobachtete Verletzungszunahmen erweitert. Aktuelle Wahrnehmungen, wiederholte Begegnungen, zeitlich abklingende Gefahr, Abschirmung und erlernte Bewegungsfähigkeit beeinflussen die Kosten von Wegen. Der zweite Ausgang wird nicht als vorgegebene Fluchtlösung gewählt; bekannte Alternativen werden mit demselben Wegalgorithmus bewertet. Die Erinnerung bezeichnet eine Risikoschätzung, keine Gewissheit über den derzeitigen Aufenthaltsort des Löwen.
- Die neue Vorratsplanung verbindet erlernte Trinkwirkung, Befüllen und Ablegen eines Gefäßes mit erwarteter Bedürfnisentwicklung, verfügbaren bekannten Gefäßen, einem erreichbaren Wasserplatz und wahrgenommener bzw. erlernter Deckung. Sie prüft den Aufwand des gesamten Hin- und Rückwegs. Eine begonnene Kette wird anhand der aktuellen Wahrnehmung weitergeführt, nach Verletzung/Gefahr oder dringenden Bedürfnissen unterbrochen und bei fehlendem Fortschritt verworfen. Ein bestätigtes Ablegen wird anhand der danach wahrgenommenen Gefäßmenge protokolliert. Das Sollvolumen ergibt sich aus der erlernten Trinkwirkung und dem geschätzten zukünftigen Bedarf; beobachtete Mitnutzung eines Platzes durch den Begleiter erhöht dessen Bedeutung. Das ist keine neue angeborene Transportfähigkeit: Die Aktionswirkungen müssen zuvor selbst erfahren oder beobachtet worden sein, die eigene Trinkwirkung gemessen werden.
- Nach beobachteten Gefahren kann die Bedürfnisprognose auch frühere Nahrungssuche oder Wasseraufnahme auslösen, bevor die Bedürfnisse akut werden. Vorhandene Nahrungs-, Schutz-, Alarm- und Beobachtungsmechanismen aus V28 bleiben bestehen. Die neue Funktion ist eine begrenzte, parametrische Planungsarchitektur, keine frei erfundenen mehrstufigen Ursachenmodelle oder nachgewiesene Kooperation.
- `contacts.strategy_trial` dokumentiert beide Türöffnungen, die Startpositionen, pro Individuum gezählte Durchgänge einschließlich Sprintpfaden und individuell beobachtete Eingänge. `individuals[].strategy` enthält Risikobeobachtungen, Trinkwirkung, aktive Vorratskette, bestätigte Ablagen, verworfene Ketten und letzte strategische Abwägung. Ein kumulativ abgelegtes Volumen ist nicht gleich einem Vorrat: tatsächlicher Bestand und Maximum im Schutzraum stehen weiterhin in `contacts.water_trial`.

Der zweite Ausgang reduziert das Risiko einer Blockade, kann eine gefährliche Lage oder den Tod aber nicht ausschließen. Die Vergleichsläufe benutzen dieselben Master-Seeds wie die drei gemeldeten V28-Läufe, jedoch verändern der Start im Schutzraum und die andere Geometrie ebenfalls die Ausgangssituation. Der Unterschied lässt sich folglich nicht allein der Lernarchitektur zuschreiben.

Kopflose Wiederholung der drei V28-Benutzer-Seeds (288 Schritte pro simuliertem Tag):

| Master-Seed | V28 Lebensschritte Adam / Eva | V29 Lebensschritte Adam / Eva | V29 Norddurchgänge Adam / Eva | Wasser im Schutzraum, maximal V28 → V29 |
|---|---:|---:|---:|---:|
| 13354323978860043159 | 2484 / 2562 | 2496 / 4057 | 14 / 44 | 500 → 982 ml |
| 14872335533514448715 | 2171 / 1264 | 3593 / 1944 | 8 / 0 | 0 → 884 ml |
| 16185800974490814837 | 2082 / 2109 | 1661 / 3225 | 3 / 8 | 0 → 499 ml |

Die Nahrung und das Wasser blieben in allen drei Läufen bilanziert. Alle sechs Personen starben, der Wasserbestand im Schutzraum am jeweiligen Ende war wieder null. Neun neue Vorratsketten wurden über die beobachtete Gefäßposition und tatsächliche Wassermenge als abgeschlossen bestätigt (4 / 3 / 2 in den drei Läufen). Die Summe der Ablagen darf nicht als dauerhaft vorhandene Wassermenge gelesen werden. Auch hochriskante Wege wurden noch gewählt; die neue Risikobewertung garantiert keine erfolgreiche Entscheidung. In den gezielten Geometrie- und Lerntests wurden Bewegungen an beiden Öffnungen, die weiterhin undurchlässigen Wandflächen, die alternative Route bei erlernter Gefahr, individuelle Teilmodelle, ein tatsächlich bestätigter Vorratsabschluss und eingefrorene Auswertung geprüft. Die 3D-Darstellung unter Windows ist am Zielsystem zu prüfen.


```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v29
```

### V28 – individuelles Selbstmodell und überprüfbare Erwartungen

Adam und Eva besitzen jeweils ein eigenes, aus Handlungen und wahrgenommenen Rückmeldungen aufgebautes Modell ihres Körpers und seiner Handlungsmöglichkeiten. Es enthält keine vorausgesetzte Selbsterkenntnis im philosophischen Sinn und keine fremden Körperzustände aus dem Simulator. Nur der letzte eigene nicht erzwungene Handlungsschritt und die wahrnehmbare Anwesenheit des Partners werden in der Selbstbeschreibung festgehalten. Unwillkürliche Fluchtschritte und erzwungene Schlafschritte werden nicht als eigene Entscheidungen bewertet.

- Vorhersagen für wiederkehrende beobachtbare Handlungskontexte werden mit den folgenden Rückmeldungen verglichen. Das Modell speichert beobachtete Änderungen, ausbleibende Änderungen, vorzeichenbehaftete Änderungen von Hunger, Durst, Müdigkeit, Energie und Gesundheit, Stichprobenumfang, Streuung und bisherige Vorhersagefehler. Verletzungen während eines Schritts und reflexartige Bewegungen werden vom neuen Wirkungsmodell getrennt; die bisherigen Lernverfahren bleiben erhalten.
- Unterschiede zwischen vergleichbaren Beobachtungskontexten werden als **Hypothesen über Zusammenhänge**, nicht als bewiesene Ursachen protokolliert. Eine geringe oder fehlende Stichprobe ist kein Wissen. Wiederholte ergebnislose freiwillige Experimente können bei niedriger Bedürfnisdringlichkeit durch weniger gut untersuchte Alternativen ersetzt werden. Ess-, Trink-, Abwehr- und Fluchtentscheidungen werden dadurch nicht unterdrückt.
- Wenn ein Individuum bereits Ruhe beabsichtigt, kann es bekannte Erholungsorte vergleichen. Beobachtete Energieerholung, Unsicherheit der Schätzung, Weglänge, eigene Bewegungserfahrung, erwartete Bedürfnisse, Gefahr und wahrnehmbare Möbelbelegung beeinflussen die Bewertung. Bei fehlender Schlafbeobachtung dient die erlernte wache Erholung als vorläufige Näherung. Ein Bett hat keinen fest zugewiesenen Entscheidungsvorrang; auch der Boden kann im Vergleich sinnvoller sein. Die bestehende Schlafphysiologie bleibt unverändert. Zielwerte und Bewertungskosten sind vereinfachte Modellparameter, keine erlernten Naturgesetze.
- Wasserziele werden ausschließlich aus den tatsächlich erinnerten zugänglichen Uferzellen gebildet. Keine künstliche Erweiterung auf benachbarte Zellen durch Hauswände. Ein gemerkter, derzeit nicht sichtbarer Uferplatz bleibt ein mögliches Ziel, sofern ein bekannter Weg dorthin besteht.
- `individuals[].reflection` im Beobachtungs- und Abschlussbericht enthält Selbstzustand (letzte auswertbare Handlung), Vorhersageprüfung, Stichproben, Kontext-Hypothesen, Erholungserfahrungen und letzte explizite Abwägung; die Modell-Dateien enthalten zusätzlich die einzelnen Kontext-Handlungs-Lernwerte. Modell und Versuchsauswertung bleiben getrennt. V27 ist weiterhin über die ältere interne Versuchsversion reproduzierbar.

Dies ist ein voll berechenbares, begrenztes Selbstmodell mit vorläufigen Wirkungsannahmen. Es stellt keinen Nachweis von Bewusstsein, menschlichem Verstehen oder allgemeinem kausalem Schlussfolgern dar. Die neuen Auswahlregeln sind bewusst sparsam gehalten; längeres Überleben oder eine bestimmte Nutzung des Betts wird nicht erzwungen.

Kopflose Wiederholung der drei gemeldeten Master-Seeds mit unveränderter Welt und identischen Ausgangs-Zufallsströmen (288 Schritte je simuliertem Tag; V27 erster Lauf vom Beobachter abgebrochen, Adam noch am Leben):

| Master-Seed | V27 Lebensschritte Adam / Eva | V28 Lebensschritte Adam / Eva |
|---|---:|---:|
| 1701272563944029751 | mindestens 9315 / 2042 | 1753 / 2813 |
| 99865821908440081 | 1780 / 1709 | 3346 / 2066 |
| 15731774374361644472 | 2105 / 2139 | 2092 / 2491 |

Alle V28-Läufe endeten mit dem Tod beider Personen. Die ersten Vergleichsexperimente zeigen keine allgemeine Verbesserung der Überlebenschance; Adam überlebte in Lauf 1 deutlich kürzer und in Lauf 2 länger. In drei V28-Läufen wurden sechs Bett- und sieben Stuhl-Schlafstarts sowie 51 Boden-Schlafstarts protokolliert. Die Lernfunktion wird zusätzlich in gezielten Tests geprüft, einschließlich des umgekehrten Falls, in dem der beobachtete Boden die bessere Erholungswahl ist. Die wiederholten freiwilligen Experimente wurden im Funktionstest nachweislich neu bewertet, aber nicht in diesen drei freien Läufen beobachtet. 3D unter Windows ist am Zielsystem zu prüfen.


```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v28
```

### V27 – größerer Schutzraum näher am See, Nahrung auf dem Tisch

Der Schutzraum umfasst nun 3 × 3 statt 2 × 2 Rasterzellen, also 6 × 6 m (36 m²) statt 4 × 4 m (16 m²). Er liegt in den Zellen x=1..3, y=2..4; der Abstand seines Mittelpunktes zur Mitte der unveränderten Wasserfläche sinkt von 11,31 auf 5,83 m (48,46 %). Der Eingang (3,2) ↔ (4,2) bleibt 1,6 m breit, frei von Möbeln; von außen liegt eine Uferzelle einen Rasterschritt entfernt. Eine durch die neue Wand abgeschirmte alte Uferzelle ist kein zugänglicher Trinkplatz mehr. Alle Raumwände, Sichtlinien, Tierbarrieren, Versteck- und Schutzprüfungen, Abstände und Statusanzeigen beziehen sich auf dieselbe neue Geometrie. Die anderen älteren Experimentversionen behalten ihren bisherigen Raum.

- Zwei Betten an der Westseite, zwei gegenüberliegende Stühle und ein zentraler Tisch zwischen den Stühlen. Im 3D-Modell sind die Stühle jeweils an die Tischkante gerückt.
- Die vier bereits vorhandenen Startportionen im Schutzraum liegen als einziges gemeinsames Vorratsobjekt tatsächlich auf der 0,74 m hohen Tischfläche. Kein zusätzlicher Vorrat am Boden und keine Verdopplung. Der sichtbare Vorrat schrumpft beim Essen.
- Beide können mit der vorhandenen Esshandlung gleichzeitig an unterschiedlichen Stühlen vom Tisch essen; die Sitzpose bleibt beim Essen erhalten. Auch im Stehen können sie gesammelte Nahrung und andere geeignete Gegenstände auf dem Tisch ablegen und vorhandene Nahrung erreichen. Die Agenten erhalten keine Lernanweisung und keine vorgegebene Auswahlbewegung.
- Die künstliche Sieben-Tage-Auffüllung des Versuchs bleibt erhalten: Der ursprünglich definierte Vorrat auf dem Tisch wird auf vier Portionen ergänzt, abgelegte zusätzliche Nahrung bleibt unverändert. Die übrigen natürlichen Futterstellen bleiben im selben Regenerationszyklus. Nahrung und Wasser werden weiterhin bilanziert.
- Das Modell ist rasterbasiert; es stellt keine kontinuierliche Möbel-/Körperkollision oder Handbewegung beim Essen dar. Die V26.1-Durchgangskorrektur und die Prozessentkopplung des Berichts bleiben erhalten.
- `contacts.home_trial` dokumentiert Raumabmessungen, Distanz, Tischbestand und tatsächliche Tischhandlungen, `contacts.food_regrowth.table_source` die getrennte Auffüllung des definierten Startvorrats. Die Modellauswertung verwendet ebenfalls V27. Die vollständige kopflose Wiederholung des gemeldeten Master-Seeds 984118231024067230 ergab 3560 / 3513 Lebens-Ticks (Adam / Eva), acht sitzend verzehrte Tischportionen für Adam und keine Tischmahlzeit für Eva. Die gemeinsame Nahrung und das Wasser blieben bilanziert. Keine zusätzlichen Ablagen wurden in diesem freien Lauf beobachtet; im Funktionstest ist das Einlagern geprüft. Die 3D-Ausgabe in Windows ist weiterhin am Zielrechner zu prüfen.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v27
```

### V26.1 – gemeinsame Zellen und Durchgänge

Eine Rasterzelle ist 2 × 2 m groß und kein einzelner Körperplatz. Adam und Eva können dieselbe Zelle betreten, sich dort nah wahrnehmen, die Plätze tauschen und an einer ruhenden oder verstorbenen Person vorbeigehen, auch bei einer schnellen Flucht. Ein besetztes Bett oder ein besetzter Stuhl bietet nur einer Person den entsprechenden Erholungsbonus; die andere kann daneben am Boden ruhen. Felsen, Wasserflächen und die Schutzraumwände bleiben wie bisher Hindernisse. Der Eingang ist in V26.1 auch optisch und für die Sichtlinien auf 1,6 m verbreitert. Separate seitliche Figurenpositionen stellen das Vorbeigehen dar; dies ist keine kontinuierliche Körper-Kollisionssimulation. Die frühere 3D-Prozessentkopplung bleibt erhalten.

`contacts.passage_trial` zählt gemeinsam belegte Zellen und Türzellen, direkte Platzwechsel, Türwechsel und das Betreten der Ausgangszelle des Partners oder einer verstorbenen Person. Die Zähler beziehen sich auf die Zustände vor und nach Simulationsschritten. `simulation_revision` unterscheidet V26.1 vom ursprünglichen V26, während die Experimentnummer und das Berichtsschema unverändert bleiben. Historische Versionen bis V25 behalten ihre ursprüngliche Bewegungsregel. Zwei vollständige kopflose Wiederholungen der V26-Benutzerstarts bestätigten 371 bzw. 37 gemeinsame Zell-Ticks, 7 bzw. 2 direkte Platzwechsel und im ersten Lauf 48 gemeinsam belegte Tür-Ticks einschließlich eines direkten Türwechsels (Master-Seeds 1296347809413460467 und 14521718395413936209). Das belegt die neue Durchgangsfunktion, nicht generell höhere Überlebenschancen.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v26-1
```

### V26 – Gemeinsamer Wohnraum und natürliche Materialexperimente

Die vier bisherigen begehbaren Zellen des 4 × 4 m geschützten Raums bleiben erhalten. Darin stehen jetzt zwei Betten, zwei Stühle und ein gemeinsamer Tisch. Die Möbel sind vom Beobachter bewusst vorbereitete Versuchsausstattung, keine Erfindungen der Individuen. Beide Menschen können gleichzeitig auf unterschiedlichen Möbeln ruhen; keine Zuordnung nach Geschlecht. Die vorhandenen Regenerationsraten, Tierregeln, Nahrungsmengen, Wasserquelle und Sieben-Tage-Regeneration bleiben unverändert.

- Der Tisch ist ein festes Objekt mit 0,74 m hohem Ablagebereich und im Rastermodell Platz für höchstens sechs geeignete Gegenstände. Er ist von beiden Stuhlzellen erreichbar. Ein lokal ausgewählter Tisch kann beim bestehenden Ablegen als Auflage dienen; auch vom anderen Sitzplatz lassen sich abgelegte Nahrung und Gefäße wieder aufnehmen oder nutzen. Lose Nahrungsportionen werden dabei als echte Objekte auf dem Tisch bilanziert. Zu lange Gegenstände werden weiterhin am Boden abgelegt. Das räumliche Raster bildet die Tischfläche vereinfacht ab; es gibt keine frei aufgelöste Möbelkollision. Die Agenten erhalten keine Instruktion, Tisch, Stuhl oder Bett zu benutzen.
- Vorhandene tragbare Steine und Äste erhalten sichtbare Größen-, Form- und Zustandsmerkmale. Sechs weitere natürliche längere Äste liegen an freien Waldrandzellen. Die Materialparameter sind idealisierte Versuchsannahmen. Masse, Querschnitt und Verschleiß beeinflussen die Bruchschwelle; Länge und Zustand beeinflussen modellhaft die bereits vorhandene Gegenwehr. Bei hinreichender mechanischer Beanspruchung ändern sich Materialzustand und bei geeigneten Ästen Länge und Endform; beim Bruch bleiben Gesamtmasse und summierte Astlänge erhalten. Die Q-Lernmodelle können die sichtbaren Größen- und Formkategorien unterscheiden und aus ihren eigenen Handlungen lernen.
- Es gibt keine fertigen Speere, Baupläne oder vorgegebenen Herstellungshandlungen, keine garantierte wirksame Gegenwehr. Diese Version simuliert Bruch, Verschleiß und Ablage, noch keine durchgehend aufgelöste Kontaktmechanik, freie Formbearbeitung oder dauerhafte Verbindung mehrerer Teile. Die Lernbasis aus V25 bleibt bestehen. Ältere Läufe können weiterhin mit `BenchmarkPair(version=25)` wiederholt werden. Die V25.1-Prozessentkopplung des Viewers bleibt erhalten.
- In der Beobachtung stehen `contacts.comfort_trial`, alle vorhandenen Möbel-IDs, abgelegte Objekte und die Materialmassenbilanz sowie die tatsächlichen Materialveränderungen und Ablage-/Aufnahmeversuche. Die getrennte Referenzauswertung benutzt ebenfalls V26.

Zwei vollständige Wiederholungen früherer V25.1-Startwerte ohne 3D-Ausgabe (Ticks je Person):

| Master-Seed | V25 Adam / Eva | V26 Adam / Eva |
|---|---:|---:|
| 2439881665662006889 | 1941 / 2363 | 1626 / 3245 |
| 10130594950021429613 | 1668 / 2214 | 1666 / 3426 |

Eva nutzte in beiden Läufen einen Stuhl zum Schlafen; in einem Lauf auch ein Bett. Alle Individuen starben weiterhin, in diesen beiden Läufen ohne Hunger- oder Durstschäden. Die Material-, Nahrungs- und Wasserbilanzen sind erhalten. Insgesamt entstanden sieben Astfragmente; eine Tischablage wurde in den freien Läufen noch nicht beobachtet. Die kontrollierten Funktionstests prüfen die tatsächliche Nutzung beider Schlafplätze und die Ablage und Entnahme über beide Sitzplätze getrennt. Aus zwei Durchläufen folgt keine allgemeine Verbesserung der Überlebenswahrscheinlichkeit.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v26
```

### V25.1 – 3D-Start und F-Taste von der Referenzauswertung entkoppelt

Diese Korrektur betrifft ausschließlich den 3D-Beobachter und die Berichtsausgabe. Die wissenschaftliche Experimentversion bleibt V25; Seed-Ableitung, KI, Tierverhalten, Heilung und physische Regeln sind unverändert. V25 hatte trotz Hintergrund-Thread an zwei Stellen weiter auf die Auswertung gewartet. Die Meldung „Keine Rückmeldung“ unter Windows wurde dadurch laut Benutzertest länger statt kürzer.

- Die gemeinsame Testwelt und ihre vollständige 3D-Geometrie werden vor dem Öffnen des Fensters vorbereitet. Die Konsole zeigt die Dauer für Geometrieaufbau und Fenstererstellung getrennt an; die tatsächliche 3D-Treibereinrichtung kann weiterhin Zeit benötigen. Nach der kurzen Aufwärmphase beginnt die Simulation ohne Referenzauswertung.
- Sobald die 180 Mess-Ticks abgeschlossen sind (oder der Beobachter die Messung mit Space beendet), ist F wie bisher für die Geschwindigkeitsstufen verfügbar, jetzt aber ohne Warten auf Vergleichsläufe. Die gemeinsame Simulation kann weiterlaufen. Bei einer manuellen Pause bleibt sie selbstverständlich angehalten.
- Der Messstand wird als unabhängige Kopie gesichert. Ein separater, nach Möglichkeit niedriger priorisierter Python-Prozess berechnet mit unveränderten zwölf unabhängigen Referenz- und zwölf Modellprüfläufen den vollständigen Bericht. Er hat keinen Zugriff auf die laufende 3D-Welt. Die gesetzte Geschwindigkeitsstufe wirkt nur auf deren Anzeige und Tick-Timing. Währenddessen zeigt der Status „report pending“, bei einem Fehler „report failed (see console)“. Der Bericht wird als vollständige JSON-Datei atomar veröffentlicht.
- Statische Szenenobjekte werden nur bei einer Änderung des Welt-Ticks aktualisiert, Personenbewegungen weiterhin pro Frame interpoliert. Die Zahl der vorgehaltenen Animationsposen und die visuelle Qualität bleiben unverändert.
- Beim Schließen wird die letzte Beobachtung wie bisher gespeichert und das Fenster zerstört. Falls der Bericht noch läuft, erscheint eine Konsolenmeldung; die Auswertung wird außerhalb des geschlossenen Fensters beendet. Die Dauer der Vergleichsläufe selbst wird nicht künstlich durch weniger Tests gekürzt.
- `observation.json` enthält unter `viewer` die Revision 25.1, die Geometrie- und Fenstervorbereitungszeit, den längsten Simulationsschritt und den Berichtszustand beim Schließen. `report.json` enthält den Zustand zum Messende, während `observation.json` den letzten Live-Zustand beschreibt. Der separate Prozess und diese Trennung sind automatisiert geprüft; die reale Windows-Fensterreaktion muss auf dem Zielrechner geprüft werden.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v25-1
```

### V25 – Gegenwehr, körperliche Erholung und reaktionsfähiger Beobachter

Adam und Eva bleiben zwei unabhängig lernende Individuen in einer gemeinsamen 60 × 60 m großen Umgebung. Die Weltgeometrie, Ressourcen, Sieben-Tage-Regeneration und zentralen Bedürfnisse bleiben erhalten. V24 ist weiter über `BenchmarkPair(version=24)` verfügbar.

- Natürliche Erholung nach Verletzungen: 2 Prozentpunkte Gesundheit und Verletzungsabbau pro simulierter Stunde im Wachzustand, 5 Prozentpunkte im Schlaf (ein Tick entspricht fünf Minuten). Die Werte sind bewusst beschleunigte Versuchsparameter, keine realistischen medizinischen Heilungszeiten. Erholung findet nicht während eines Angriffs, direkter Gegenwehr oder eines Sprints statt und setzt Hunger und Durst unter 65 % voraus. Gesundheit bleibt bei maximal 100 %, Verletzungen sinken nicht unter null; Tote werden nicht wiederbelebt. Die Summen `health_recovered` und `injury_recovered` erfassen die kumulierte Erholung und können durch wiederholte Verletzung und Erholung mehr als 100 % betragen.
- Die bisherige Flucht bleibt erhalten. Bei tatsächlich wahrgenommener unmittelbarer Gefahr können die Agenten freiwillig ihre Abwehrhaltung wählen; sie vergleichen eigene Erfahrungen mit Flucht und Gegenwehr. Ohne tatsächlichen Kontakt gibt es keinen erfolgreichen Gegenangriff. Energie, Verletzung, Eigenschaften eines gehaltenen Gegenstands und die gleichzeitige Abwehr eines erreichbaren zweiten Individuums beeinflussen das Ergebnis. Die Gegenwehr kann scheitern, das Tier kann Schaden erleiden und zurückweichen. Es gibt keinen garantierten Sieg, keine vorgegebene Waffenherstellung und keine versteckten Kenntnisse über die Position des Tieres.
- Mehrere frei auf dem Boden liegende, tragbare nicht essbare Gegenstände können die Fortbewegung von Mensch und Tier modellhaft verzögern. Nur tatsächlich sichtbare Bewegungshemmnisse werden als beobachtete Erfahrung erfasst. Nach Beobachtung eines Hemmnisses kann ein Individuum selbst eine weitere Ablage an diesem Ort ausprobieren. Dies ist eine Grundlage für das Entdecken von Hindernissen, noch keine vollständige Simulation von Fallenbau. Es sind keine Fangrezepte hinterlegt. Wahrscheinlichkeiten, Bewegungswiderstand und die Abwehrwirkung sind Modellannahmen und nicht zoologisch kalibriert.
- In der ursprünglichen V25 (vor der obigen V25.1-Korrektur) liefen die umfangreiche unabhängige Referenzauswertung beim Start und die Auswertung vor Freigabe von F in einem Hintergrund-Thread. Das Panda3D-Fenster und die Kamerasteuerung bleiben im Hauptthread. Während der Auswertung steht die gemeinsame Welt still; das Modell wird nicht parallel verändert. Nach Fertigstellung setzt sich der gleiche Versuch fort. Beim Schließen wird eine ausstehende Berechnung kooperativ abgebrochen, bevor die letzte Beobachtung gespeichert wird. `graphics.max_simulation_tick_ms` erfasst die längste Dauer eines gemessenen Simulationsschritts (ohne dessen Rendering). Ein Test auf realer Windows-Hardware bleibt erforderlich.
- In `observation.json` und `report.json` stehen die tatsächlichen Abwehrversuche und Erfolge, erholte Gesundheit und Verletzung, beobachtete Hindernisse sowie individuelle Taktikerfahrungen. Die Referenzauswertung verändert die persistenten Lernmodelle nicht.

Vergleich mit den drei zuletzt übermittelten V24-Beobachtungsdateien bei denselben Master-Seeds, ohne 3D-Ausgabe (ein Tag = 288 Ticks):

| Master-Seed | V24 Adam / Eva (Ticks) | V25 Adam / Eva (Ticks) |
|---|---:|---:|
| 955535527323156405 | 1322 / 2378 | 1311 / 2886 |
| 5072458263849297 | 1231 / 969 | 2126 / 1281 |
| 4522963487916878927 | 2114 / 2772 | 1630 / 2506 |

In V25 starben alle sechs Individuen; es gab keine Hunger- oder Durstschäden mehr, die Nahrungs- und Wasserbilanzen waren in allen drei Läufen erhalten. Der längste Lauf einer Person betrug 2886 Ticks bzw. 10,02 Tage. Nur ein tatsächlicher Gegenangriff (mit Gegenstand) wurde versucht, er scheiterte. Vier Löwenbewegungen wurden durch Bodenhindernisse verzögert; ein gezielt gebautes Hindernis wurde in diesen Läufen nicht nachgewiesen. Die Testläufe zeigen keine gesicherte Verbesserung der allgemeinen Überlebenswahrscheinlichkeit.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v25
```

### V24 – Bedürfnisbezogene Suche statt Wiederholung bekannter Handlungen

Die beiden V23-Beobachtungsberichte vom 29.12.2026 zeigen ein konkretes Entscheidungsproblem: Im Lauf mit Master-Seed 17042989133323433218 aßen beide Menschen keine einzige Portion, obwohl sie bereits mehrere Nahrungsorte wahrgenommen hatten. Beide unternahmen jeweils nur vier Essversuche, dagegen 96 bzw. 93 Trinkversuche. Die alte Auswahl konnte eine bereits bekannte Handlung für ein weniger akutes Bedürfnis gegenüber der unerlernten Lösung eines dringenden anderen Bedürfnisses bevorzugen.

- Dringender Hunger oder Durst (ab 60 % und 15 Prozentpunkten Abstand zu den konkurrierenden Bedürfnissen; ab 82 % auch bei gleichzeitig kritischem Hunger und Durst) erhält eine eigene Suchphase. Bei nahezu gleich dringenden Bedürfnissen wird die bisherige Priorität nicht sofort verworfen. Die Schwellen sind Modellannahmen, keine gemessenen menschlichen Grenzwerte. Akute Müdigkeit und wahrgenommene Bedrohung begrenzen die Suchphase; das vorhandene Schlaf- und Abwehrverhalten bleibt erhalten.
- Zuerst wird eigener oder bereits gelernter, passender Handlungserfolg gesucht, nicht bloß eine beliebige bereits erlernte Erleichterung. Unbekannte sichtbare oder erinnerte Reize werden nach Versuchen, Wegkosten und Erreichbarkeit getestet; unbekannte Reize erhalten keine vorgegebene Bedeutung. Die Ressourcensignale und die motorischen Grundhandlungen stammen aus der bestehenden Wahrnehmung. Ein Essversuch an Wasser oder einem ungeeigneten Gegenstand kann deshalb scheitern.
- Eine lokale Reiz-Handlungs-Kombination mit mehreren Versuchen wird in dieser Suchphase zugunsten anderer Möglichkeiten zurückgestellt. Muss der Agent seine Hand freimachen, kann er das Ablegen ausprobieren. Ein wahrgenommenes Ziel wird über mehrere Schritte bis zum Erreichen verfolgt, solange es weiterhin erreichbar ist und keine höher priorisierte Situation vorliegt. Wenn keine geeignete Hypothese bekannt ist, können selten besuchte, bereits wahrgenommene erreichbare Zellen aufgesucht werden. Stellt der Agent bei der Ankunft fest, dass ein erwarteter Ressourcensignal- oder Objekt-Reiz nicht tatsächlich erreichbar ist, wird genau diese Orts-Reiz-Hypothese für 24 Ticks (zwei simulierte Stunden) zurückgestellt. Eine erneute tatsächliche Wahrnehmung hebt die Zurückstellung früher auf. Dadurch sollen falsche Zielannahmen nicht sofort zu wiederholten Pendelbewegungen führen. Es gibt keine Kenntnis unsichtbarer Ressourcen.
- Pro Agent protokolliert `planning.need_search` die individuelle aktuelle Priorität, Reizversuche, zeitgleich beobachtete Bedürfnislinderung (keine eindeutige Objektkausalität bei mehreren gleichzeitigen Reizen) die Zahl besuchter Zellen und vorübergehend widerlegte Orts-Reiz-Hypothesen. `need_probe_attempts`, `need_probe_relief` und `need_target_continuations` trennen echte Konsumversuche von Wegentscheidungen. Die Lernmodelle, Körper und Startseeds bleiben unabhängig. Ältere V23-Läufe lassen sich weiterhin über `BenchmarkPair(version=23)` reproduzieren.
- Welt, Tierverhalten, Schutzgeometrie, Nahrungsmengen, Wasserphysik und Sieben-Tage-Regeneration bleiben unverändert. V24 gibt keine erfolgreiche Ernährung, Wasservorratshaltung oder Gefahrenvermeidung vor. Die separate Referenzauswertung verwendet eingefrorene Modellgewichte und eigene temporäre Sitzungen, in denen lokale Bedürfnisexperimente und Wahrnehmungslernen zulässig sind; das ursprüngliche Modell wird nicht verändert.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v24
..\.venv\Scripts\python.exe -m genesis --life-test --seed 16719033232750870552 --output output-v24
..\.venv\Scripts\python.exe -m genesis --life-test --seed 17042989133323433218 --output output-v24
```

Vergleich mit beiden V23-Beobachtungsberichten (gleicher Master-Seed, Lebensschritte je Person; ein Tick = fünf Minuten):

| Master-Seed | V23 Adam / Eva | V24 Adam / Eva | Gegessene Portionen V23 → V24 |
|---|---:|---:|---|
| 16719033232750870552 | 1666 / 796 | 1705 / 906 | 17 / 8 → 9 / 5 |
| 17042989133323433218 | 1213 / 1234 | 2024 / 3571 | 0 / 0 → 13 / 23 |

Im zweiten Vergleich traten in V24 keine kumulativen Hunger- oder Durstschäden mehr auf; beide starben an Löwenangriffen. Im ersten und zweiten Vergleich betrug der höchste gleichzeitig vorhandene Wasservorrat im Schutzraum 499 bzw. 500 ml (V23 jeweils 0 ml); am Ende waren es wieder 0 ml. Die Nahrungs- und Wasserbilanz war in beiden Läufen erhalten. Im zweiten Lauf regenerierten nach sieben Tagen 24 Portionen. Der feste Referenzlauf endete mit 3398/2219 Lebensschritten, 16/17 gegessenen Portionen und ebenfalls ohne Hunger- oder Durstschäden. Die Werte sagen noch nichts über die generelle Überlebenswahrscheinlichkeit aus.

### V23 – Lernen aus Handlungsfolgen, Fehlschlägen und beobachteten Erfolgen

Adam und Eva bleiben die einzigen beiden Menschen in derselben unveränderten V20-Testwelt. V23 erweitert V22 ausschließlich um individuelles, erfahrungsbasiertes Handlungslernen und dessen Protokollierung. Startwerte, Nahrung, Tierverhalten, Schutzgeometrie und Physik bleiben unverändert.

- Das persönliche Gedächtnis lernt lokale Zustandsübergänge aus der eigenen Wahrnehmung vor und nach einer tatsächlich ausgeführten Handlung: Handinhalt, gewähltes Objekt, sichtbare Ressourcen am Aufenthaltsort, Höhe und Oberfläche. Es speichert Versuche, Folgezustände und selbst erfahrene Hunger- oder Dursterleichterung. Unwillkürliche Reflexbewegungen, neue Verletzungen und unterbrochene Wahrnehmung sind keine normalen Handlungsexperimente.
- Drei erfolglose Versuche im gleichen Kontext bewirken eine zeitweilige Zurückstellung dieser Handlung (12 Ticks, entsprechend einer simulierten Stunde). Geänderte wahrgenommene Zustände können neue Versuche erlauben. Wiederholtes Aufnehmen und Ablegen desselben unveränderten Gegenstands am selben Ort ohne Nutzen führt nach zwei solchen Zyklen zur vorübergehenden Vermeidung genau dieser Objekt-Ort-Kombination. Die Wartezeit kann bei weiteren Wiederholungen bis auf 96 Ticks steigen. Transport an einen anderen Ort oder Änderungen des Gegenstands werden nicht als dieser Leerlauf gewertet.
- Aus beobachteten Übergängen können bis zu drei lokale Schritte verbunden werden. Nur erwartete Bedürfnislinderung begründet eine solche Handlungskette, nicht die bloße Bewegung eines Gegenstands. Jeder Folgeschritt wird anhand des tatsächlich wahrgenommenen Zwischenergebnisses erneut geprüft. Wiederholt widerlegte Ketten oder solche ohne die erwartete Bedürfnislinderung werden im jeweiligen Startkontext vorübergehend zurückgestellt. Der Agent kann es später oder unter anderen Umständen erneut versuchen.
- Beim Lernen am anderen Agenten werden nur physisch beobachtbare Handlungen mit sichtbaren Auswirkungen verarbeitet, wenn der Beobachter den Akteur vor und nach der Handlung detailliert sehen kann und wach ist. Der Beobachter erhält keinen Zugriff auf die Gedanken, Bedürfniswerte oder Lerngewichte des anderen. Sichtbar erfolgreiche Nahrungs- oder Wasseraufnahme zählt als schwache Hypothese: halbes Beobachtungsgewicht und eine angenommene, nicht gemessene Erleichterung von 0,15. Die eigene Erfahrung kann diese Hypothese bestätigen oder widerlegen. Die allgemeinere beobachtbare Situation (ohne privaten Fokus) ist mehrdeutig; ein Versuch kann deshalb scheitern.
- Bei stärkeren Verletzungen kann ein Agent aus einem bereits selbst erlernten Schutzort heraus einen riskanten Weg anhand seiner persönlichen Gehschätzung, bekannter Gefahren, erwartetem Nutzen und prognostizierten Bedürfnissen nochmals abwägen. Die qualitative Kosten-Nutzen-Bewertung ist kein physikalischer Risikowert. Bei akuten Bedürfnissen oder direkt wahrgenommener Bedrohung greift weiterhin die bisherige Überlebensplanung.
- Unter `planning.sequence_learning` stehen die getrennten persönlichen und beobachtbaren Übergangsmodelle, Fehlversuche, wiederholt widerlegte Ketten und reversible Zyklen. Die neuen Zähler erfassen auch tatsächlich erreichte Bedürfnislinderung, Fortsetzungen und verworfene Ketten. Die Summe aller Wasserablagen ist weiterhin ein Bruttotransportwert, kein zusätzlich erzeugter Vorrat. `contacts.water_trial.shelter_ml` und `peak_shelter_ml` geben den tatsächlich vorhandenen bzw. höchsten gemessenen Wasservorrat im Schutzraum an.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v23
..\.venv\Scripts\python.exe -m genesis --life-test --seed 4291988004084191932 --output output-v23
..\.venv\Scripts\python.exe -m genesis --life-test --seed 6629643109680656535 --output output-v23
```

Vergleich mit unveränderten Start-Seeds, jeweils Lebensschritte (5 simulierte Minuten):

| Startwerte | V22 Adam / Eva | V23 Adam / Eva |
|---|---:|---:|
| Feste Referenz | 1822 / 1228 | 1205 / 2559 |
| Master 4291988004084191932 | 1755 / 2066 | 2061 / 2923 |
| Master 6629643109680656535 | 3335 / 2073 | 2125 / 1716 |

In allen drei V23-Läufen starben beide Menschen; Nahrung und Wasser blieben bilanziert. Adam aus dem ersten Master-Lauf aß 13 Portionen statt 0 und hatte 44 statt 94 erfolglose Objekt-Essversuche. Eva plante sechs mehrstufige Ketten; fünf erwartete Zwischenzustände wurden widerlegt, eine Kette wurde fortgesetzt. Die unterschiedlichen Überlebenszeiten zeigen keine statistisch belegte Verbesserung. In keinem dieser drei V23-Läufe wurde Wasser im Schutzraum bevorratet. Die V22-Master-Werte stammen aus den jeweiligen lokalen Beobachtungsberichten.

### V22 – Gelernte Gefahrenvorhersage und eigene Bewegungsfähigkeit

Es leben weiterhin genau zwei unabhängige Agenten, Adam und Eva, im unveränderten V20-Waldszenario. Die V21-Start-Seeds und getrennten Laufordner bleiben erhalten; mit einem alten Master-Seed beginnt dieselbe Welt erneut, aber der neue Lernalgorithmus kann einen anderen Verlauf erzeugen.

- Gefahrenerfahrungen werden individuell in Regionen von 3 × 3 Rasterzellen gespeichert. Eine anhaltende Begegnung wird nicht in jedem Tick als neuer Vorfall gezählt. Zeitliche Muster werden erst nach voneinander getrennten Begegnungen in derselben Vierstundenphase an mindestens zwei simulierten Tagen berücksichtigt. Fehlende Beobachtungen gelten nicht als Sicherheit. Der Risikowert ist ein qualitativer Planungswert, keine kalibrierte Wahrscheinlichkeit.
- Nur direkt aufeinanderfolgende Sichtbeobachtungen werden als beobachtete Bewegungen zwischen Regionen gewertet. Wiederholte Übergänge erhöhen kurzfristig die Vorsicht in der betreffenden Region; daraus entsteht keine Kenntnis des aktuellen, verdeckten Tierstandorts. Das Tier erhält keinen neuen Tagesablauf.
- Die eigene Bewegungsfähigkeit wird aus erfolgreichen Schritten und verletzungsbedingt verzögerten Bewegungsversuchen in vier Verletzungsklassen geschätzt. Bekannte Wände, Kollisionen und Reflexbewegungen werden nicht als verlangsamte Schritte behandelt. Ohne eigene Stichprobe startet jede Klasse mit der neutralen Annahme eines Schrittes pro Tick. Die physische Bewegung selbst bleibt unverändert.
- Gelernte Gefahren erhöhen die Kosten bekannter Wege, berücksichtigt wird die geschätzte Ankunftszeit pro Wegschritt. Bei Spielraum für Vorsicht können die Agenten sich umsehen oder einen bereits selbst erlernten Schutzort bevorzugen. Akute Bedürfnisse und unmittelbar wahrgenommene Bedrohung werden nicht durch diese zusätzliche Vorsicht verdrängt. Die Routensuche approximiert die zeitabhängigen Kosten; sie ist keine vollständige zeitexpandierte Suche.
- `observation.json` und Modellberichte enthalten pro Agent unter `planning.anticipation` die Begegnungen, Zeitassoziationen samt Beobachtungstagen, beobachtete Übergänge und Bewegungsschätzungen. Diese Daten werden nicht zwischen Adam und Eva geteilt. Das Überleben ist nicht garantiert; die Änderung dient der überprüfbaren Entwicklung eigener Erfahrungen.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v22
..\.venv\Scripts\python.exe -m genesis --life-test --reference --output output-v22
..\.venv\Scripts\python.exe -m genesis --life-test --seed 4339729739956013284 --output output-v22
```

Vergleich ohne 3D-Rendering (Lebensschritte, je 5 simulierte Minuten; beide Personen starben in jedem Lauf):

| Startwerte | V21 Adam / Eva | V22 Adam / Eva |
|---|---:|---:|
| Feste Referenz | 1342 / 1799 | 1822 / 1228 |
| Master 4339729739956013284 | 1841 / 1322 | 1988 / 1326 |
| Master 16950166116984333840 | 2288 / 1803 | 2107 / 2605 |

Nahrungs- und Wasserbilanz blieben in allen drei V22-Läufen erhalten. Erlernte Zeitassoziationen nach mindestens zwei Tagen: Referenz Adam 2, Eva 0; erster Master Adam 2, Eva 0; zweiter Master Adam 1, Eva 2. Die letzten beiden Zahlenpaare aus V21 stammen aus den jeweiligen lokalen Beobachtungsberichten. Die Ergebnisse sind kein statistischer Beleg für bessere Überlebenschancen.

### Reproduzierbare Referenz und unabhängige Entwicklungsläufe (V21)

V21 ändert die Start- und Protokollierungsmethode, nicht den Lernalgorithmus, die Körpermodelle, die Tierregeln oder Naturgesetze von V20. Der normale Programmstart `--life-test` erzeugt einen neuen aus dem Betriebssystem bezogenen 64-Bit-Master-Seed. Aus diesem werden über voneinander getrennte SHA-256-Ableitungen die Welt-, Adam- und Eva-Seeds bestimmt. Damit variieren die konkrete Anordnung der Welt innerhalb des gleichen 60 × 60 m Waldszenarios sowie beide Entscheidungsfolgen. Die Anzahl und Arten der Ressourcen bleiben gleich. Die beiden Agenten erhalten nach wie vor getrennte Lernmodelle und beginnen einen neuen Versuch ohne Wissen aus früheren Läufen; dies ist keine Fortsetzung eines gespeicherten Weltzustands.

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --output output-v21
..\.venv\Scripts\python.exe -m genesis --life-test --reference --output output-v21
..\.venv\Scripts\python.exe -m genesis --life-test --seed 20261229 --output output-v21
```

Der erste Aufruf startet einen neuen Entwicklungslauf. `--reference` bewahrt exakt die ursprünglichen festen Seeds (Welt 10000, Adam 1729, Eva 2718). `--seed` reproduziert einen vorherigen Entwicklungslauf mit dessen Master-Seed. Der dritte Aufruf verwendet einen Beispiel-Seed. Die Optionen gelten ebenso für `--no-open` (Headless-Leistungsmessung). `--seed` und `--reference` schließen sich gegenseitig aus. Bei identischem Code, Python-Verhalten, Physikprofil und gleicher Anzahl simulierter Schritte können die Weltzustände und Lernmodelle wiederholt werden; CPU- und Bildratenwerte sind davon unabhängig. Die eingefrorenen Referenz-Auswertungen während des Benchmarks behalten dieselben Vergleichs-Seeds.

Jeder Aufruf erzeugt ein eigenes Verzeichnis unter `output-v21/life-test/3d/` bzw. `output-v21/life-test/headless/`. UTC-Zeit und eindeutiger Zusatz verhindern Überschreiben, auch bei erneutem Start desselben Seeds. `latest-run.txt` nennt den zuletzt gestarteten Ordner des jeweiligen Modus. Noch vor der aufwendigen Vergleichsmessung wird der exakte Pfad in der Konsole ausgegeben und `run.json` mit Startwerten angelegt. `report.json` und das beim Schließen des 3D-Fensters erzeugte `observation.json` enthalten ebenfalls die Master- und Einzel-Seeds, den Laufmodus sowie das Wiederholungsargument. Die Seeds werden als Dezimalzeichenfolgen gespeichert, damit auch 64-Bit-Werte beim Lesen in anderen Programmen nicht gerundet werden. In der 3D-Anzeige ist der Modus erkennbar. Für bestehende programmatische Vergleichstests bleibt `BenchmarkPair()` deterministisch; neue Entwicklungsläufe erhalten ausdrücklich einen neuen Seed-Plan.

Validierung: 128 unterschiedliche abgeleitete Welt-Seeds wurden auf Baumzahl, Nahrungsbilanz und Wasservorrat geprüft. Der vollständige Referenzlauf reproduzierte 1.342 Lebensschritte für Adam und 1.799 für Eva, mit fünf bzw. sieben Löwenangriffen. Der Master-Seed 20261229 ergab 1.851/1.271 Lebensschritte für Adam/Eva; die Wiederholung hatte einen identischen SHA-256-Hash aus Kontaktbericht und Lernmodellen. Der Master-Seed 20261230 ergab dagegen 1.659/3.195 Lebensschritte. Alle vier Läufe endeten mit dem Tod beider Personen; in allen blieben Nahrung und Wasser bilanziert.

### Wald und zentrale Lichtung (V20)

Die Fläche von 60 × 60 m und das Raster von 2 × 2 m bleiben erhalten. Die baumfreie Lichtung umfasst 18 × 18 m. Im Wald ringsum stehen 72 kletterbare Bäume, darunter sechs Obstbäume am Waldrand. Die schmalen Baumstämme können Sichtlinien verdecken, blockieren aber nicht die gesamte 2-m-Zelle. Die ursprünglichen 54 Nahrungsportionen bleiben erhalten: sechs lose Futterstellen inklusive derjenigen im Schutzraum liegen auf der Lichtung; die zwölf Fruchtportionen verbleiben an den Obstbäumen. Der erste Fels steht auf der Lichtung, der zweite im Wald. Der Schutzraum mit Bett und Stuhl bleibt in der Lichtung. Natürlich nachwachsende Nahrung erneuert sich weiterhin alle sieben Tage; abgelegte Vorräte vermehren sich nicht automatisch.

Die einzelne Wasserstelle ist jetzt ein zusammenhängender Teich von 4 × 4 m mit vereinfachter mittlerer Tiefe von 0,5 m und anfänglich 8.000 l Wasser. Acht Uferzellen erlauben Trinken und Befüllen der Gefäße, ohne in den Teich zu laufen. Wasserentnahme und Rückgabe verwenden dasselbe endliche Reservoir; der Wasserstand wird noch nicht geometrisch abgesenkt, es gibt keine Schwimmphysik, Niederschläge oder modellierte Teichverdunstung. Die Uferorte werden wie bisher über die normale Sinneswahrnehmung gelernt. Weder Adam noch Eva erhalten eine vollständige Karte.

Der Löwe beginnt im Wald mit Hunger 0,25. Unterhalb der bisherigen Jagdschwelle 0,62 bleibt er bei seiner normalen Bewegung im Wald oder kehrt nach dem Trinken/Fressen zurück. Bei Hunger sucht er nach sichtbarer Beute oder bekannten Nahrungsmöglichkeiten; der Suchkurs zur Lichtung enthält keine heimlichen Zielkoordinaten der Menschen. Durst ist eine notwendige Ausnahme: Der Löwe darf dann zum einzigen Teich laufen (die örtliche Wasserstelle gehört zu seinem angenommenen Revierwissen). Die Katze kann in beiden Zonen frei umherstreifen, flieht bei Gefahr und kann bei Vertrauen weiterhin folgen. Die Schwellen, Patrouillen und Startwerte sind vereinfachte Modellparameter, keine verhaltensbiologischen Messwerte. Die 3D-Anzeige und der Bericht kennzeichnen Wald/Lichtung und Löwenverhalten. Im Bericht `forest_trial` sind Baum-, Teich- und Uferkoordinaten, Aufenthaltszeiten beider Tiere und Eintritte des Löwen nach Hunger/Durst getrennt erfasst (Stichproben an regulären Zeitschritten).

Vier vollständige Vergleichsläufe, unveränderte Lernalgorithmen:

| Seed | Schritte bis beide sterben V19 / V20 | Lebensschritte Adam / Eva V20 | Löwe im Wald | Nahrungserneuerungen |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 2076 / 1799 | 1342 / 1799 | 84,7 % | 0 |
| 10001 | 2177 / 2506 | 2421 / 2506 | 84,2 % | 1 |
| 10002 | 2323 / 2687 | 1721 / 2687 | 72,5 % | 1 |
| 10003 | 1786 / 3601 | 3601 / 2056 | 81,6 % | 1 |

Nahrung und Wasser sind in allen vier Läufen bilanziert. Alle registrierten Eintritte des Löwen in die Lichtung erfolgten bei Hunger (21) oder Durst (34), und die Katze bewegte sich in beiden Zonen. Sie starb in einem Lauf. Drei Welten liefen länger als V19, eine kürzer; alle acht Menschen starben weiterhin. Der längste Lauf erreichte den 13. Tag (12 Tage, 12 Stunden, 5 Minuten). Der Vergleich variiert gleichzeitig Waldgeometrie, Raubtierbewegung und Wasservorrat; er erlaubt deshalb keine isolierte Kausalaussage zum Einfluss einzelner Änderungen. V19 bleibt über `BenchmarkPair(version=19)` verfügbar. Die native Windows-3D-Darstellung muss noch auf dem Zielgerät geprüft werden.

### Vergrößertes Testgelände mit zusätzlichen Bäumen und zweitem Fels (V19)

Die begehbare Fläche wächst von 18 × 18 m (324 m²) auf 60 × 60 m (3.600 m²). Die Zellen bleiben 2 × 2 m groß (30 × 30 Zellen, Koordinaten −10 bis 19). Der ursprüngliche 9 × 9 Zellen große Ressourcenkern, die eine zentrale Wasserstelle (120 Liter), der Schutzraum, die Startpositionen der Menschen und Tiere, die ursprünglichen sechs Futterstellen, Bäume, Gegenstände und der erste Fels bleiben für jeden Seed erhalten. Im zusätzlichen Gelände stehen zwei weitere kletterbare Obstbäume mit jeweils zwei Fruchtportionen sowie ein zweiter unbeweglicher Fels. Insgesamt gibt es sechs Bäume, zwei große Felsen und beim Start 54 statt 50 Nahrungsportionen. Die ursprüngliche Nahrungserneuerung nach sieben Tagen gilt weiterhin ausschließlich für die sechs losen Futterstellen. Der zusätzliche Platz ist bewusst nicht mit künstlich vervielfachten Ressourcen gefüllt. Beide Felsen haben die bisherige physische Grundfläche und Höhe, können umlaufen werden und verdecken die Sicht. Die neu zugänglichen Außenwände des Schutzraums werden ebenfalls als Hindernisse berücksichtigt.

Der erste Entwurf mit gleichmäßig über die Gesamtfläche verteilten Ressourcen und weiter entfernt startendem Löwen führte in vier Testläufen zu keiner Begegnung mit dem Löwen, der jeweils an Bedarfsschäden starb. Die endgültige Version behält deshalb bewusst die V18-Startregion bei, statt gleichzeitig die Ausgangsbedingungen für alle Akteure umzustellen. Es werden weder sichere Wege noch neue Positionsinformationen an die KI gegeben. Das Lernen, der Stoffwechsel, die Wahrnehmungsreichweiten, die Verletzungs- und Fluchtregeln sowie der Lernalgorithmus entsprechen V18. Die zusätzlichen Bäume und vier Portionen sind eine vom Nutzer gewollte Änderung des Experiments; die Ergebnisse messen daher nicht ausschließlich den Einfluss der Fläche. Eine gesonderte Auswertung variierender Ressourcenverteilung ist weiterhin sinnvoll.

Die 3D-Übersicht passt sich der realen Feldgröße an. `Home` zeigt das ganze Gelände, `1` und `2` folgen den beiden Personen. Ressourcenmodelle werden nur an tatsächlichen Nahrungs- und Wasserstellen erzeugt, einschließlich späterer Ablagen, nicht an jeder leeren Zelle. Die Beobachtungsdatei enthält `landscape_trial` (Fläche, Koordinatenbereich, Positionen der Bäume, Anfangs- und kleinste am regulären Zeitschritt erfasste Löwendistanz, zurückgelegte Bewegung und Schritte innerhalb von 8 m) sowie gesonderte Deckungszähler pro Fels in `survival_trial`. Die 8-m-Abstandsstatistik ist eine Beobachtergröße und keine Aussage, dass der Löwe tatsächlich gesehen wurde. Die vorherigen Versionen bleiben über `BenchmarkPair(version=18)` bzw. andere Versionsnummern verfügbar.

Vier vollständige Vergleichsläufe mit bilanzierter Nahrung und Wasser:

| Seed | Schritte bis beide sterben V18 / V19 | Lebensdauer Adam / Eva V19 | Löwenangriffe Adam / Eva | Schutzraumeintritte Adam / Eva | Nahrungserneuerungen |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 2011 / 2076 | 1721 / 2076 | 6 / 4 | 0 / 24 | 1 |
| 10001 | 2266 / 2177 | 1739 / 2177 | 2 / 6 | 0 / 3 | 1 |
| 10002 | 1948 / 2323 | 1291 / 2323 | 2 / 5 | 0 / 61 | 1 |
| 10003 | 2173 / 1786 | 1786 / 1474 | 6 / 6 | 0 / 16 | 0 |

Alle acht Individuen sterben weiterhin. In zwei Läufen überlebt die gemeinsame Welt länger, in zwei kürzer. Eva betritt in allen vier Läufen den Schutzraum, Adam hingegen in keinem; dieser Zusammenhang zeigt keine sichere Verbesserung für jedes Individuum. Die V18-Standardrechnung bleibt mit 2011/1686 Lebensschritten und 6/4 Angriffen reproduzierbar. Die sechs neuen kontrollierten Tests überprüfen Ressourcenerhalt, die neuen Grenzen, beide Fels-Hindernisse für Menschen und Tiere, tatsächlich verfügbare Sicht und private Erinnerung, Wasserbilanz und eingefrorene Lernmodelle. Die Windows-3D-Darstellung muss noch auf dem Zielgerät geprüft werden (Panda3D war in der Testumgebung nicht installiert).

### Erfahrungsbasierter Dauerschutz, verletzungsabhängige Wege und Vorräte (V18)

Die Testwelt und ihre Physik bleiben gegenüber V17 unverändert. V18 unterscheidet kurzfristige Sichtdeckung von dauerhaft eingeschätztem Schutz. Ruhige Phasen nach einer Flucht zählen pro Ort nur einmal je getrennter Bedrohungsepisode; viele ruhige Schritte in derselben Episode reichen nicht als viele unabhängige Belege. Ein beobachteter blockierter Durchgang ist stärkerer positiver Beleg. Eigene oder beobachtete Angriffe sowie sichtbarer Zugang des Löwen zu einem zuvor für sicher gehaltenen Ort reduzieren die Einschätzung. Angriffe in benachbarten, durch bekannte Wände getrennten Bereichen werden anders bewertet als Angriffe im gleichen zugänglichen Bereich. Wiederholte ruhige Erfahrungen hinter einem offenen Fels allein können nicht zur Einstufung als dauerhafter Schutz führen. Eine aus beobachteten Wänden und einem erlebten blockierten Zugang erschlossene geschlossene Fläche kann erst dann in die Schutzeinschätzung einbezogen werden, wenn sämtliche Ausgänge aus dieser Fläche bekannt sind; unbekannte Grenzen werden nicht als Wände angenommen. Die genaue Geometrie, das bekannte Raster und die Schutzwerte bleiben individuelle Schätzungen. Weder der Fels, die Höhle noch ein sicherer Zielpunkt werden als Vorwissen mitgeteilt.

Bei der Wegsuche steigt die geschätzte Dauer entsprechend der bereits modellierten individuellen Verletzung, einschließlich längerer Exposition gegenüber erinnerten Gefahren. Für Versorgung und Erholung werden erreichbare, selbst eingeschätzte Schutzorte berücksichtigt. Die durch tatsächliche Stoffwechselübergänge gelernten Bedarfsraten werden über 50 Schritte (250 simulierte Minuten) vorausgeschätzt. Vor längerer Ruhe oder bei Verletzung können die Lernenden mit bereits entdeckten Sammel-, Abstell-, Befüll- und Trinkhandlungen einen Vorrat von drei Nahrungsportionen und ungefähr einem gefüllten Kokosgefäß (450 ml Zielschwelle, 500 ml Kapazität) an einem ausreichend geschützten Ort anlegen. Die bekannten Hin- und Rückwege fließen in die Zeitabschätzung ein; akut hoher Bedarf oder unmittelbar wahrgenommene Gefahr kann die Vorratsplanung unterbrechen. Die Vorratsgrößen, Gewichtungen und Schwellen sind explizite Modellparameter, keine menschlichen Messwerte. Es entstehen keine neuen Vorräte ohne physisches Sammeln, Transportieren und Abstellen. Die ursprünglichen Futterstellen regenerieren weiterhin nach sieben Tagen; die Wassermenge bleibt endlich.

Die Anzeige und `observation.json` enthalten die persönlichen Schutzeinschätzungen, tatsächlich beobachteten Gegenbelege sowie den Planungsmodus und die nachweislich eingelagerten Mengen. `BenchmarkPair(version=17)` und `BenchmarkPair(version=18)` bleiben verfügbar. Die Kontrolltests prüfen unter anderem private Evidenz, getrennte Gefahrenerfahrungen, unbekannte Ausgänge, Verletzungswege, tatsächlich eingelagerte Nahrung und Wasser sowie unveränderte Lerngewichte in der eingefrorenen Auswertung.

Vier Langzeitversuche bei unveränderter Testwelt (gleiche Seeds wie V17; Nahrung und Wasser bei jedem Schritt bilanziert):

| Seed | Schritte bis beide sterben V17 / V18 | Lebensdauer Adam / Eva V18 | Schutzraumeintritte Adam / Eva V18 | V18 gezielt eingelagerte Nahrung Adam / Eva |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 2191 / 2011 | 2011 / 1686 | 7 / 0 | 3 / 0 |
| 10001 | 2442 / 2266 | 1590 / 2266 | 10 / 5 | 0 / 0 |
| 10002 | 2176 / 1948 | 1948 / 1251 | 56 / 11 | 0 / 0 |
| 10003 | 1675 / 2173 | 2173 / 1247 | 20 / 0 | 1 / 0 |

Alle acht Individuen sterben weiterhin. Der V18-Standardlauf zeigt wiederholte Abbrüche des Wassertransportwegs durch wahrgenommene Löwengefahr im Bereich des Schutzraumzugangs. In keinem der vier freien Versuche entsteht ein Wasserlager im Schutzraum. Der kontrollierte Test mit zuvor erlernten Handlungen bestätigt dagegen die reale Einlagerung von 500 ml; das belegt eine Möglichkeit, keine spontane Entdeckung oder Garantie im freien Experiment. Drei gemeinsame Versuche dauern kürzer, einer länger als V17; eine generelle Verbesserung der Überlebenschance ist nicht nachgewiesen. Die gesamte Genesis-Testsuite umfasst 190 Tests: 188 bestanden, zwei optionale Grafiktests übersprungen (Panda3D nicht verfügbar). Die Windows-3D-Darstellung muss daher noch auf dem Zielgerät geprüft werden. Der kleine Testbereich erzeugt sehr häufige Begegnungen; eine künftige räumliche Erweiterung sollte separat mit Vergleichsläufen geprüft werden.

### Anhaltende Vorsicht, kurze Fluchtphasen, Verletzungen und Felsdeckung (V17)

Der Test enthält einen zusätzlichen unbeweglichen Fels (modellierte Grundfläche 2 × 2 m, Höhe 2,4 m, Masse 4.500 kg). Er steht auf einer für diese Welt reproduzierbar ausgewählten, freien Zelle; keine vorhandene Futterstelle, Wasserstelle oder andere Ressource wird ersetzt. Das Kollisions- und Sichtmodell berücksichtigt seine Grundfläche für Menschen und Tiere. Der Fels kann umlaufen werden und ist kein garantierter Schutzraum. Die Individuen erhalten keine Koordinate oder Sicherheitsklassifikation des Felsens: Seine Geometrie und Undurchdringlichkeit werden erst über Wahrnehmung beziehungsweise lokale Hindernisse bekannt. Die 3D-Ansicht unterscheidet den großen Fels von den beweglichen kleinen Steinen. Die Sichtprüfung verwendet bisher die zweidimensionale Rastergrundfläche, nicht eine genaue dreidimensionale Oberflächen- oder Höhenberechnung.

Erlebte oder wahrgenommene Bedrohung erhöht zusätzlich zur akuten Angst eine langsam abklingende Vorsicht (Modellretention 96 % pro fünfminütigem Schritt). Die zuletzt wahrgenommene Gefahrenregion bleibt als unsichere Erinnerung bei der Bewertung bekannter Wege relevant. Vor einem nicht dringenden Schritt in einen gefährlicher eingeschätzten Bereich kann ein Individuum in die beabsichtigte Richtung blicken. Eine kürzlich tatsächlich geprüfte Richtung wird nicht sofort erneut geprüft; dringende Bedürfnisse können die Vorsicht überwiegen. Kein sicherer Ausgangspunkt und keine Überlebensstrategie werden vorgegeben.

Die bisherigen fünf simulierten Minuten pro Stoffwechselschritt bleiben unverändert. Im Fall einer Löwenjagd wird innerhalb des Schritts eine bis zu vier Sekunden lange Begegnungsphase mit 0,5-Sekunden-Teilschritten berechnet. Die Bewegungsbudgets betragen höchstens modellierte 4 m/s beim menschlichen Sprint, 6 m/s beim Löwen und 5 m/s bei der ausweichenden Katze; tatsächlich mögliche menschliche Bewegung hängt von Energie und Verletzung ab. Die Bewegung erfolgt ausschließlich über benachbarte freie Zellen, nicht per Teleportation. Wahrgenommene Annäherung löst mit Reaktionsverzögerung Ausweichen aus, auch nach einem gewöhnlichen Schritt. Schlafende oder erschöpfte Individuen können zu spät reagieren. Sprinten kostet zusätzliche Müdigkeit und Durst. Die räumliche Verfolgung benutzt sichtbare Beute beziehungsweise die letzte sichtbare Position, nicht eine stets bekannte verborgene Koordinate. Engstellen und Wand-/Felsdeckung bleiben relevant. Die Phase endet spätestens bei Kontakt oder nach ihrer begrenzten Dauer; die bestehende Kontaktschadenregel und der Angriffscooldown bleiben bestehen. Das ist noch keine durchgehend sekundengenaue Simulation aller Bewegung, keine validierte Geschwindigkeitsmessung und kein detailliertes Kampfmodell. Die 3D-Ansicht kann menschliche Sprintwege anhand der tatsächlichen Rasterzwischenpunkte animieren; Tierbewegungen werden weiterhin je regulärem Simulationsschritt angezeigt.

Ein Angriff verursacht zusätzlich zur bisherigen Gesundheitsminderung einen individuellen normierten Verletzungswert. Dieser reduziert das Laufbudget sowie die Rate gewöhnlicher Bewegungsschritte. Unter günstigen Ernährungs- und Flüssigkeitsbedingungen klingt die Verletzung langsam ab, bei Ruhe schneller als in Aktivität. Schwere Verletzungen werden nicht durch einmaligen Schlaf aufgehoben. Die Zahlen sind bewusst vereinfachte Modellparameter und keine medizinischen Heilungszeitangaben. Physiologische Ursachen, Wunden, Infektionen und unterschiedliche Körperregionen werden noch nicht separat modelliert. Für die Lernenden werden tatsächliche Sprintschritte einzeln im Weggedächtnis erfasst; sie werden nicht als Erfolgsbeweis der ursprünglich gewählten Aktion verbucht. Eine verletzungsbedingt verzögerte Bewegung wird nicht als neues physisches Hindernis gespeichert.

Nahrungserneuerung nach sieben Tagen, Vorräte, Wasserbilanz und die sonstigen bisherigen Weltregeln bleiben erhalten. Die Oberfläche zeigt Vorsicht, Verletzung, Sprintdistanz und Abwehrverhalten; `observation.json` enthält `survival_trial` und individuelle `survival`-Statistiken. Felsnähe mit verdeckter Sichtlinie ist nicht automatisch absichtliches Verstecken; `boulder_hiding_ticks` erfasst gesondert die Zeit mit gewählter Versteckhaltung und tatsächlicher Sichtverdeckung durch den Fels. V16 bleibt über `BenchmarkPair(version=16)` reproduzierbar.

Vier Langzeitversuche mit vollständig geprüfter Wasser- und Nahrungsbilanz:

| Seed | Schritte bis beide sterben V16 / V17 | Lebensdauer Adam / Eva V17 | Fels verdeckt Löwensicht Adam / Eva (Schritte) | Versteckhaltung hinter Fels Adam / Eva (Schritte) | Sprintdistanz Adam / Eva (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 2100 / 2191 | 2191 / 1453 | 9 / 344 | 0 / 94 | 0 / 8 |
| 10001 | 3097 / 2442 | 1439 / 2442 | 87 / 117 | 0 / 0 | 2 / 4 |
| 10002 | 2035 / 2176 | 1242 / 2176 | 51 / 46 | 3 / 0 | 0 / 0 |
| 10003 | 2130 / 1675 | 987 / 1675 | 23 / 19 | 0 / 0 | 10 / 4 |

Alle acht Individuen sterben weiterhin, sieben davon unmittelbar bei einem Löwenangriff; bei einem weiteren Tod sind vorangegangene Löwenverletzungen und Bedarfsschäden erfasst. Zwei gemeinsame Versuche dauern länger, zwei kürzer als V16. Eva nimmt im Standardlauf 94 Schritte lang hinter dem Fels eine Versteckhaltung ein. Auch Adam nutzt diese Haltung in einem anderen Versuch. Die Kontrolltests prüfen zusätzlich die gezielte geometrische Wahl von Felsdeckung, die Umgehbarkeit des Felsens für den Löwen und die weitere Verwundbarkeit erschöpfter Schlafender. Eine höhere Überlebensdauer oder biologische Plausibilität im Detail wird dadurch nicht bewiesen. Die Grafik wurde in der Testumgebung mangels Panda3D nicht gerendert.

Fachlicher Hintergrund zur Trennung angeborener Reaktion und erlernter Deckung: [Vale, Evans & Branco (2017)](https://doi.org/10.1016/j.cub.2017.03.031) (Tierexperiment) und [LoBue & Adolph (2019)](https://doi.org/10.1037/dev0000675) (menschliche Entwicklungsforschung). Diese Arbeiten sind keine Kalibrierung der hier verwendeten numerischen Modellparameter.

### Angeborene Abwehrreaktionen und individuell erlernte Deckung (V16)

Bei tatsächlich wahrgenommener Gefahr stehen den Individuen neben Flucht nun Erstarren, Deckungssuche, erhöhte Aufmerksamkeit und eine defensive Körperhaltung zur Verfügung. Die Veranlagung entsteht nicht erst nach dem ersten Angriff. Wo Schutz möglich ist, müssen sie weiterhin selbst durch Wahrnehmung und Erfahrung erschließen. Beobachtete Wandkanten und die Erinnerung an eigene oder beobachtete Angriffe beeinflussen die Bewertung erreichbarer Orte; weder ein sicherer Zielpunkt noch die Schutzraumkoordinaten werden dem Lernenden vorgegeben. Mehrere ruhige Schritte nach einem Deckungswechsel liefern begrenzte positive Erfahrung, keine Garantie für Sicherheit. Die Erinnerungen bleiben individuell.

Die Annäherung des Löwen erhält zwischen dessen Bewegung und einem möglichen Angriff eine kurze Reaktionsphase: ein waches, ausreichend leistungsfähiges Individuum kann auf wahrgenommene Bewegung oder einen akustischen Hinweis ausweichen. Pro regulärem Simulationsschritt ist insgesamt höchstens ein menschlicher Rasterschritt möglich; Ausweichen kostet Kraft und kann durch Hindernisse oder Erschöpfung scheitern. Ein Schlafender ist weiterhin verwundbar, besonders bei zu später Wahrnehmung. Verharren senkt im Modell die Erkennungsreichweite des Löwen, wenn dieser den Menschen nicht bereits verfolgt; defensives Abstützen reduziert im Modell den Kontaktschaden um 20 %. Diese Werte sind Modellannahmen und keine Messwerte für Mensch oder Löwe. Es wird keine sekundengenaue Kampfphysik simuliert. Reaktive Ortswechsel werden nicht irrtümlich als Erfolg einer anderen gewählten Lernhandlung bewertet. Bei der Auswertung wird der Abschluss eines Schlafs nicht mehr doppelt gezählt.

Die Nahrungserneuerung alle sieben Tage, gesammelte Vorräte, Tiere, Ressourcen und Grundbedürfnisse aus V15 bleiben unverändert. V15 kann weiterhin über `BenchmarkPair(version=15)` verglichen werden. Die V16-Anzeige ergänzt den Abwehrzustand, Deckungsentscheidungen und schnelle Ausweichbewegungen. Die Beobachtungsdatei enthält `defense_trial` mit individuellen Abwehrzählern und Erinnerungen; es werden keine neuen Körperanimationen eingeführt.

Vier deterministische Versuche (5 simulierte Minuten pro Schritt):

| Seed | Schritte bis beide sterben V15 / V16 | Lebensdauer Adam / Eva V16 | Schutzraum-Schritte Adam / Eva V16 | Schnelle Ausweichschritte Adam / Eva V16 |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 2851 / 2100 | 1513 / 2100 | 261 / 441 | 12 / 6 |
| 10001 | 2293 / 3097 | 1830 / 3097 | 95 / 1142 | 11 / 15 |
| 10002 | 2242 / 2035 | 2035 / 1695 | 675 / 395 | 4 / 4 |
| 10003 | 2976 / 2130 | 1542 / 2130 | 261 / 572 | 12 / 20 |

Alle acht Individuen sterben weiterhin; sieben der acht Todesfälle sind als Löwentod erfasst. Kein Angriff während des Schlafs wurde in diesen vier Läufen erfasst. In allen vier Versuchen werden Deckungserfahrungen gesammelt und mindestens ein Individuum schläft auf Bett oder Stuhl. Nur ein gemeinsamer Lauf dauert länger als V15. Das belegt keine allgemeine Verbesserung der Lebensdauer und keine biologische Validierung. Die Tests zeigen, dass die neuen Verhaltensweisen unter den Modellbedingungen verfügbar sind. Der native 3D-Viewer wurde in der Testumgebung nicht gerendert.

Fachlicher Hintergrund zur Unterscheidung zwischen angeborener Abwehrreaktion und gelerntem Schutzort: [Vale, Evans & Branco (2017), Studie zu Schutzsuche und räumlichem Lernen bei Mäusen](https://doi.org/10.1016/j.cub.2017.03.031) (Tierexperiment; keine direkten menschlichen Parameter) sowie [LoBue & Adolph (2019), Fear in infancy](https://doi.org/10.1037/dev0000675) (menschliche Entwicklungsforschung). Diese Arbeiten begründen die Modellidee, nicht die numerischen Schwellenwerte oder das konkrete Verhalten der simulierten Individuen.

### Vorausschauendes Lernen und periodische Nahrungserneuerung (V15)

Die beiden unabhängigen Lernenden behalten die V14-Zustandsrepräsentation. Sie schätzen aus tatsächlich erlebten eigenen, nicht entlastenden Zustandsübergängen die Zunahme von Hunger, Durst und Müdigkeit pro Zeitschritt ein. Nach mindestens sechs geeigneten Beobachtungen wird die Entwicklung für 30 Schritte (150 simulierte Minuten) ohne Entlastung fortgeschrieben. Gelerntes Wissen über die Wirkung und den erreichbaren Ort einer Handlung kann auch vor starkem Bedarf eingesetzt werden. Vorratspläne setzen weiterhin eigene oder beobachtete erfolgreiche Handlungen voraus. Es gibt keinen Wissenszugriff auf die verborgen simulierte Welt.

Jeder Bot kann die Folgen seiner eigenen Schlafepisoden ortsbezogen erinnern: Erholung, Angriff, akustisches Erwachen oder sonstigen Abbruch. Vor einem erwarteten Erschöpfungszustand werden bekannte erreichbare mögliche Ruheorte anhand tatsächlich beobachteter Erfahrungen, Wegkosten und Gefahren verglichen. Auch eine andere, noch nicht als sicher bestätigte Stelle kann erprobt werden; weder Bett noch Schutzraum ist ein zwingendes Ziel. Erfolgreich erlebte Schritte vom wahrgenommenen Gegner weg können frühe Ausweichentscheidungen fördern. Wahrnehmbare Geräusche tatsächlich bewegter Tiere, blockierter Durchgänge oder tatsächlich abgegebener Alarmrufe können einen Schlafenden wecken. Das vereinfachte Lautstärke-/Entfernungsmodell berücksichtigt Wände; der Reiz vermittelt nur eine grobe Richtung, keine Tieridentität oder genaue Koordinate. Ein Erwachen ist keine Immunität und ermöglicht keine zusätzliche Bewegung im selben Schritt.

**Nahrung:** Nur die zu Beginn vorhandenen sechs losen Futterstellen (fünf außerhalb, eine im Schutzraum) mit vier natürlichen Portionen pro Stelle wachsen alle sieben simulierten Tage (2.016 Schritte zu je fünf Minuten) wieder bis zu ihrer ursprünglichen Kapazität nach. Die natürliche Menge und die abgelegten losen Portionen am selben Ort werden getrennt bilanziert. Bei Entnahme werden die noch vorhandenen natürlichen Portionen zuerst abgezogen; bereits vorhandene abgelegte Portionen bleiben beim Regenerationsereignis erhalten und können darüber hinaus angehäuft werden. Neue Lagerorte, mitgeführte Nahrung, Nüsse, Baumfrüchte, Fleisch und Wasser werden nicht aufgefüllt. Der Regenerationszyklus ist eine bewusst vereinfachte Umweltregel, kein botanisches Wachstumsmodell. Die Bots erhalten weder einen Kalenderhinweis noch Koordinaten oder eine Liste wiederaufgefüllter Stellen; sie müssen Futter mit ihren bisherigen Sensoren erneut entdecken. Es wird kein Vorrat erzwungen.

Die Ressourcenbilanz lautet: Anfangsmenge + tatsächlich nachgewachsene Portionen = verbleibende Portionen + menschlicher und tierischer Verbrauch. `observation.json` enthält `food_regrowth` (Kapazitäten, lebende natürliche Portionen, auf demselben Feld deponierte Portionen, Zeit und Menge jeder Erneuerung, Bilanz), `foresight_trial` (individuelle Schlaf- und Geräuscherfahrungen), `foresight` je Individuum (gelernte Raten und Fehler) sowie `forecast_*`-Planungszähler. Planungsschritte und Versuche sind nicht notwendig erfolgreiche Schlaf-, Trink- oder Lagerhandlungen. Die Anzeige zeigt die prognostizierten normierten Bedarfe, nachgewachsene Nahrung und akustische Weckereignisse. V14 bleibt als Vergleich über `BenchmarkPair(version=14)` erhalten.

Vier deterministische Durchläufe, bei denen die Nahrung und das Wasser in jedem Zeitschritt bilanziert wurden:

| Seed | Schritte bis beide sterben V14 / V15 | Lebensdauer Adam / Eva V15 (Schritte) | Nachgewachsene Portionen | Akustische Weckereignisse Adam / Eva |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 3039 / 2851 | 2851 / 2441 | 20 | 17 / 25 |
| 10001 | 2198 / 2293 | 1459 / 2293 | 18 | 9 / 11 |
| 10002 | 2195 / 2242 | 2242 / 1538 | 18 | 11 / 5 |
| 10003 | 2714 / 2976 | 1740 / 2976 | 23 | 12 / 15 |

In jedem Lauf ereignete sich genau ein siebentägiger Regenerationszyklus. Alle acht Personen starben weiterhin durch Löwenangriffe. Drei gemeinsame Läufe dauerten länger als V14, einer kürzer; das ist kein Nachweis einer allgemeinen Verbesserung. Die Bots nutzten vorausschauende Ruheplanung und gelegentlich Wassertransportplanung, schliefen aber weiterhin ausschließlich auf dem Boden. Die Regeneration und die akustischen Reaktionen verändern die Trajektorien; der Einfluss einzelner Änderungen kann aus diesen vier Läufen allein nicht getrennt werden. Der kontrollierte Trinkversuch prüft zusätzlich die vorausschauende Nutzung einer erlernten Trinkwirkung vor dem bisherigen hohen Bedarf. Die Prognose ist eine einfache erfahrungsbasierte Extrapolation, keine menschliche Einsicht, keine physikalisch validierte Akustik und keine Garantie, dass Vorratshaltung oder Schutzverhalten gelernt wird.

### Individuelles Zustandslernen und ursächliche Bedarfsentlastung (V14)

Ausgangspunkt ist die V13-Beobachtung: Eva starb bei Durst, obwohl drei gefüllte Schalen nur einen Rasterschritt entfernt standen. Der letzte geplante Trinkort war eine leere Schale. V13 hatte beobachteten Nutzen pauschal auf den Gegenstandstyp und weitere gleichzeitig wahrgenommene Reize übertragen. V14 verändert die Lernrepräsentation und Planung, nicht die physischen Ressourcen oder die Ausgangswelt.

- Jeder Lernende speichert eigene sichtbare, am Ort beobachtete Objektzustände mit Zeit und Position: Art, intakt/beschädigt, erhöht/ebenerdig, Inhalt sichtbar (flüssig/vorhanden/leer) oder verborgen (versiegelt). Der Inhalt eines verschlossenen Gegenstands wird nicht als bekannt vorgegeben. Die Schalen behalten die detaillierte Volumenbilanz aus V13. Die Zustandsbeobachtung nutzt die bestehende vereinfachte Raster-Sichtweite, nicht eine fotorealistische Wahrnehmung.
- Erinnerungen an verschwundene, aufgenommene oder geänderte Gegenstände werden beim erneuten Wahrnehmen korrigiert, nicht durch einen globalen Wissens-Feed. Zustände können in der Erinnerung veraltet sein. Sichtbare Tiere werden nach Art und lebend/tot unterschieden; ihre Gefährlichkeit und Schutzvermutungen bleiben erfahrungsabhängig wie in V10–V12. Ortsrisiko und beobachtete Tierzustände sind zusätzliche Merkmale des Q-Lernens, keine vordefinierten Urteile über sichere Orte.
- Q-Merkmale und Erfolgs-/Misserfolgskontexte berücksichtigen die wahrgenommenen Zustände von Gegenstand und Handinhalt. Für Essen, Trinken und Ruhen wird die tatsächlich entlastete Ursache separat gelernt. Wasser direkt aus der Quelle wird zum Beispiel nicht als Erfolg einer danebenstehenden Schale verbucht. Die zielgerichtete Nutzenschätzung einer gefüllten Schale wird nicht auf eine leere Schale generalisiert; bei gleicher sichtbarer Art und gleichem Zustand kann für Konsum eine noch nicht selbst versuchte Hand-/Bodensituation mit geringerer Schätzung aus der jeweils anderen Situation abgeleitet werden. Unbekannte oder veränderte Zustände bleiben erprobbar.
- Versuche bei fast gedecktem Bedarf (unter 0,12 Hunger/Durst bzw. 0,05 Müdigkeit in normierten Modelleinheiten) gelten nicht als aussagekräftige Bedarfsentlastungsversuche. Andere Handlungen bleiben über Kontextversuche und Q-Lernen erlernbar. Bei starkem Bedarf wird erlernter, erreichbarer Nutzen allgemein stärker gewichtet, unabhängig davon, ob es um Hunger, Durst oder Erholung geht. Erhöhte Gegenstände sind vom Boden aus kein direktes Konsumziel, solange kein Zugang erreicht wurde. Die vorhandenen Auswahl-, Umweg-, Erkundungs-, Flucht- und Vorratshandlungen bleiben erhalten.
- Der Planer bewertet erinnerte Zustandsmerkmale, erwartete Entlastung, Wegkosten und Gefahren. Falls ein anderer erreichbarer Gegenstand gleichen Typs den passenden Zustand hat, kann der Fokus dorthin wechseln. Es gibt keine fest zugewiesene Trink-, Lager- oder Sicherheitskoordinate. Die Schwellen, das Zustandsvokabular und der Planungsmechanismus sind explizite Modellierungsentscheidungen, keine universelle menschliche Intelligenz. Es werden keine neuen Grundhandlungen erfunden.
- `observation.json` enthält `state_trial` und je Individuum `object_states` einschließlich wahrgenommener Zustandsänderungen, entfernter veralteter Erinnerungen, Tierbeobachtungen und aussagekräftiger bzw. nicht bewerteter Bedarfsentlastungsversuche. Die Planungsstatistik führt die gelernten Zustands-Aktions-Paare und die zustandsbezogenen Entscheidungen auf. Berichtsschema `genesis-live-observation-v14`, Szenario `v14-object-state-learning`. Die 3D-Anzeige bleibt unverändert bis auf Zustands- und Entscheidungsinformationen. V13 bleibt über `BenchmarkPair(version=13)` verfügbar.

Kontrollversuche prüfen insbesondere, dass eine tatsächlich gelernte Trinkwirkung eines gefüllten Gefäßes nicht auf das leere Gefäß übertragen wird, der richtige nahe Standort gewählt bzw. der Fokus gewechselt wird, unbeobachtete Zustandsänderungen nicht vorzeitig bekannt sind und Trinkversuche bei bereits gedecktem Bedarf die zuvor gelernte Wirkung nicht entwerten.

Vier vollständige deterministische Vergleichsläufe mit identischen Ausgangsumgebungen (Seed 10000–10003):

| Seed | Schritte bis beide sterben V13 / V14 | Schritte Adam / Eva V14 | Füllvorgänge Adam / Eva V14 | Nahrung übrig V14 | Max. Wasser im Schutzraum V14 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 1587 / 3039 | 1840 / 3039 | 11 / 0 | 14 | 0 ml |
| 10001 | 2026 / 2198 | 2198 / 1566 | 11 / 6 | 21 | 0 ml |
| 10002 | 1792 / 2195 | 1693 / 2195 | 19 / 9 | 15 | 0 ml |
| 10003 | 2450 / 2714 | 2714 / 1378 | 8 / 14 | 17 | 0 ml |

Die Nahrung und das Wasser wurden in jedem Schritt vollständig bilanziert. Alle vier gemeinsamen Läufe dauern länger als in V13. Kein Individuum starb in V14 allein an Durst; bei Adam im Standardlauf tritt dennoch Durstschaden auf, und bei einem anderen Lauf erheblicher Hungerschaden bei Eva. Alle acht Personen sterben; die Löwenangriffe bleiben eine wesentliche Ursache. Im Standardlauf füllt nur Adam Schalen, Eva trinkt aus der Quelle. In keinem der vier V14-Läufe wird Wasser im Schutzraum gelagert; die in einem V13-Lauf beobachtete Lagerung ließ sich hier nicht reproduzieren. Diese kleinen, deterministischen Modellstichproben belegen keine allgemeine Leistungssteigerung. Es handelt sich nicht um biologisch validierte Vorhersagen.

### Endliches Wasser, Hohlgefäße und eigener Wassertransport (V13)

Die Testwelt aus V12 bleibt grundsätzlich erhalten: 50 Nahrungsportionen, eine zentrale Wasserstelle, Katze, Löwe, Schutzraum und zwei individuell lernende Erwachsene. Sechs zunächst leere, transportierbare Kokosnussschalen liegen an und um die Wasserstelle. Der Wasservorrat beginnt bei 120 Litern und wird nicht automatisch ergänzt. Jede Schale hat 500 ml Fassungsvermögen und wiegt leer 90 g; das enthaltene Wasser erhöht die Masse um 1 g/ml. Mengen, Verdunstungsrate, Bruchenergie und Durstentlastung sind frei gewählte Testparameter, keine validierten Natur- oder Gesundheitsmesswerte.

- Die beiden neuen Grundhandlungen `dip` (eintauchen) und `pour` (ausgießen) haben nur physische Wirkungen. Eine intakte getragene Schale kann an erreichbarem Wasser gefüllt werden. Wasser lässt sich aus einem gehaltenen oder erreichbaren ausgewählten Gefäß trinken, in ein zweites Gefäß umfüllen oder an der Quelle zurückgeben. Eine volle zweite Schale nimmt kein weiteres Wasser auf; ohne erreichbares Gefäß oder Quelle versickert verschüttetes Wasser. Beim Werfen, Verschieben oder Zerbrechen kann Wasser verloren gehen. Eine Schale lässt sich im Gegensatz zum absichtlichen Wurf behutsam abstellen. Ein ml verdunstet pro Stunde simulierter Stoffwechselzeit aus jedem offenen, nicht leeren Gefäß.
- Die KI erhält keine Startkenntnis, dass diese Schalen Wasser speichern. Die vorhandene Neugier steuert auch lokale Versuche mit wahrgenommenen Schalen, mit geringerer Wiederholung erfolgloser Handlungen. Die Versuche können misslingen und führen nicht zwangsläufig zu einer Belohnung. Erst eigene erlebte oder hinreichend sichtbare Füllvorgänge erlauben dem Planer, Füllen erneut gezielt zu versuchen und den Nutzen des transportierten Wassers zu erproben. Entlastung durch Trinken und das beobachtete Abstellen einer Schale sind zusätzliche Voraussetzungen für geplante Vorratshaltung. Der Planer bewertet erinnerte Ortsrisiken, Erholung und vorhandene Vorräte; es gibt keine vorab zugewiesene Lagerkoordinate. Das ist eine explizit programmierte Lern- und Planungshilfe, keine freie Erfindung der Handlungen durch eine allgemeine KI.
- Die vollständige Wasserbilanz wird bei jedem Zeitschritt überprüft: Anfangsmenge = Restquelle + Wasser in allen Gefäßen + von Menschen getrunken + von Tieren getrunken + verschüttet + verdunstet. Wasser, das ein anderer Mensch im erreichbaren Gefäß abgestellt hat, ist ebenfalls nutzbar. Es gibt keine automatische Versorgung. Die Tiere trinken im Modell nur aus der zentralen Quelle. Es gibt noch keine Regen-, Grundwasser-, Verunreinigungs- oder Wasserqualitäts-Simulation. Die Bewegung und Flüssigkeit sind diskret modelliert; keine detaillierte Strömungsmechanik.
- Die 3D-Darstellung enthält offene braune Schalen mit sichtbarem Flüssigkeitsstand. Die Anzeige und `observation.json` erfassen Füllvorgänge, transportierte Schritte, Trinkmengen, Ablage im Schutzraum, aktuellen und höchsten dortigen Wasservorrat, Verschüttung und Verdunstung. Die kumulierte Ablagemenge kann dieselbe Flüssigkeit bei wiederholtem Abstellen enthalten; sie ist nicht mit der aktuellen Vorratsmenge gleichzusetzen. Berichtsschema `genesis-live-observation-v13`, Szenario `v13-water-transport`. V12 bleibt über `BenchmarkPair(version=12)` verfügbar.

Vier vollständige deterministische Versuche (keine erzwungenen Handlungen, beide lernen unabhängig, sämtliche Wassermengen und Nahrungsportionen in jedem Schritt bilanziert):

| Seed | Schritte bis beide sterben | Erfolgreiche Füllungen Adam / Eva | Aus Gefäßen getrunken Adam / Eva (ml) | Höchster Wasservorrat im Schutzraum (ml) |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 1587 | 10 / 6 | 1485 / 992 | 0 |
| 10001 | 2026 | 17 / 5 | 6448 / 500 | 499 |
| 10002 | 1792 | 9 / 5 | 2974 / 1957 | 0 |
| 10003 | 2450 | 15 / 7 | 3481 / 1983 | 0 |

In allen vier Läufen füllten, transportierten und tranken beide aus Gefäßen; nur Adam legte in einem Lauf Wasser im Schutzraum ab. Eine nachhaltige Vorratshaltung ist damit noch nicht nachgewiesen. Beide starben in allen Läufen. Das sind reproduzierbare Ergebnisse der modellierten Testumgebung, keine validierten biologischen Vorhersagen. Die Quelle und die zugänglichen Schalen können genutzt werden, ohne dass ein Lernender auf eine vorgeschriebene Lösung festgelegt wird.

### Beobachtete Hindernisse, Verfolgung und Schutzvermutungen (V12)

V12 erhält das Gelände, die Körperbedürfnisse, die 50 endlichen Nahrungsportionen und das Transportmodell aus V11. Die bereits vorhandene Zugangsbeschränkung des Schutzraums für den Löwen bleibt physisch bestehen. Geändert wird das Jagdverhalten: Der Löwe kann eine tatsächlich sichtbare Beute bis zum Eingang verfolgen und dort einen erfolglosen Durchgangsversuch ausführen. Bis zu zwei solche Versuche werden als Ereignis sichtbar bzw. im Nahbereich hörbar. Danach meidet er diese Passage für 24 Ticks und kann andere Ziele verfolgen; bei verlorener Sicht kann er den letzten selbst gesehenen Standort noch bis zu drei Ticks verfolgen. Diese Regeln sind vereinfachte tierische Verhaltens- und Kollisionsmodelle, kein zoologisch oder maßlich validierter Nachweis einer löwensicheren Öffnung.

- Jeder Mensch speichert selbst ertastete bzw. lokal wahrgenommene Hinderniskanten, tatsächlich zurückgelegte oder sichtbar beobachtete Passagen und zeitliche Folgen aus Bewegung, Gefahr, blockiertem Zugang und anschließendem Ausbleiben direkter Gefahr. Eine Sichtbeobachtung eines blockierten Durchgangs mit sichtbarem Tier/Mensch auf der anderen Seite liefert starke Evidenz. Ein hörbarer Kontakt liefert nur grobe Richtung und Entfernungsband und kann mit einer kürzlich selbst durchquerten Passage verknüpft werden; ohne die passende Sequenz bleibt allein eine Richtungsinformation. Die Bots können sich aus Neugier zu einem kürzlich wahrgenommenen Geräusch drehen.
- Die Wahrnehmung wird vor und nach einem Schritt erfasst. Schlafende oder nicht anwesende Personen erhalten keine fremden Ereignisse als Wissen. Eine ohne Angriff beendete eigene Fluchtsequenz liefert nur schwache Evidenz; selbst viele solche Beobachtungen allein können keinen Ort als ausreichenden Schutz bestätigen. Gegenteilige erlebte oder sichtbare Angriffe am bewerteten Ort senken die Einschätzung; ein Angriff erst außerhalb macht die bereits beobachtete Barriere nicht rückwirkend unwirksam.
- Für jeden Ort entsteht eine individuelle, revidierbare Schutzvermutung. Erst ab einer modellierten Evidenzschwelle von 0,40 darf der Planer den Ort als eigenes Schutz- bzw. Ruheziel berücksichtigen. Er verwendet nur wahrgenommene und erinnerte Wege und die aktuelle geschätzte Gefahrenposition. Die Schutzbewertung fließt außerdem in die schon vorhandene Vorratsplanung ein. Die festen Regeln sind eine einfache zeitliche Ursache-Wirkungs-Heuristik, keine universelle kausale Intelligenz. Die Bots erhalten kein vorgegebenes Sicherheitsziel und wählen nicht zwingend das Haus.
- Die 3D-Anzeige und `observation.json` enthalten die eigenen und beobachteten Sequenzen, hörbare/sichtbare Blockierungen, Hypothesen mit Evidenzstärken und Gegenbelegen, bekannte Passagen/Hindernisse und zielgerichtete Ankünfte an den erlernten Schutzorten. Das Protokoll hat Schema `genesis-live-observation-v12`, Szenario `v12-learned-barrier-effects`. V11 bleibt über `BenchmarkPair(version=11)` verfügbar.

Vier vollständige deterministische Vergleichsläufe (Seed 10000–10003) prüfen die Nahrungserhaltung in jedem Schritt:

| Seed | Schritte bis beide sterben V11 / V12 | Schutzraumeintritte Adam / Eva V11 | Schutzraumeintritte Adam / Eva V12 | Zielgerichtete Ankünfte an erlernten Schutzorten Adam / Eva V12 | Blockierte Löwenversuche V12 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 2128 / 2398 | 6 / 5 | 8 / 38 | 0 / 9 | 31 |
| 10001 | 2830 / 2012 | 1 / 25 | 1 / 5 | 0 / 0 | 4 |
| 10002 | 2490 / 2748 | 10 / 9 | 59 / 3 | 49 / 0 | 41 |
| 10003 | 2129 / 1583 | 2 / 3 | 1 / 0 | 0 / 0 | 2 |

Eva (10000) und Adam (10002) bewerten den Durchgangsort (1,1) nach eigenen visuellen bzw. akustischen Erfahrungen mit 0,95 und suchen ihn gezielt auf. In einem kontrollierten Test entsteht Schutzwissen auch beim Beobachter einer Katzenflucht mit gescheitertem Verfolgungsversuch; in den vier freien Läufen entsteht keine starke Schutzvermutung allein durch beobachtete fremde Sequenzen. Es sind insgesamt 115 statt 61 Schutzraumeintritte und 46 statt 45 Menschenangriffe zu beobachten; alle acht Menschen sterben weiterhin. Die Jagddynamik wurde zugleich mit der Lernmechanik geändert, daher sind die Überlebenszeiten keine isolierte Messung des Lernnutzens.

### Individuelle Ortsbewertung, Warnlaute und Vorräte (V11)

Die Ausgangswelt und ihre 50 endlichen Nahrungsportionen bleiben unverändert. Zwei zunächst leere, unsichtbare Transportobjekte repräsentieren jeweils eine lose Portion in der Hand. Mit `gather` kann man am eigenen Standort eine Portion aufnehmen; die Menge am Boden sinkt exakt um eins. `drop` legt diese Portion zu einem vorhandenen Vorrat am selben Standort oder bildet einen neuen Vorrat. Obst, Nüsse und Fleisch bleiben beim Transport physische Einzelobjekte mit ihren bestehenden Eigenschaften. Geworfene oder beim Tod fallengelassene lose Nahrung bleibt in der Welt. Eine Hand ist die gegenwärtige Transportkapazität. Keine automatische Vermehrung, kein Auffüllen und kein Privateigentum; beide Körper können die erreichbaren Vorräte nutzen.

- Jeder Bot bewertet die Orte getrennt anhand eigener oder lokal beobachteter Angriffe, schadlos erlebter Nähe zu einer bekannten Gefahr, beobachteter Ausweichbewegungen der Katze und erlebter Erholung. Die Werte sind vereinfachte, potenziell falsche Schätzungen; der Bot kennt weder eine garantierte sichere Zone noch die Karte des Löwen. Die Ortsbewertung beeinflusst die Wegkosten und kann die Wahl eines Fluchtwegs ändern. Beobachtete Katzenbewegungen liefern lediglich schwache Evidenz, keine übertragene Kenntnis ihrer Ziele.
- `alarm_call` ist ein zusätzlicher Laut bei Angst, kein Sprachbefehl. Der andere Bot kann ihn innerhalb der Hörreichweite wahrnehmen und sich ausrichten. Nur wenn er zugleich selbst den Löwen sieht, entsteht eine schwache vorläufige Assoziation. Der Laut liefert keine verborgenen Koordinaten und keine fertige Handlungsempfehlung. Bei akutem körperlichem Mangel kann der Planer trotz Angst Versorgungshandlungen versuchen, solange die wahrgenommene Gefahr nicht unmittelbar in Kontakt ist.
- Vorratsplanung nutzt erinnerte sichtbare lose Vorräte, Erfahrung mit Aufheben/Ablegen und erkannter Nahrung, Ortsbewertung und Entfernung. Erst nach entsprechenden Handlungserfahrungen oder beobachteten Vorführungen kann zielgerichtet gesammelt werden. Eine einfache vorgegebene Bewertungsheuristik gibt dem Planer die Möglichkeit zur vorausschauenden Lagerbildung; sie ist kein Beweis, dass die Bots das Prinzip selbst erfunden haben. Kein vorgegebenes Lagerziel, keine feste Präferenz für das Haus und kein Zwang zur Zusammenarbeit. Die Lagerstrategie kann sich als ungünstig erweisen.
- Der Viewer zeigt die aktuelle und höchste Vorratsmenge im Schutzraum, die abgelegten Portionen sowie ausgesendete/gehörte Warnlaute. Das Protokoll `observation.json` hat Schema `genesis-live-observation-v11`, Szenario `v11-safety-and-food-stock`, und enthält Ortsbewertungen, bekannte Vorräte, transportierte Mengen, Warnlaute und Entscheidungszähler. V10 bleibt über `BenchmarkPair(version=10)` reproduzierbar.

Vier deterministische Vergleichsläufe (Seed 10000–10003; je zwei Lernende; 5 simulierte Minuten pro Tick) prüfen zusätzlich die Nahrungserhaltung in jedem Schritt:

| Seed | Schritte bis beide starben | Am Ende übrige Portionen | Neu im Schutzraum abgelegte Portionen (kumuliert) | Schutzraumvorrat Anfang / Maximum / Ende |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 2128 | 23 | 1 | 4 / 4 / 0 |
| 10001 | 2830 | 14 | 1 | 4 / 4 / 0 |
| 10002 | 2490 | 15 | 1 | 4 / 5 / 0 |
| 10003 | 2129 | 27 | 3 | 4 / 7 / 6 |

In jedem Lauf legen die Bots Nahrung im Schutzraum ab. Das ist noch keine stabile Versorgungsstrategie. Insgesamt bleiben 45 Löwenangriffe auf die Menschen (V10: 33), und alle acht Personen sterben. V11 ist eine Erweiterung der Möglichkeiten und kein belegter Überlebensvorteil. Die Werte sind Simulationsergebnisse, keine physiologisch validierten Messdaten.

### Angeborene Angstreaktion und erlernte Auslöser (V10)

Angst ist keine zusätzliche frei gewählte Persönlichkeitseigenschaft und keine angeborene Kenntnis des Löwen. Die allgemeine Reaktion ist angeboren; welche wahrgenommene Tierart sie auslöst, entsteht aus individueller Erfahrung. Vor der ersten eigenen oder tatsächlich beobachteten schädigenden Begegnung gibt es keine entsprechende Angstassoziation. Ein eigener Löwenangriff setzt die Assoziation für die Tierart auf 100 %, ein sichtbarer Angriff auf einen anderen Menschen oder die Katze zunächst auf 65 %. Wiederholte beobachtete Angriffe verstärken die Assoziation bis 90 %. Die Erinnerung bleibt während der Lebenszeit erhalten; die beiden Individuen teilen ihre Erinnerungen nicht automatisch.

- Aktuelle Angst steigt bei erneuter Sicht, Kontakt oder einem bereits im Modell vorhandenen nahen Jagd-/Angriffsgeräusch des erkannten Tieres. Die Stärke hängt von der Entfernung ab. Sicht liefert nur bei tatsächlichem Sichtkontakt eine Position, Geräusche nur eine grobe Richtung und Distanzklasse. Ohne Wahrnehmung wird die letzte wahrgenommene Position höchstens fünf Schritte lang erinnert; Angst baut sich um 12 Prozentpunkte pro Schritt ab. Die Gefahrenassoziation selbst wird dadurch nicht gelöscht.
- Ab 25 % Angst vermeidet der Entscheidungsmechanismus, soweit möglich, einen gewöhnlichen Bewegungsschritt auf die wahrgenommene/erinnerte Gefahr zu. Bei hoher Angst (50 % beim Standard-Überlebensantrieb; modelliert als 56 % minus 12 Prozentpunkte mal Überlebensantrieb) erhalten lokale Schritte mit größtmöglicher Distanz zur wahrgenommenen oder zuletzt erinnerten Position Vorrang. Wände, die gesperrten lokalen Kanten und zeitweilige Hindernisse aus eigener Erfahrung werden beachtet. Ist keine nicht-annähernde Bewegung möglich, wird die Umgebung durch Drehen abgesucht. Keine Karte unsichtbarer Gefahren, keine Koordinaten eines sicheren Zielortes, kein vorgegebener Weg in den Schutzraum. Bewegungsgeschwindigkeit, Körperraten, Tierverhalten, Schutzraum und Nahrung bleiben wie in V9. Die Angst kann falsche Erinnerungen und ungünstige Ausweichrichtungen erzeugen; ausgeprägte Angst kann sogar notwendige Versorgung verdrängen. Schlaf aus Erschöpfung bleibt eine körperliche Grenze. Freiwillige und reflexartige Bewegungsschritte werden mit ihren tatsächlich erlebten Folgen gelernt; deren angeborene Priorisierung wird nicht als erlernt ausgegeben.
- Die Anzeige zeigt Angstzustand, die gelernte gefährliche Tierart, den Wahrnehmungsursprung und Fluchtentscheidungen an. Das Protokoll speichert getrennt Assoziationen, direkte und beobachtete Erfahrungen, Flucht-, Ausweich- und Suchentscheidungen, tatsächlich ausgeführte Schritte mit Distanzgewinn relativ zur bekannten Gefahrenposition sowie gescheiterte Bewegungen. Die Assoziationen befinden sich wie das räumliche Gedächtnis im jeweiligen lebenden Individuum des Versuchs. Neue Kontrollversuche beginnen ohne diese Erfahrungen; der trainierte Q-Lernstand bleibt bei der eingefrorenen Evaluation unverändert. Die Prozentwerte und Zeitspannen sind Modellparameter, keine validierte menschliche Angstphysiologie.

Vier Headless-Vergleichsläufe mit denselben Seeds (höchstens 6.000 Schritte):

| Seed | Schritte bis beide starben V9 | Schritte V10 | Angriffe V9 | Angriffe V10 | V10 Fluchtentscheidungen Adam / Eva | V10 Schutzraumeintritte Adam / Eva |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10000 | 2050 | 2894 | 10 | 8 | 92 / 91 | 1 / 8 |
| 10001 | 2187 | 2854 | 10 | 10 | 82 / 98 | 1 / 8 |
| 10002 | 2541 | 2459 | 11 | 6 | 50 / 107 | 3 / 3 |
| 10003 | 1556 | 2469 | 10 | 9 | 149 / 120 | 4 / 2 |

Alle acht Personen erlangen eine gelernte Löwenassoziation nach eigenen Angriffen; bei Eva in Seed 10001 kommt eine beobachtete Erfahrung hinzu. Insgesamt sinkt die Zahl der Angriffe von 41 auf 33, drei der vier Läufe dauern länger. Alle acht Personen sterben weiterhin; bei fünf ist der unmittelbar tödliche Vorgang ein Löwenangriff, bei den anderen treten neben früheren Verletzungen erhebliche Mangelbelastungen auf. Im Standardlauf besucht Eva den Schutzraum achtmal, wird dreimal angegriffen und stirbt nicht unmittelbar durch einen weiteren Angriff; der Durstschaden ist erheblich. Die Ergebnisse sind modellabhängig, nicht repräsentativ und kein Beweis, dass sie die Schutzfunktion des Raums bewusst erkannt haben. V9 bleibt intern über `BenchmarkPair(version=9)` verfügbar.

### Energie, Müdigkeit, Schlaf und Einrichtung (V9)

- Energie ist die inverse vorhandene Ermüdung (100 % minus Ermüdung); es gibt keine zweite, doppelt gezählte Energiegröße. Sie sinkt während der Aktivität. Der Körper beginnt müde zu werden, wenn höchstens 30 % Energie verbleiben. Eine freiwillige Ruhehandlung (`rest`) bei Müdigkeit löst Schlaf aus. Ab 5 % Energie setzt Schlaf durch Erschöpfung auch ohne freiwillige Entscheidung am aktuellen Standort ein. Die Schlafphase endet beim Erreichen von mindestens 80 % Energie oder bei einem erlebten Löwenangriff; bei einem Angriff ist anschließend mindestens ein eigener Entscheidungsschritt möglich. Der Körper kann auch im Schlaf verdursten, verhungern oder angegriffen werden. Hunger und Durst steigen im Schlaf etwas langsamer, Ressourcen werden nicht aufgefüllt.
- Im bisherigen Schutzraum stehen ein festes einfaches Bett (Zelle 0,0) und ein Stuhl (Zelle 1,0). Der Eingang bleibt frei, die vorherige Futterstelle in Zelle 0,1 bleibt erhalten. Beide Möbel sind sichtbare und lokal untersuchbare Gegenstände. Ihre Erholungswirkung tritt nur bei tatsächlicher Ruhe bzw. tatsächlichem Schlaf in der entsprechenden Zelle am Boden ein; es gibt keinen vorgegebenen Weg, keinen Einrichtungsbonus und keine automatisch erlernte Bedeutung von Bett, Stuhl oder Schutzraum. Das vorhandene kontextbezogene Lernen kann sich aus tatsächlicher Bedürfnislinderung einen Nutzen erarbeiten.
- Erholung pro fünf simulierte Minuten, netto nach dem weiterhin auflaufenden Ermüdungsgrundwert: auf dem Boden 0,6 Prozentpunkte beim wachen Ruhen bzw. 1,0 im Schlaf, auf dem Stuhl 1,0 bzw. 1,2, auf dem Bett 1,1 bzw. 1,4. Die Schwellen, Raten und der vereinfacht beschriebene Schlafzustand sind Modellannahmen und keine medizinisch validierte menschliche Schlafphysiologie. Der bisherige allgemeine Lernalgorithmus und die drei Antriebe bleiben gleich; eine freiwillige Ruheentscheidung wird anhand des unmittelbar erfahrenen Effekts gelernt. Automatisch ablaufende Schlafticks bewegen den Körper nicht, führen keine neuen KI-Entscheidungen oder Lernupdates aus und werden getrennt von freiwilligen Entscheidungen gezählt. Der nächste eigene Lernschritt erfolgt erst nach dem Aufwachen. Es wird keine vollständige mehrstündige Belohnung einer unfreiwilligen Aktion zugeschrieben.
- Die 3D-Ansicht zeigt Möbel, liegende Schlafpositionen bzw. sitzende Körper auf dem Stuhl. Für Möbel gilt wie für die übrige Testwelt das abstrahierte 2-m-Raster, keine kontinuierliche Kontaktphysik. Das Protokoll enthält den Energie- und Schlafzustand, freiwillige und erschöpfungsbedingte Schlafstarts, Schlafdauer nach Unterlage, Wachruhe, vollständige Erholungen und Unterbrechungen durch Angriffe. Der Betrachter sieht Energie statt einer doppelten Ermüdungsanzeige.

Vier kontrollierte Headless-Läufe mit den vorherigen Welt-Seeds (höchstens 4.000 Schritte):

| Seed | Schritte V8.1 | Schritte V9 | Schutzraumeintritte Adam / Eva | Schlaf auf Bett Adam / Eva (Min.) | Wache Ruhe auf Stuhl Adam / Eva (Min.) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 1416 | 2050 | 1 / 4 | 0 / 185 | 0 / 5 |
| 10001 | 1813 | 2187 | 3 / 1 | 190 / 0 | 0 / 0 |
| 10002 | 2115 | 2541 | 4 / 2 | 0 / 185 | 5 / 5 |
| 10003 | 1836 | 1556 | 3 / 2 | 0 / 0 | 5 / 0 |

In zwei Läufen wurde auch auf dem Stuhl geschlafen (10001 durch beide, 10002 durch beide; die übrigen Läufe ohne Stuhlschlaf). Im Seed 10002 wurde der Schutzraum von Adam nach Verbrauch der Nahrung einmal erneut betreten, während der Löwe in der Nähe war. Die Läufe belegen Nutzung und Erholung, aber noch keine absichtliche Fluchtstrategie. Alle acht Personen starben an Löwenangriffen. Der Standardlauf verbrauchte 30 von 50 Nahrungsportionen einschließlich der Tiernahrung; 20 blieben übrig. Es wurden weder Tiere noch Ressourcen oder die ursprünglichen Hindernisse umplatziert. Für V8.1 steht intern `BenchmarkPair(version=8)` und für V8 `BenchmarkPair(version=8, shelter_food=False)` zur Verfügung.

### Kontrollversuch: Nahrung im Schutzraum (V8.1)

Eine der sechs bisherigen losen pflanzlichen Futterstellen mit vier Portionen wird nach der unveränderten Weltgenerierung in die hintere Zelle des Schutzraums gegenüber der Tür verlegt. Fünf dieser Stellen bleiben außerhalb. Die insgesamt 50 Nahrungsportionen, die zentrale Wasserstelle, Tier- und Menschenpositionen, Körper- und Lernregeln sowie Zufallszahlengeneratoren bleiben gleich. Die Nahrung ist nur nach den bestehenden Sicht- und Bewegungsregeln zugänglich, wird nicht aufgefüllt und löst keine besondere Belohnung oder Fluchtentscheidung aus.

Der Beobachter zeigt den Restbestand im Schutzraum an. Das Protokoll erfasst je Person Verzehr, Eintritte und Aufenthaltsdauer vor und nach vollständigem Verbrauch sowie Aufenthalte und erneute Eintritte nach Verbrauch mit dem lebenden Löwen in höchstens drei Rasterzellen Entfernung. Diese Zähler sind keine Eingaben der Lernmodelle. Rückkehr nach Verbrauch kann auf einen anderen Nutzen des Raums hindeuten, beweist aber keine Schutzabsicht. Der ursprüngliche V8-Versuch ist weiterhin intern mit `BenchmarkPair(version=8, shelter_food=False)` verfügbar.

Vier identische Vergleichs-Seeds (maximal 4.000 Schritte):

| Seed | Schritte V8 | Schritte V8.1 | Nahrung übrig V8.1 | Schutzraumportionen gegessen | Eintritte nach Verbrauch |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10000 | 2066 | 1416 | 33 | 0 | – |
| 10001 | 1978 | 1813 | 34 | 0 | – |
| 10002 | 1752 | 2115 | 16 | 0 | – |
| 10003 | 1797 | 1836 | 17 | 4 | 0 |

Nur im letzten Lauf betreten beide den Raum (Adam dreimal, Eva fünfmal). Adam verzehrt drei Portionen, Eva eine. Danach betritt keiner den Raum erneut. Alle acht Personen sterben in den vier V8.1-Läufen. Damit liegt bisher kein Nachweis einer erlernten Schutzstrategie vor; der Versuch verändert bewusst nicht die Lernlogik, um das Verhalten nicht vorzugeben.

### Entscheiden, Ziele ableiten und Wege planen (V8)

- Die zwei unabhängigen Lernmodelle besitzen weiterhin dieselben drei Grundantriebe und 25 Einzelaktionen. Neu ist ein zusätzlicher modellbasierter Planer, der mit der bisherigen Q-Politik konkurriert. Die Wahrscheinlichkeit, den Planer einzusetzen, hängt von der eigenen körperlichen Mangelintensität und der Überlebensneigung ab; auch bei maximalem Mangel bleibt die freie Q-Entscheidung möglich. Bei Überlebensneigung null werden keine Überlebenspläne gewählt.
- Die Bots starten ohne gelernte Zuordnung einer Einzelaktion zu einer Bedürfnislinderung. Sie können Handlungen an wahrgenommenen Stellen systematisch erproben und aus den tatsächlich erfahrenen Änderungen von Hunger, Durst und Ermüdung lernen. Die empirischen Mittelwerte eigener Handlungsergebnisse werden je wahrgenommenem Kontext gespeichert; erfolglose Wiederholungen senken den erwarteten Nutzen. Beobachtete fremde Handlungen und Ortsinformationen helfen bei der Exploration, übertragen aber keine inneren Bedürfnisse oder gelernten Q-Gewichte. Die angeborenen Aktionsprimitive, Sinneskategorien und physisch orientierten Explorationsgewichte aus V7 bleiben erhalten.
- Aus dem aktuellen Mangel, den selbst erlernten Handlungseffekten, bekannten Ressourcen- und Objektstellen sowie geschätztem Wegaufwand entstehen konkurrierende Ziele. Unbekannte Handlungswirkungen können als Probeziele untersucht werden. Ein Ziel enthält eine Kontextkategorie, Zielzelle und gegebenenfalls eine erlernte Handlung. Sobald eine entsprechende Gelegenheit lokal erkannt wird, kann die Handlung auch vor Erreichen der ursprünglichen Zielzelle versucht werden. Der Planer bewertet erwartete Bedürfnislinderung; es gibt keine vorgegebenen technologischen Ziele oder festen Rezepte, keine Garantie der optimalen Zielwahl.
- Jeder Bot hat eine eigene Karte aus bereits wahrgenommenen Zellen, ertasteten bzw. lokal erkannten Wandkanten und tatsächlich gegangenen Verbindungen. Der kürzeste erwartete Weg wird mit Dijkstra auf dieser Teilkarte berechnet. Nie beobachtete Zellen sind nicht verfügbar; Übergänge zwischen gesehenen Zellen können vorläufige Annahmen sein. Erinnerung an erlebte Gefahr verteuert betroffene Wege, ohne eine aktuelle unsichtbare Löwenposition zu verraten. Die andere Person kann den Weg zeitweise blockieren. Solche Fehlschläge werden vorübergehend als Hindernis gespeichert und lösen eine neue Planung aus; Wände werden nicht aus einer globalen Karte übernommen.
- Ein begonnenes Ziel bleibt bevorzugt, solange es sinnvoll und erreichbar ist. Eine deutlich bessere Gelegenheit kann zur Neubewertung führen. Ausgeführte Handlungen ohne Linderung werden erneut bewertet, und ein Probeversuch kann weitere Handlungen untersuchen. Der Planer kann sich irren, Ressourcen deuten, die in Wahrheit nicht helfen, und häufig Ziele wechseln. Die Planungslogik ist bewusst als vorgegebener allgemeiner Algorithmus implementiert, nicht als selbst erfundene menschliche Schlussfolgerungsfähigkeit. Die Ziele und Routen entstehen dagegen aus individuellen Erfahrungen und Wahrnehmungen.
- Die Live-Anzeige und das JSON-Protokoll enthalten aktive Ziele, Weglänge, ausgeführte Planungsschritte, Lern- und Probeversuche, Umplanungen, beobachtete Bedürfnislinderungen und die gelernten Kontext-Aktions-Ergebnisse. Der Modellstand hat das Schema `genesis-feature-q-v8-planning`; das Q-Lernen und alle V7-Interaktionen laufen daneben weiter. Bei eingefrorenen Kontrollläufen bleiben die gelernten Handlungswirkungen und Q-Gewichte unverändert, aber die Ortswahrnehmung und Wegplanung laufen mit einer neuen leeren Karte pro Versuch weiter; es gibt keine neuen Probeziele.

**V8-Vergleich (reproduzierte Headless-Läufe mit denselben vier Welt-Seeds, maximal 4.000 Schritte):**

| Welt-Seed | V7 Schritte bis beide starben | V8 Schritte bis beide starben | V7 Nahrung übrig | V8 Nahrung übrig |
| --- | ---: | ---: | ---: | ---: |
| 10000 | 604 | 2.066 | 39 | 11 |
| 10001 | 1.518 | 1.978 | 32 | 28 |
| 10002 | 1.578 | 1.752 | 33 | 14 |
| 10003 | 1.574 | 1.797 | 34 | 16 |

Im Standardlauf tranken beide zusammen 51-mal (V7: einmal) und aßen 32 Portionen selbst (V7: fünf). In allen vier Läufen blieben die Ressourcen endlich; beide Personen starben letztlich. Die Verbesserungen auf diesen vier Seeds sind keine allgemeine Überlebensgarantie oder repräsentative Statistik. Die Routenwahl ist noch nicht optimal; es gibt weiterhin viele Zielwechsel und gescheiterte Versuche. Keine Änderung der Weltgröße, des Startvorrats, der Körperraten, der Tiere oder des Schutzraums. Die separate 180-Schritte-Messung mit anschließend eingefrorenen Lernwerten ergab bei Adam 10/12 und bei Eva 5/12 abgeschlossene Kontrollläufe (ungeübte Referenz: 3/12 bzw. 6/12); auch hier keine allgemeine Lern- oder Überlebensgarantie. 80 von 82 automatisierten Tests bestanden; zwei optionale Grafiktests wurden ohne Panda3D übersprungen. Der Headless-CLI-Start war erfolgreich.

### Beobachtung, Erfahrung und vorausschauende Bewertung (V7)

- Neugier steuert auch soziale Exploration. Die 25. Handlung `watch_peer` erlaubt bewusstes Hinsehen bzw. Ausrichten zu einem wahrgenommenen Menschen. Höhere Neugier erhöht dabei die Explorationswahrscheinlichkeit und den intrinsischen Lernbonus bei neuen beobachteten Wirkungen. Ohne sichtbaren oder hörbaren Kontakt gibt es keine Information über den anderen. Auch passives Hinsehen kann bei ausreichender Nähe Handlungen erfassen.
- Gesehene Nahrungsaufnahme und Trinken werden neben Objektwirkungen als eigene Demonstrationen gespeichert. Beobachtete, lokal genutzte Ressourcenorte bleiben bis zu 240 Entscheidungsschritte (20 Stunden Modellzeit) als Erinnerung verfügbar; ein beobachteter Verbrauch beweist nicht, dass dort noch Nahrung liegt. Bei mitgeführter Nahrung wird kein Fundort unterstellt. Kein direkter Wissens- oder Q-Gewichtstransfer zwischen den Personen. Die beobachtete Handlung ist nicht erzwungen; mögliche Wiederholungen werden separat gezählt.
- Eigene erlebte Löwenangriffe und lokal beobachtete Angriffe hinterlassen getrennte Gefahren-Erfahrungen. Ortserinnerungen haben eine Dauer von bis zu 360 Schritten; eine tatsächliche Angriffsbeobachtung bzw. eigene Verletzung hinterlässt darüber hinaus eine dauerhafte individuelle Evidenz bezüglich des erkannten Löwen. Die KI erhält keine globale aktuelle Raubtierposition aus diesem Gedächtnis. Bewegungs- und Handlungswerte können diese Hinweise lernen, ohne vorgegebenen Fluchtbefehl.
- Wiederholte Handlungen ohne beobachtbare Wirkung (z. B. Essen, Trinken oder Objektinteraktionen) werden kontextabhängig weniger attraktiv. Die Bewertung ist begrenzt, und alle Aktionen bleiben möglich. Ein erfolgreiches eigenes Ergebnis im gleichen Kontext setzt dessen Misserfolgsserie zurück. Fokussieren bleibt davon ausgenommen. Ein ausbleibender neuer Effekt ist kein Beweis, dass eine Handlung physisch unmöglich ist.
- Der Q-Lernhorizont ist länger: Diskontierungsfaktor 0,985 statt 0,96, Eligibility-Trace-Parameter 0,80 statt 0,65. Das erhöht das Gewicht späterer tatsächlicher Rückmeldungen gegenüber sofortigen Belohnungen. Eine abstrakte langfristige Zielhierarchie oder menschliche Planung ist dadurch noch nicht implementiert. Die ML-Modelle bleiben unabhängig und starten ohne gelernte Q-Werte.
- Die Katze bleibt bei wahrgenommener Gefahr im Schutzraum. Nach dem letzten erkennbaren Warnreiz hält sie mindestens 24 Schritte (zwei Stunden Modellzeit) inne, bevor normale Entscheidungen wieder möglich sind. Eine sichtbare Gefahr verlängert diese Frist. Die Wartezeit ist eine Testannahme und kann mit anderen Bedürfnissen kollidieren; kein garantierter Schutz vor Verdursten oder Verhungern.
- Protokoll und Viewer zeigen bewusstes Beobachten, beobachtete Ressourcenaufnahme, Gefahrenwissen, Handlungserfolgsstatistik und spätere Wiederholungen beobachteter Effekte. Diese Zähler sind Indizien für Erfahrungslernen, keine Beweise für Absicht oder kausales Verständnis.

**V7-Validierung ohne Grafik:** Vier Welt-Seeds 10000–10003 (bis höchstens 4.000 Schritte, ohne Reset) ergaben 92 erfolgreiche bewusste Beobachtungshandlungen, 19 beobachtete Nahrungs-/Trinkhandlungen und 83 spätere Wiederholungen einer zuvor beobachteten Ressourcenwirkung. Die letztgenannte Zahl zählt auch mehrfache Wiederholungen desselben Effekts und ist kein Nachweis bewusster Nachahmung. Beide Personen starben in allen vier Läufen, bei 32–39 verbleibenden Portionen. Der Standardlauf endete sogar früher als V6 (604 statt 1.179 Schritte). Verlässliche Verbesserung des Überlebens ist nicht nachgewiesen. Im kontrollierten Katzentest blieb die Katze bei fortdauernder erkennbarer Gefahr 50 Schritte im Unterschlupf, ohne erneutes Ein-/Auslaufen; der Alarm lief nach Wegfall der Gefahr ab. Von 73 automatisierten Tests bestanden 71; zwei optionale Grafiktests wurden ohne Panda3D übersprungen.

### Tiere, Ressourcen und Schutz (seit V6, unverändert in V8)

- Genau **50 endliche Nahrungsportionen insgesamt**: 24 lose pflanzliche Portionen an sechs Stellen, zehn Nüsse, acht Baumfrüchte und acht Fleischportionen an zwei Stellen. Die Fleischportionen sind ein zusätzlicher experimenteller Nahrungstyp innerhalb der 50, keine neue nachwachsende Quelle. Mensch und Tier verbrauchen denselben gezählten Vorrat. Kein automatisches Auffüllen.
- Eine zentrale Wasserstelle mit vereinfachtem unbegrenztem Wasservorrat. Menschen und Tiere können auch von den vier direkt benachbarten Rasterzellen trinken (Uferzugang). Adam und Eva starten an unterschiedlichen Uferzellen mit Blick zum Wasser. Sie entscheiden selbst, ob und wann sie trinken.
- Eine Hauskatze mit eigenen Bedürfnissen, Gesundheit, Bewegungen und individuellem Vertrauen zu beiden Menschen. Berühren und Anbieten von Fleisch sind zwei zusätzliche erlernbare Menschenaktionen. Vertrauen entsteht durch Kontakte; die Katze kann folgen, Nahrung suchen, trinken, ruhen, fliehen oder sterben. Keine automatische Bindung.
- Ein Löwe mit eigenen Bedürfnissen. Er sucht Fleisch und Wasser; bei entsprechendem Hunger kann er auch lokal wahrgenommene ungeschützte Beute verfolgen und angreifen. Treffer schädigen die Modellgesundheit und wirken sich auf die Lernrückmeldung aus. Tiere und Menschen können sterben. Erlegte Beute senkt den Hunger des Löwen, erzeugt aber keine zusätzlichen Vorratsportionen.
- Ein geschützter 4 × 4 m Rückzugsort mit einer engen Öffnung. Rasterbewegungen durch Wände sind blockiert, Sichtlinien werden unterbrochen. Nur Menschen und Katze können den Eingang benutzen; die Löwen-Sperre ist eine ausdrückliche Kollisionsregel, keine Simulation der körperlichen Durchgangsbreite. Die 3D-Ansicht zeigt den Unterschlupf ohne Dach, damit die Bewohner beobachtbar bleiben.
- Die Menschen nehmen Tiere nur lokal wahr (Sicht, nahe aktive Raubtiergeräusche), können den Eingang entdecken und sich merken und müssen eigene Reaktionen erlernen. Die Tierzustände sind für den Beobachter sichtbar, nicht als globale Weltkarte an die Menschen übergeben. V6 erweiterte die Menschen-ML-Modelle auf 24 Handlungen; V7 ergänzt bewusstes Beobachten als 25. Handlung. Explorationsgewichte berücksichtigen sichtbare physische Handlungsmöglichkeiten, ohne Aktionen zu erzwingen; auch nutzlose Aktionen bleiben möglich. Die Bewegungen der Menschen werden gemeinsam aufgelöst, danach werden Katze und Löwe nacheinander aktualisiert.
- Die Tiere nutzen instinktähnliche regelbasierte Verhaltensmodelle, kein eigenes Machine Learning; sie haben unabhängige Körperzustände, aber keine kalibrierte Physiologie. Die prozeduralen 3D-Tiere sind vereinfachte Modelle ohne realistische Ganganimation. Kollisionen zwischen Tieren und Menschen werden als gemeinsame Rasterzelle approximiert; die Tiere können dieselbe Zelle betreten. Die Zeitskalen und Raten sind Laborannahmen, keine zoologischen Messdaten.

Der Live-Bericht speichert Tiere, verbleibende Fleischportionen, tierische Nahrungsaufnahme, Wasser- und Schutzpositionen sowie Kontakte, Angriffe, Vertrauenswerte und Schutzaufenthalte. Das aktuelle Modellformat ist `genesis-feature-q-v8-planning`. V6 und V7 bleiben als historische Testmodelle verfügbar. Alte Lernmodelle werden nicht automatisch übernommen. Im Viewer bleiben die üblichen Kamerasteuerungen erhalten; mit F lässt sich nach der anfänglichen Messung die Beobachtung beschleunigen.

**V6-Validierung ohne Grafik:** Vier unabhängige Welt-Seeds (10000–10003) mit Standard-Lernparametern führten bis zum Tod beider Personen; sie tranken und aßen in unterschiedlichem Maß, 33–39 Portionen blieben übrig. In drei Läufen griff der Löwe Menschen an, in drei Läufen wurde der Schutzbereich von Menschen betreten. Das zeigt, dass die neuen Mechaniken in ungeskripteten Läufen wirksam sind, nicht dass die Menschen zuverlässig überleben oder bereits kausales Verständnis entwickelt haben. Die Grafik wurde in der Linux-Testumgebung ohne Panda3D nicht gerendert.

Die beiden Personen wählen ihre Aktionen vor der gemeinsamen Zustandsaktualisierung. Bewegung in die bisherige Zelle der anderen Person, direkte Platzwechsel und ein gleichzeitiger Anspruch auf dieselbe Zielzelle werden blockiert. Die vereinfachte Wahrnehmung enthält einen horizontalen 120°-Sichtkegel mit 12 m Reichweite sowie nichtsprachliche Signale mit 10 m Hörreichweite. Die Richtung der anderen Person ist nur verfügbar, wenn sie gesehen oder ein Signal empfangen wurde. Neue Aktionen: links/rechts drehen, sich zu einem wahrgenommenen Kontakt ausrichten, ein Signal geben und zwei abstrakte reproduktionsbezogene Angebote aussprechen. Der Empfänger entscheidet unabhängig und kann Signale ignorieren. Es gibt keine automatische gegenseitige Annäherung, kein vorgegebenes Gespräch und keinen erzwungenen Kontakt. Die Vorgänge werden mit Handzeichen sowie als Beobachtertext dargestellt; Hören ist bislang modelliert, nicht als tatsächliche Tonwelle oder Sprachausgabe gerendert.

### Wahrnehmung, Ortsgedächtnis und Körperzeit (V4)

Lose Grundnahrung und Wasser können im gleichen 120°-Sichtkegel bis 12 m entfernt wahrgenommen werden. In höchstens 4 m Entfernung liefert Geruch zusätzlich einen groben Richtungshinweis auf vorhandene Nahrung, auch hinter dem Betrachter; Entfernung und genaue Koordinaten werden dabei nicht mitgeteilt. Wasser hat keinen Geruchshinweis. Die Bots erhalten keine vollständige Weltkarte. Jeder Körper besitzt sein eigenes, zunächst leeres Ortsgedächtnis für gesehene oder betretene Rasterzellen. Beobachtete Wasserstellen und Nahrungsvorkommen bleiben bekannt, bis eine erneute Beobachtung die Information korrigiert, auch wenn sie gerade außerhalb des Sichtkegels liegen. Der Gedächtnisstand kann daher veraltet sein. Das Gedächtnis und seine zuletzt beobachteten Ressourcen werden im Diagnosebericht gespeichert. Geruch, Positionsgedächtnis und Blickrichtungen sind vereinfachte diskrete Modellierungen, keine Sensorphysik oder pixelbasierte Bildanalyse. Die Ressourcenkategorien und möglichen Handlungen sind angeborene Eingabe-/Ausgabekanäle dieses Labortests; es findet noch keine selbstständige Klassifizierung unbekannter essbarer Pflanzen statt.

Ein Entscheidungsschritt entspricht für den beschleunigten **Körpermodell-Zeitmaßstab** fünf Minuten. Hunger, Durst und Ermüdung steigen behutsamer als in V3; anhaltender starker Durst, Hunger und Erschöpfung schädigen die Gesundheit mit getrennten Raten. Bei ausreichend geringem Mangel kann sich die Gesundheit langsam erholen. Ein höherer Mangel verursacht überproportional stärkere negative Rückmeldung. Es gibt keine automatische Nahrungsaufnahme, keinen Zwang zur Bewegung hin zu Ressourcen und keinen Schutz vor dem Tod. Der Körperzeitmaßstab ist von der 2-m-Rasterbewegung und der 3D-Wiedergabe getrennt; die Parameter sind Testannahmen, keine gemessene Physiologie, reale Tagesabläufe oder kalibrierte Verhaltenssimulation.

### Veränderbare Gegenstände und eigene Experimente (seit V5; historische V5-Konfiguration)

V5 erweitert die gemeinsame Testwelt um **66 einzeln gespeicherte Gegenstände**: 24 Nüsse, sechs Bäume, sechs Fruchtgruppen, 15 Steine und 15 Äste. Die Fruchtgruppen enthalten jeweils drei Portionen; Bäume und Werkzeuggegenstände sind keine Nahrung. Alle Gegenstände besitzen einen persistenten Standort, eine Masse, einen Härteindex und gegebenenfalls Bruch- bzw. Ablöseschwellen und eine Höhe. Getragene, verschobene, gebrochene oder verbrauchte Gegenstände bleiben in ihrem neuen Zustand. Nüsse mit intakter Schale können nicht gegessen werden. An einem Baum angebrachte Früchte sind außerhalb der Greifhöhe am Boden; Klettern oder Ablösen durch einen hinreichenden mechanischen Impuls verändert die Erreichbarkeit. Die frei liegenden 84 Portionen aus V4 erleichtern den Einstieg, garantieren aber kein Überleben.

| Aktion | Bedeutung |
| --- | --- |
| focus_next | Nächsten Gegenstand in der aktuellen Rasterzelle auswählen |
| inspect | Erreichbaren Gegenstand ertasten: grobe Masse-/Härteklasse merken |
| take | Erreichbaren beweglichen Gegenstand greifen (eine Hand) |
| drop | Getragenen Gegenstand loslassen |
| push | Erreichbaren losen Gegenstand in Blickrichtung verschieben |
| strike | Gegen gewähltes erreichbares Objekt schlagen, leerhändig oder mit gehaltenem Gegenstand |
| throw | Gehaltenen Gegenstand in Blickrichtung zur nächsten Rasterzelle werfen |
| climb / descend | Erreichbare kletterbare Struktur erklimmen bzw. absteigen |
| eat | Aufnehmbare lose Nahrung bzw. gehaltenen/ausgewählten erreichbaren Gegenstand essen versuchen |

In V5 wählten die Bots 22 Einzelaktionen selbst; V6 erweiterte diese um zwei Tierinteraktionen; V7 ergänzt die Beobachtungshandlung. Sie erhalten keine Aktion `crack_nut`, keine vorgegebenen Werkzeugrezepte und keine Soll-Lösungen. Bewegungen und Handlungen bleiben diskrete Primitiven; ein Gegenstand muss in der eigenen 2-m-Zelle und in Reichweite sein. Die Sicht liefert nur eine vereinfachte visuelle Kategorie, relative Richtung, Zustandsmerkmale und lokale Auswahl; das eigene Objektgedächtnis hält zuletzt gesehene Positionen fest. Untersuchen liefert grobe Gewichts- bzw. Härteklassen, keine exakten verborgenen Bruchenergien. Die freie Grundnahrung bleibt der bekannte Ressourcentyp aus V4; die zusätzlichen Objektklassen haben anfänglich keine gelernten Aktionswerte. Der neue Lernzustand enthält keine Objekt-ID und ist auf vergleichbare sichtbare Gegenstände übertragbar.

Im Modell wird Stoßenergie mit E = ½mv² und bei Fallenlassen mit mgh abgeschätzt. Die Oberflächenfallbeschleunigung g stammt aus dem vorhandenen Genesis-Physikprofil; sie gilt auch in den Vergleichswelten. Eine Überschreitung der jeweiligen Bruchenergie verändert den Objektzustand; Energieübertragung auf befestigte Früchte kann diese ablösen. Ein Stein ist beispielsweise schwerer als ein Ast, ohne dass seine Nutzung als Werkzeug als KI-Regel hinterlegt wird. Die angenommenen Geschwindigkeiten, Materialwerte, Energieübertragungsanteile und Kletterhöhen sind frei gesetzte Laborparameter, keine validierte Material- oder Kollisionssimulation. Es gibt keine Flugbahnauflösung, vollständige Impulsübertragung, tatsächliche Gelenkphysik oder pixelbasierte Bildanalyse. Das normale Kontinentmodell bleibt unverändert. Pflanzenwachstum, Samen, Lehm, Auftrieb, Wetter, Tierwelt und Werkzeugherstellung durch komplexe Kombinationen folgen später, nicht in diesem Test.

### Erfahrungslernen und Beobachtung (V5)

Die unabhängigen Modelle erweitern das V4-Merkmalslernen um Objekt-, Hand-, Höhen-, Richtung- und Materialmerkmale. Sinnlich wahrgenommene Zustandsänderungen erhalten einen abnehmenden Neugierbonus (pro Aktions-/Wirkungskombination, nicht pro Objekt-ID). Es gibt keinen Sonderbonus für das Knacken einer Nuss, sondern für neue beobachtbare Wirkungen allgemein sowie die gewöhnliche Nahrungsaufnahme. Die Neugierstärke beeinflusst auch die Explorationsrate. Beobachtet ein Bot den anderen in seinem Sichtfeld aus höchstens sechs Metern Entfernung bei einer sichtbaren Objektveränderung, speichert er Handlung und visuellen Kontext. Bei später ähnlichem Kontext kann er die beobachtete Aktion mit geringer Wahrscheinlichkeit häufiger erproben; Q-Gewichte, Hunger, exakte Materialwerte und Ergebnisse aus unsichtbaren Situationen werden nicht übertragen. Wiederholungen eines beobachteten Effekts sind ein Indikator für mögliche Nachahmung, kein Beweis für Absicht oder kausales Verständnis.

Der Beobachter sieht in 3D Bäume, Früchte, Äste, Steine, Nüsse, offene Schalen, gehaltene und bewegte Gegenstände sowie die modellierte Kletterhöhe. Die Objektgeometrien sind bewusst einfache prozedurale Modelle. Es gibt noch keine realistische Greif-, Schlag-, Wurf- oder Kletteranimation; Körper- und Objektpositionen werden sichtbar aktualisiert. Der HUD zeigt Ziel/Hand, verfügbare und eingeschlossene Nahrungsportionen, tatsächliche Inspektionen, geöffnete Nüsse und gegessene Baumfrüchte/Nüsse. Die Diagnoseberichte speichern alle Gegenstandszustände, individuelle Gedächtnisse, Aktionen, beobachtete Demonstrationen und wiederholte Wirkungen. Der Beobachtertext wird nicht als Eingabe an die KI gegeben.

### Drei aktive Grundtriebe

- **Überleben:** Hunger, Durst, Erschöpfung und Gesundheit beeinflussen die Bewertung der Konsequenzen.
- **Neugier:** Ein kleiner, abnehmender intrinsischer Bonus bewertet wenig erprobte Zustands-Aktions-Paare, neue beobachtete Zustände und in V5 neue wahrgenommene Objektwirkungen. Die KI kann weiterhin aus eigenem Antrieb jede verfügbare Aktion erproben.
- **Fortpflanzung:** Die drei Attribute Sexualtrieb, Kinderwunsch und Bindungsbedürfnis beeinflussen nun einen veränderlichen inneren Motivationszustand, die Auswahlwahrscheinlichkeit bei noch nicht erprobten Handlungen und die Bewertung erfolgreicher beidseitiger Entscheidungen. Alle fünf Attributstärken (Überleben, Neugier und die drei Fortpflanzungskomponenten) liegen intern zwischen 0 und 1; beide Testpersonen starten für die Vergleichbarkeit mit jeweils .5. Eine Stärke von 0 liefert keinen entsprechenden Fortpflanzungsanreiz.

Ein Fortpflanzungsangebot ist ein abstrahierter nichtsprachlicher Impuls, kein tatsächlicher Sexualakt. Nähe (bis 3 m) und zwei selbst gewählte übereinstimmende Angebote erlauben die abstrakte Bindungs- bzw. Nachwuchsentscheidung. Alternativ kann ein zuvor abgegebenes, im folgenden Schritt noch gültiges Angebot unabhängig erwidert werden; eine andere Bewegung oder ein widersprechendes Angebot verhindert die Übereinstimmung. Eine einseitige Entscheidung erzeugt keine Belohnung für erfolgreiche Fortpflanzung. Die Motivation wird bei einem passenden beidseitigen Ergebnis reduziert, nicht nur gespeichert. Bei starkem körperlichem Mangel nehmen der zusätzliche soziale Explorationsanreiz und die Belohnung für passende beidseitige Entscheidungen kontinuierlich ab; soziale Entscheidungen bleiben möglich. Es wird keine tatsächliche Schwangerschaft, Geburt, Elternschaft, genetische Vererbung oder Kindersimulation durchgeführt: Die Testpopulation besteht weiterhin aus genau zwei Erwachsenen. Es werden auch keine Aussagen über tatsächliche Gefühle oder Bewusstsein gemacht. Die Parameter, die Dauer physiologischer Zustände, die Sinnesreichweiten und die Handlungskanäle sind bewusst vereinfachte Laborannahmen, keine kalibrierte menschliche Physiologie.

Adam (1,79 m Modellhöhe) und Eva (1,67 m Modellhöhe) beruhen auf den CC0-Kernmodellen von MakeHuman. Die importierten anatomischen Netze verwenden unterschiedlich geformte erwachsene Körper, Gesichter, Ohren, Hände, Augen mit Iris/Pupille, Kopfhaar- und Hautfarben, neutrale Testbekleidung und vereinfachte Gelenkgewichte. Die beiden sichtbaren Modelle haben zusammen 49.120 Dreiecke; zu Laufzeit werden acht Bewegungsphasen, eine neutrale Stellung und eine Handzeichen-Stellung pro Modell vorberechnet. Keine fotorealistische Aufnahme und noch kein vollständiges anatomisches, hautphysikalisches oder dynamisches Kleidungsmodell. Die Kleidung dient ausschließlich als grafische Testoberfläche, nicht als vorgegebene gesellschaftliche Entscheidung. Die mitgelieferten Assets benötigen weder MakeHuman noch einen Internetzugang. Quelle und Reproduktion: [genesis/assets/humans/SOURCES.md](genesis/assets/humans/SOURCES.md).

### Beobachtung und Messung

Jeder 3D-Weltschritt wird einzeln sichtbar (mindestens 0,35 reale Sekunden pro Schritt); die Bewegung dazwischen wird visuell interpoliert. Die 0,35 Sekunden sind das Wiedergabetempo, nicht die beschleunigte Modell-Körperzeit oder eine biologisch kalibrierte Wirklichkeit. Die vergleichbare Anfangsmessung endet nach höchstens 180 tatsächlichen Welt-Zeitschritten oder dem Tod beider Bewohner; im Headless-Test läuft dieselbe Zeitspanne ungebremst. Das kurze Headless-Ergebnis ist keine belastbare Langzeit-Durchsatzmessung wie der alte 50.000-Schritte-Test. Der 3D-Lauf ermittelt die Leistung beim beobachtbaren Tempo und kann abhängig vom Blickwinkel schwanken. Nach der Messung läuft der gleiche Weltzustand unverändert weiter. Der Benutzer kann vorzeitig pausieren (dadurch wird eine laufende Messung abgeschlossen), danach fortsetzen und beliebig lange zuschauen, solange mindestens eine Person lebt.

| Taste | Funktion |
| --- | --- |
| 1 | Adam in Nahansicht |
| 2 | Eva in Nahansicht |
| Home | Gemeinsames Feld |
| Mausrad | Näher heran / weiter weg in Nahansicht |
| Pfeil links / rechts | Kamera um die ausgewählte Person drehen |
| Leertaste | Beobachtung pausieren/fortsetzen, kein Weltreset |
| F | Nach der Anfangsmessung Wiedergabetempo umschalten: 0,35 / 0,10 / 0,03 Sekunden oder ein Schritt pro Frame |
| Esc | Viewer beenden |

Die HUD-Zeilen zeigen die aktuell ausgeführte Aktion, Hunger, Durst, Erschöpfung, Gesundheit, Neugier, die drei Fortpflanzungskomponenten sowie gesehenen/gehörten Kontakt. Neu sind die wahrgenommenen oder erinnerten Richtungen zu Nahrung und Wasser, die Anzahl tatsächlich gegessener Portionen und erfolgreicher Trinkvorgänge, bekannte Rasterzellen und die beschleunigte Körperzeit. Die Ereignisanzeige protokolliert auch erfolgreiche Nahrungs- und Wasseraufnahme. Der Bericht unterscheidet Aktionsversuche von tatsächlichem Ressourcenverbrauch. Die Beobachteranzeige fließt nicht als zusätzliche Information in die KI ein.

V4 ersetzt das isolierte tabellarische Q-Learning durch eine lineare Aktionswert-Näherung mit wiederverwendbaren Merkmalen (z.B. Hunger, Durst, vorhandene Ressourcen und relative Richtung einer Bewegung zum wahrgenommenen Objekt). Alle Merkmalsgewichte beginnen bei null. Belohnungssignale entstehen nur durch simulierte körperliche Konsequenzen, Neugier und beidseitige abstrakte Entscheidungen; es existieren weder vortrainierte Gewichte noch feste Regeln für das Anlaufen einer Nahrungsquelle. Rotationsinvariante Bewegungsmerkmale erlauben die Übertragung von Erfahrungen auf neue Richtungen. Kurzzeitige Eligibility Traces (Watkins-artige Q-Learning-Spuren, bei nicht-gierigen Aktionen gelöscht) helfen, Konsequenzen auch mit unmittelbar vorhergehenden Handlungen zu verbinden. Die Gewichte und Explorationsprozesse bleiben je Person unabhängig. Diese einfache Funktionsapproximation garantiert kein Lernen einer optimalen Strategie.

Nach der anfänglichen Messung werden in **separaten, nicht dargestellten** Laborumwelten jeweils zwölf Kontrollläufe über höchstens 1.200 Entscheidungen (100 Stunden auf der beschleunigten Körperuhr) auf neuen Layouts durchgeführt. Bei der strengen Kontrollauswertung sind die Q-Gewichte eingefroren und die zusätzliche zufällige Exploration deaktiviert; bei gleichwertigen Aktionen wird weiterhin zufällig entschieden. Das Ortsgedächtnis ist bei jedem Kontrolllauf zunächst leer. Die Auswertung misst frühe Übertragbarkeit, nicht das weitere Lernen der lebenden Beobachtungspersonen. V8 friert zusätzlich die erlernten Handlungseffekte ein; neue Probeziele sind deaktiviert. Die kurze 180-Schritte-Messung liefert keine ausgereifte Politik; ein eingefrorener Agent kann in dieser Prüfung schlechter abschneiden als eine noch untrainierte zufällige Referenz. Im laufenden Versuch lernt er dagegen weiter. Die Kontrollwelten verändern weder die beobachtete Welt noch die beiden Lernmodelle und sind keine Wiedergeburt. Ältere Modellschemata sind nicht mit V8 kompatibel; V8 speichert ein eigenes Modellschema. Ein einzelner Versuch wird nicht als Beweis für allgemeine Lernfähigkeit ausgegeben.

**Historische V5-Validierung ohne Grafik (nicht V6):** Die fest initialisierten Vergleichsversuche über je 2.400 Schritte mit Welt-Seeds 10000–10003 und Agenten-Seeds 1729/2718 vergleichen jeweils acht Personen pro Neugierstärke. Die mittlere Neugierstärke 0,5 ist der normale 3D-Startwert. Der Langzeittest und die Vergleichswerte sind Diagnoseergebnisse, keine erzwungenen Ziele. Hohe Neugier kann zu mehr Objektentdeckungen führen, zugleich aber Überleben erschweren. Eine Nussöffnung allein beweist keine gezielte Absicht und kein allgemeines physikalisches Verständnis.

Reproduzierte Messwerte (vier Welt-Seeds je Gruppe, jeweils acht Personen, kein Zurücksetzen innerhalb des Laufes):

| Neugier | Inspektionen | Geöffnete Nüsse | Baumfrüchte gegessen | Klettervorgänge | Nach 2.400 Schritten lebend |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0,0 | 68 | 0 | 5 | 10 | 3/8 |
| 0,5 | 90 | 1 | 2 | 20 | 5/8 |
| 1,0 | 101 | 9 | 6 | 30 | 4/8 |

Der historische V5-Standardlauf (Seed 10000, Neugier 0,5) ergab nach 8.000 Schritten: beide lebend bei 100 % Modellgesundheit, 30 der 126 Portionen übrig, fünf Nüsse geöffnet (eine mit gehaltenem Gegenstand, vier durch Wurf), vier Nüsse und acht Baumfrüchte gegessen, 21 Klettervorgänge. Zusammen legten beide 493 Rasterbewegungen mit gehaltenem Gegenstand zurück. Der strenge eingefrorene Test nach der separaten ersten Messung von 180 Schritten endete dagegen für beide mit 0/12 überlebten Kontrollläufen. Die in der lebenden Welt laufenden Lernupdates sind daher wesentlich; eine universelle Lösungsfähigkeit wird nicht behauptet. Die wenigen Seeds sind keine repräsentative Statistik.

Messgrößen: Prozess-CPU-Zeit, reale Laufzeit, tatsächliche Entscheidungen pro Sekunde, CPU-Zeit im Hauptthread während der einzelnen Bot-Schritte und separat während der gemeinsamen Weltaktualisierung, Prozess-RAM (Windows Working Set bzw. Linux RSS), Prozess-RAM-Spitzenwert, Anzahl beobachteter Zustände, erprobter Zustands-Aktions-Paare und erlernter Merkmalsgewichte, Größe der gespeicherten Modelle. Der 3D-Test erfasst zusätzlich Bildrate, Frame-Zeiten (einschließlich 95. Perzentil), Fensterauflösung, Treiberbezeichnung und die Modell-Dreieckszahlen. Die Bildrate ist die gemessene Rate der Render-Schleife; sie ist keine direkte Messung der GPU-Auslastung oder des VRAM. Die Grafikinitialisierung wird beim RAM-Anfangswert berücksichtigt, liegt aber außerhalb der zeitlich gemessenen Trainingsphase. Es wird kein künstliches FPS-Limit angefordert; Treiber oder Fensterverwaltung können trotzdem begrenzen. Unter Windows können GPU-Auslastung und dedizierter/gemeinsamer GPU-Speicher zusätzlich im Task-Manager verfolgt werden.

Seit V21 schreiben alle Messungen in getrennte Laufordner unter `output/life-test/headless/` oder `output/life-test/3d/`: `run.json`, `report.json`, `adam-model.json`, `eva-model.json`. Beim Verlassen des Viewers werden zusätzlich der letzte beobachtete Zustand und die Kontaktstatistik in der Datei `observation.json` des jeweiligen Laufordners gespeichert. Die Modell-Dateien enthalten die Gewichte am Ende der anfänglichen Messung; der Live-Beobachtungsbericht erfasst den späteren Körper- und Gedächtnisstand beim Schließen. Dabei werden zusätzlich `adam-live-model.json` und `eva-live-model.json` mit dem letzten Lernstand gespeichert. Der Körperbericht enthält auch die kumulierten ungekappten Gesundheitsschäden nach Hunger, Durst und Ermüdung (nicht notwendigerweise die alleinige Todesursache). Diese Dateien sind Diagnose-Snapshots, noch keine wiederladbaren Weltstände. Die native Kontinentansicht und der Universe Simulator bleiben unverändert.

Quellen: [Watkins & Dayan (1992), Q-learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html); [Keramati & Gutkin (2014), Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/); [MakeHuman CC0-Kernassets](https://static.makehumancommunity.org/about/license.html); [Panda3D](https://docs.panda3d.org/1.10/python/). Der konkrete Benchmark, Körperparameter und Neugierbonus sind eigene vereinfachte Implementierungen.

Tests: `python -m unittest discover -s tests -v`. Der optionale Grafiktest benötigt unter Linux Panda3D mit EGL (`GENESIS_RENDER_TESTS=1`).
