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

## Adam und Eva – dauerhafte gemeinsame Testwelt, Version 4

Aus dem Verzeichnis `Genesis`:

```powershell
..\.venv\Scripts\python.exe -m genesis --life-test --no-open
..\.venv\Scripts\python.exe -m genesis --life-test
```

Der erste Lauf misst KI und Testwelt im Python-Prozess; der zweite startet den nativen Panda3D-Viewer mit zwei detaillierten Erwachsenenmodellen in **einem gemeinsamen 18 × 18 m Testfeld**. Die beiden KI-Modelle, Besuchszähler, Körperzustände und Zufallszahlengeneratoren sind unabhängig. Beide erleben dieselbe Testwelt. Sie beginnen für diesen Kontaktversuch in Sichtweite; danach steuert ausschließlich ihre eigene KI die Entscheidungen. Bestehende Nahrung (126 Portionen aus 18 Vorkommen) wird aus demselben endlichen Versorgungsvorrat verbraucht. Verbrauchte Portionen bleiben verschwunden, auch nach dem Ende eines Kontrollzeitraums, bei Tod eines Bewohners oder nach Ende der Leistungsmessung. **Die laufende Welt wird nie automatisch ersetzt oder aufgefüllt.** Wenn beide sterben, bleiben ihr letzter Zustand und das verbliebene Essen erhalten. Nur ein bewusst neuer Programmstart erzeugt einen neuen Versuch. Wasserstellen sind in diesem Test weiterhin eine vereinfachte unbegrenzte Quelle; Wachstum und Wasserkreislauf sind nicht simuliert.

Die beiden Personen wählen ihre Aktionen vor der gemeinsamen Zustandsaktualisierung. Bewegung in die bisherige Zelle der anderen Person, direkte Platzwechsel und ein gleichzeitiger Anspruch auf dieselbe Zielzelle werden blockiert. Die vereinfachte Wahrnehmung enthält einen horizontalen 120°-Sichtkegel mit 12 m Reichweite sowie nichtsprachliche Signale mit 10 m Hörreichweite. Die Richtung der anderen Person ist nur verfügbar, wenn sie gesehen oder ein Signal empfangen wurde. Neue Aktionen: links/rechts drehen, sich zu einem wahrgenommenen Kontakt ausrichten, ein Signal geben und zwei abstrakte reproduktionsbezogene Angebote aussprechen. Der Empfänger entscheidet unabhängig und kann Signale ignorieren. Es gibt keine automatische gegenseitige Annäherung, kein vorgegebenes Gespräch und keinen erzwungenen Kontakt. Die Vorgänge werden mit Handzeichen sowie als Beobachtertext dargestellt; Hören ist bislang modelliert, nicht als tatsächliche Tonwelle oder Sprachausgabe gerendert.

### Wahrnehmung, Ortsgedächtnis und Körperzeit (V4)

Nahrung und Wasser können im gleichen 120°-Sichtkegel bis 12 m entfernt wahrgenommen werden. In höchstens 4 m Entfernung liefert Geruch zusätzlich einen groben Richtungshinweis auf vorhandene Nahrung, auch hinter dem Betrachter; Entfernung und genaue Koordinaten werden dabei nicht mitgeteilt. Wasser hat keinen Geruchshinweis. Die Bots erhalten keine vollständige Weltkarte. Jeder Körper besitzt sein eigenes, zunächst leeres Ortsgedächtnis für gesehene oder betretene Rasterzellen. Beobachtete Wasserstellen und Nahrungsvorkommen bleiben bekannt, bis eine erneute Beobachtung die Information korrigiert, auch wenn sie gerade außerhalb des Sichtkegels liegen. Der Gedächtnisstand kann daher veraltet sein. Das Gedächtnis und seine zuletzt beobachteten Ressourcen werden im Diagnosebericht gespeichert. Geruch, Positionsgedächtnis und Blickrichtungen sind vereinfachte diskrete Modellierungen, keine Sensorphysik oder pixelbasierte Bildanalyse. Die Ressourcenkategorien und möglichen Handlungen sind angeborene Eingabe-/Ausgabekanäle dieses Labortests; es findet noch keine selbstständige Klassifizierung unbekannter essbarer Pflanzen statt.

Ein Entscheidungsschritt entspricht für den beschleunigten **Körpermodell-Zeitmaßstab** fünf Minuten. Hunger, Durst und Ermüdung steigen behutsamer als in V3; anhaltender starker Durst, Hunger und Erschöpfung schädigen die Gesundheit mit getrennten Raten. Bei ausreichend geringem Mangel kann sich die Gesundheit langsam erholen. Ein höherer Mangel verursacht überproportional stärkere negative Rückmeldung. Es gibt keine automatische Nahrungsaufnahme, keinen Zwang zur Bewegung hin zu Ressourcen und keinen Schutz vor dem Tod. Der Körperzeitmaßstab ist von der 2-m-Rasterbewegung und der 3D-Wiedergabe getrennt; die Parameter sind Testannahmen, keine gemessene Physiologie, reale Tagesabläufe oder kalibrierte Verhaltenssimulation.

### Drei aktive Grundtriebe

- **Überleben:** Hunger, Durst, Erschöpfung und Gesundheit beeinflussen die Bewertung der Konsequenzen.
- **Neugier:** Ein kleiner, abnehmender intrinsischer Bonus bewertet wenig erprobte Zustands-Aktions-Paare und neue beobachtete Zustände. Die KI kann weiterhin aus eigenem Antrieb jede verfügbare Aktion erproben.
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
| Esc | Viewer beenden |

Die HUD-Zeilen zeigen die aktuell ausgeführte Aktion, Hunger, Durst, Erschöpfung, Gesundheit, Neugier, die drei Fortpflanzungskomponenten sowie gesehenen/gehörten Kontakt. Neu sind die wahrgenommenen oder erinnerten Richtungen zu Nahrung und Wasser, die Anzahl tatsächlich gegessener Portionen und erfolgreicher Trinkvorgänge, bekannte Rasterzellen und die beschleunigte Körperzeit. Die Ereignisanzeige protokolliert auch erfolgreiche Nahrungs- und Wasseraufnahme. Der Bericht unterscheidet Aktionsversuche von tatsächlichem Ressourcenverbrauch. Die Beobachteranzeige fließt nicht als zusätzliche Information in die KI ein.

V4 ersetzt das isolierte tabellarische Q-Learning durch eine lineare Aktionswert-Näherung mit wiederverwendbaren Merkmalen (z.B. Hunger, Durst, vorhandene Ressourcen und relative Richtung einer Bewegung zum wahrgenommenen Objekt). Alle Merkmalsgewichte beginnen bei null. Belohnungssignale entstehen nur durch simulierte körperliche Konsequenzen, Neugier und beidseitige abstrakte Entscheidungen; es existieren weder vortrainierte Gewichte noch feste Regeln für das Anlaufen einer Nahrungsquelle. Rotationsinvariante Bewegungsmerkmale erlauben die Übertragung von Erfahrungen auf neue Richtungen. Kurzzeitige Eligibility Traces (Watkins-artige Q-Learning-Spuren, bei nicht-gierigen Aktionen gelöscht) helfen, Konsequenzen auch mit unmittelbar vorhergehenden Handlungen zu verbinden. Die Gewichte und Explorationsprozesse bleiben je Person unabhängig. Diese einfache Funktionsapproximation garantiert kein Lernen einer optimalen Strategie.

Nach der anfänglichen Messung werden in **separaten, nicht dargestellten** Laborumwelten jeweils zwölf Kontrollläufe über höchstens 1.200 Entscheidungen (100 Stunden auf der beschleunigten Körperuhr) auf neuen Layouts durchgeführt. Bei der strengen Kontrollauswertung sind die Q-Gewichte eingefroren und die zusätzliche zufällige Exploration deaktiviert; bei gleichwertigen Aktionen wird weiterhin zufällig entschieden. Das Ortsgedächtnis ist bei jedem Kontrolllauf zunächst leer. Die Auswertung misst frühe Übertragbarkeit, nicht das weitere Lernen der lebenden Beobachtungspersonen. Die kurze 180-Schritte-Messung liefert keine ausgereifte Politik; ein eingefrorener Agent kann in dieser Prüfung schlechter abschneiden als eine noch untrainierte zufällige Referenz. Im laufenden Versuch lernt er dagegen weiter. Die Kontrollwelten verändern weder die beobachtete Welt noch die beiden Lernmodelle und sind keine Wiedergeburt. Das neue Modellschema `genesis-feature-q-v4` ist nicht mit V3 kompatibel. Ein einzelner Versuch wird nicht als Beweis für allgemeine Lernfähigkeit ausgegeben.

**Reproduzierbare V4-Validierung ohne Grafik:** Mit den Welt-Seeds 10000–10007 und den festen Agenten-Seeds 1729/2718 lebten nach 1.200 kontinuierlichen Schritten alle 16 lernenden Personen (durchschnittliche Modellgesundheit 92,0 %); im gleich initialisierten untrainierten Vergleich mit dauerhaft zufälliger, motivationsgewichteter Aktionsauswahl ohne Lernupdates waren es 15 von 16 (50,3 %). Eine lernende Person hatte noch keine Nahrungsportion gegessen. Der längere Standardlauf (Seed 10000) endete nach 8.943 gemeinsamen Schritten, nachdem Adam 62 und Eva 64 Portionen gegessen hatten und beide ohne verbleibende Nahrung gestorben waren. Die strenge eingefrorene Kontrollauswertung nach 180 Schritten verlief dagegen bei beiden mit 0/12 überlebten Versuchen; nach 2.400 tatsächlichen Lernschritten waren es 11/12 (Adam) und 9/12 (Eva). Diese Stichprobe belegt eine Verbesserung in den getesteten Bedingungen, keine universelle Überlebensfähigkeit; die langsamere Körperzeit allein erleichtert bereits das Überleben gegenüber V3. Kein Messwert wurde als Zielwert oder Aktion in der KI hinterlegt.

Messgrößen: Prozess-CPU-Zeit, reale Laufzeit, tatsächliche Entscheidungen pro Sekunde, CPU-Zeit im Hauptthread während der einzelnen Bot-Schritte und separat während der gemeinsamen Weltaktualisierung, Prozess-RAM (Windows Working Set bzw. Linux RSS), Prozess-RAM-Spitzenwert, Anzahl beobachteter Zustände, erprobter Zustands-Aktions-Paare und erlernter Merkmalsgewichte, Größe der gespeicherten Modelle. Der 3D-Test erfasst zusätzlich Bildrate, Frame-Zeiten (einschließlich 95. Perzentil), Fensterauflösung, Treiberbezeichnung und die Modell-Dreieckszahlen. Die Bildrate ist die gemessene Rate der Render-Schleife; sie ist keine direkte Messung der GPU-Auslastung oder des VRAM. Die Grafikinitialisierung wird beim RAM-Anfangswert berücksichtigt, liegt aber außerhalb der zeitlich gemessenen Trainingsphase. Es wird kein künstliches FPS-Limit angefordert; Treiber oder Fensterverwaltung können trotzdem begrenzen. Unter Windows können GPU-Auslastung und dedizierter/gemeinsamer GPU-Speicher zusätzlich im Task-Manager verfolgt werden.

Die jeweils letzten abgeschlossenen Messungen schreiben separate Dateien in `output/life-test/headless/` und `output/life-test/3d/`: `report.json`, `adam-model.json`, `eva-model.json`. Beim Verlassen des Viewers werden zusätzlich der letzte beobachtete Zustand und die Kontaktstatistik in `output/life-test/3d/observation.json` gespeichert. Die Modell-Dateien enthalten die Gewichte am Ende der anfänglichen Messung; der Live-Beobachtungsbericht erfasst den späteren Körper- und Gedächtnisstand beim Schließen. Dabei werden zusätzlich `adam-live-model.json` und `eva-live-model.json` mit dem letzten Lernstand gespeichert. Der Körperbericht enthält auch die kumulierten ungekappten Gesundheitsschäden nach Hunger, Durst und Ermüdung (nicht notwendigerweise die alleinige Todesursache). Diese Dateien sind Diagnose-Snapshots, noch keine wiederladbaren Weltstände. Die native Kontinentansicht und der Universe Simulator bleiben unverändert.

Quellen: [Watkins & Dayan (1992), Q-learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html); [Keramati & Gutkin (2014), Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/); [MakeHuman CC0-Kernassets](https://static.makehumancommunity.org/about/license.html); [Panda3D](https://docs.panda3d.org/1.10/python/). Der konkrete Benchmark, Körperparameter und Neugierbonus sind eigene vereinfachte Implementierungen.

Tests: `python -m unittest discover -s tests -v`. Der optionale Grafiktest benötigt unter Linux Panda3D mit EGL (`GENESIS_RENDER_TESTS=1`).
