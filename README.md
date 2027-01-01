# Universe & Genesis – wissenschaftlich orientierte Simulationen

**Entwickler und Projektinhaber:** Claus Marseille  
**Kontakt:** [claus@privat-marseille.de](mailto:claus@privat-marseille.de)

Dieses Repository enthält zwei eigenständige, experimentelle Simulationsprojekte. Ihr gemeinsames Ziel ist es, Naturgesetze, beobachtbare Zusammenhänge und die Grenzen der jeweiligen Modelle so nachvollziehbar und realitätsnah wie möglich darzustellen.

Es handelt sich nicht um klassische Computerspiele mit vorgeschriebenen Missionen oder einem vorgegebenen Entwicklungsweg. Beide Simulatoren befinden sich in laufender Entwicklung.

| Projekt | Entwicklungsstand | Plattform |
| --- | --- | --- |
| **Universe Simulator** | Optical V13, internationaler wissenschaftlicher Datenbestand | Windows |
| **Genesis** | Population 1.11 | Windows |
| **Genesis Raspberry** | Raspberry 1.2, Population 1.11 | Raspberry Pi 5 (ARM64/Linux) |

## 1. Universe Simulator – das Universum erforschen

Der Universe Simulator ist eine dreidimensionale Weltraumsimulation, in der der Beobachter ein frei steuerbares Raumschiff durch das Sonnensystem, die Milchstraße und den modellierten astronomischen Raum navigiert.

Das zentrale Ziel ist die Perspektive eines realen Raumschifffensters: Zu sehen sein soll, was aus der jeweiligen Position, Entfernung, Blickrichtung und Belichtung tatsächlich sichtbar sein könnte. Sensoren und Beschriftungen sind zusätzliche Instrumente und können getrennt von der optischen Darstellung eingeschaltet werden.

### Funktionen

- Echtzeitberechnung astronomischer Positionen mit UTC als Zeitbezug sowie einem dokumentierten räumlichen Koordinatensystem.
- Freier Flug in sechs Bewegungsrichtungen, manuelle Steuerung, Trägheitsmodus, relative Zielsteuerung und Autopilot.
- Sonne, Planeten, Pluto, Monde, Asteroiden, Kometen und modellierte Kleinkörperpopulationen.
- Sternenkataloge, Milchstraße, Exoplaneten, Doppelsternsysteme, Sternhaufen, Nebel, kompakte Sterne, Schwarze Löcher, Supernovaüberreste und protoplanetare Scheiben.
- Physikalisch orientierte Winkelgrößen, Beleuchtung, Oberflächen, Saturnringe und drei optische Belichtungsmodi.
- Separates Radar, Zielentfernungen und Geschwindigkeitsanzeigen für Raumschiff, Ziel und Relativbewegung.
- Objektinformationen mit wissenschaftlichen Quellen und Kennzeichnung von Beobachtungen, Modellannahmen und Hypothesen.
- Transparentes Cockpit mit kontrastabhängiger Darstellung vor dunklem Weltraum und hellen Objekten.

Die Impuls- und Warp-Skala dient als Bedienhilfe. Der normale Warp-Regler reicht bis Warp 30 (27.000-fache Lichtgeschwindigkeit nach der gewählten kubischen Skala). Überlichtgeschwindigkeiten sind ausdrücklich ein **fiktives Navigationsmodell** und keine nachgewiesene physikalische Antriebsmöglichkeit.

![Im Simulator gerendertes Cockpit bei Saturn](docs/optical-v10-flight-deck.png)

### Wissenschaftliche Grundlagen und Einschränkungen

Astronomische Objekte bewegen sich in der Zeit; ein frei gewählter universeller Fixpunkt existiert nicht. Positionen und Geschwindigkeiten beziehen sich daher auf definierte Referenzsysteme und Bezugsepochen. Die Simulation verwendet astronomische Kataloge, Ephemeriden und dokumentierte Näherungen. Messunsicherheit, unvollständige Kataloge, numerische Genauigkeit und Modellfehler bleiben bestehen.

Nicht jeder Stern und Kleinkörper ist tatsächlich vermessen. Statistische Populationen, unbekannte Oberflächen, Nebeldichten und vereinfachte Umlaufbahnen sind als Modelle zu verstehen. Die Schwarzlochdarstellung ist keine vollständige relativistische Strahlverfolgung. Kosmologische Expansion, gravitative Zeitdilatation und eine vollständige relativistische Flugdynamik sind derzeit nicht vollständig umgesetzt. Der lokale relativistische Uhrenwert ist eine begrenzte Diagnose für Unterlichtgeschwindigkeit.

### Start unter Windows

Voraussetzungen: Git, Python 3.14 (64 Bit) und ein geeigneter Grafiktreiber. Die Python-Abhängigkeiten stehen in [pyproject.toml](pyproject.toml).

Erstinstallation in einem gewünschten Arbeitsverzeichnis:

```powershell
git clone https://github.com/ClaMar68/Universe.git
Set-Location Universe
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

3D-Simulator aus dem Repository-Hauptverzeichnis starten:

```powershell
cmd.exe /d /c ".venv\Scripts\python.exe -m universe --view 2>&1"
```

Aktuelle astronomische Positionen in der Konsole anzeigen:

```powershell
.\.venv\Scripts\python.exe -m universe
```

Für eine fortlaufend aktualisierte Konsolenausgabe steht der Parameter `--watch` zur Verfügung.

Die Panda3D-Meldung `Known pipe types: wglGraphicsPipe` ist normalerweise eine Startinformation und allein kein Grafikfehler. Der oben verwendete Aufruf über cmd.exe vermeidet ihre missverständliche Darstellung als PowerShell-5.1-Fehler.

### Wichtige Bedienelemente

| Taste | Funktion |
| --- | --- |
| F | Freiflug / Inspektionsansicht |
| Pfeiltasten | Blick- und Flugrichtung |
| W/S, A/D, Q/E | Vorwärts/rückwärts, seitwärts, vertikal |
| Einfg / Entf | Rollen |
| B | Geschwindigkeit in m/s, km/s, c, Impuls oder Warp festlegen |
| G / Umschalt+G | Autopilot / sonnenbeleuchtete Zielansicht |
| Umschalt+C / Umschalt+M | Trägheitsmodus / relative Zielsteuerung |
| Leertaste | Anhalten |
| 0–9 / F1–F6 | Sonne, Planeten, Mond, Pluto und äußere Sonnensystemregionen |
| J / V / Tab | Sternenkatalog / weitere astronomische Objekte / Kometen und Nebel |
| Y | Übersicht der Milchstraße |
| R / Umschalt+R | Radar oder Karte / Radarreichweite |
| X / Z / L | Sensoranzeige / optische Belichtung / Beschriftungen |
| Mausklick / Umschalt+I | Sichtbares Objekt untersuchen / Zielinformationen |
| Umschalt+H / Umschalt+D | Fensteransicht ohne Instrumente / Detailansicht |

### Optionale astronomische Daten

Der Simulator kann mit den enthaltenen Daten offline verwendet werden. Weitere Beobachtungs- und Archivdaten werden bei Bedarf bewusst heruntergeladen, nicht automatisch beim normalen Flug.

```powershell
.\.venv\Scripts\python.exe -m universe --download-stars
.\.venv\Scripts\python.exe -m universe --download-comets
.\.venv\Scripts\python.exe -m universe --download-textures
.\.venv\Scripts\python.exe -m universe --download-international
.\.venv\Scripts\python.exe -m universe --compare-ephemerides
```

Internationale wissenschaftliche Quellen umfassen unter anderem NASA/JPL, ESA/Gaia, den russischen Ephemeridensatz EPM2021, das französische INPOP21a, das chinesische LAMOST und Tianwen-1 sowie japanische JAXA-Daten. Indien wird über die dokumentierten Chandrayaan-Quellen berücksichtigt. Die konkrete Nutzung, Verfügbarkeit, Herkunft und Genauigkeit der Daten ist in der jeweiligen Fachdokumentation beschrieben.

- [Internationale wissenschaftliche Archive, Quellen und Modellgrenzen](docs/international_sources.md)
- [HYG-Sternenkatalog: Herkunft, Namensnennung und Lizenz](src/universe/astronomy/data/HYG_NOTICE.md)
- [Weitere astronomische Kataloge und Quellen](src/universe/astronomy/data/EXTERNAL_SOURCES.md)
- [Architektur und wissenschaftliche Grundregeln](docs/architecture-001.md)
- [3D-Ansicht und Bildquellen](docs/architecture-002-viewer.md)
- [Navigation und äußeres Sonnensystem](docs/architecture-003-navigation.md)
- [Modell des natürlichen Raumschifffensters](docs/architecture-005-natural-window.md)

Die ursprüngliche ausführliche [technische Entwicklungsdokumentation Optical V6–V13](https://github.com/ClaMar68/Universe/blob/5720d531edd6216ab6726999b288c73e1f7637ba/README.md) bleibt als historisches englischsprachiges Archiv erhalten, einschließlich der detaillierten Befehle, Datenquellen und Entwicklungsschritte.

## 2. Genesis – künstliche Evolution und eigenständiges Lernen

Genesis ist ein eigenständiges experimentelles Projekt zur Entwicklung einer künstlichen Population in einer simulierten natürlichen Umwelt. Es untersucht, welche Verhaltensweisen und praktischen Fähigkeiten durch Überlebensbedürfnisse, Neugier, Erfahrung, Lernen und soziale Kontakte entstehen können.

Die zentrale Frage lautet: **Wie entwickelt sich eine Gemeinschaft, wenn ihren Bewohnern kein fertiger technologischer Entwicklungsweg vorgegeben wird?**

### Die simulierte Welt

- Ein natürlicher Kontinent mit Relief, Flüssen, Felshöhlen, Vegetation und verfügbaren Rohstoffen.
- Modellierte Naturgesetze und veränderbare physikalische Referenzprofile.
- Tages- und Nachtzyklus, Jahreszeiten, Wetter, Temperatur, Gewitter und Feuer.
- Tierwelt mit eigenen Verhaltensmodellen, Nahrungsketten und Umweltressourcen.
- Bedürfnisse wie Nahrung, Wasser, Schlaf, körperliche Erholung, Schutz, Neugier und soziale Bindung.
- Individuelles Erfahrungs-, Orts- und Handlungsgedächtnis. Bewohner nehmen nur ihre zugängliche Umgebung wahr; sie erhalten keine vollständige Weltkarte oder fertige Herstellungsrezepte.
- Mögliche Entdeckungen durch eigene Handlungen und beobachtete Wirkungen, etwa Wassertransport, geeignete Gefäße, Werkzeuge, Feuer, Wärme und gemeinschaftliche Nahrungsteilung.

### Entwicklung der Bewohner

Das Experiment begann mit den beiden Lernagenten Adam und Eva in einer gemeinsamen Testumgebung. Nach mehreren Entwicklungsstufen wurde die Population in die größere Kontinentwelt übernommen.

Population 1.11 startet mit 22 eigenständig lernenden Bewohnern: 20 Erwachsenen und zwei Kindern. Jeder besitzt ein eigenes Lernmodell, eigene Bedürfnisse, Erfahrungen und Persönlichkeitsparameter. Die Bewohner beginnen in derselben natürlichen Felshöhle, ohne bereitgestellte Vorräte oder fertige Werkzeuge.

Das langfristige Forschungsziel umfasst darüber hinaus Fortpflanzung, Vererbung, begrenzte Lebensdauer, körperliche Entwicklung und generationenübergreifenden Wissenstransfer. Diese Ziele sind nicht mit einem bereits vollständig umgesetzten biologischen Evolutions- oder Mehrgenerationenmodell gleichzusetzen.

Genesis ist kein Nachweis künstlichen Bewusstseins. Lernen und Entscheidungen werden durch programmierte Modelle ermöglicht und bleiben auf die physikalischen und technischen Möglichkeiten des Simulators begrenzt. Das Experiment soll nicht vorgegebene gesellschaftliche oder technologische Ergebnisse bestätigen, sondern beobachtbare Entwicklungen protokollieren.

### Beobachtung und Auswertung

Der Beobachter kann sich frei durch die 3D-Welt bewegen, einzelnen Bewohnern folgen oder die Gesamtentwicklung betrachten. Die natürliche Umwelt und die Entscheidungen der Lernenden laufen dabei weiter, sofern die Simulation nicht pausiert ist.

Die Population wird anhand von unter anderem folgenden Daten ausgewertet:

- Überlebende, Verstorbene und Todesursachen.
- Entscheidungen, Erfahrungen, Forschungsversuche und reproduzierte Erkenntnisse.
- Erfolgreiche Feuerentzündungen, Werkzeugherstellung und Werkzeugnutzung.
- Wassergewinnung, Transport, Verbrauch und Vorräte.
- Wärmeerzeugung durch Feuer oder Kleidung.
- Gemeinschaftliche Kontakte, Nahrungsteilung und Nachahmung.
- Simulationsleistung, berechnete Zeitschritte und Grafikzustand.

Die Berichte werden lokal als JSON gespeichert. Sie dienen der wissenschaftlich orientierten Auswertung und sind derzeit keine vollständig fortsetzbaren Simulationsspielstände.

### Genesis unter Windows starten

Die Windows-Ausgabe befindet sich im eigenständigen Verzeichnis `Genesis/`. Sie kann die oben eingerichtete Python-Umgebung aus dem Repository-Hauptverzeichnis verwenden.

```powershell
Set-Location Genesis
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --population --days 730 --seed 20334247 2>&1"
```

Für einen reproduzierbaren Leistungstest ohne Grafik:

```powershell
cmd.exe /d /c "..\.venv\Scripts\python.exe -m genesis --population --no-open --days 1 --seed 20334247 2>&1"
```

`--days` begrenzt die Dauer in simulierten Tagen. `--seed` legt den Zufallsstart für vergleichbare Versuche fest.

### Beobachtersteuerung

| Taste | Funktion |
| --- | --- |
| W/A/S/D, Q/E, Pfeiltasten | Freie Bewegung, Flughöhe und Blickrichtung |
| 1 / 2 / Mausklick | Adam / Eva / ausgewählten Bewohner beobachten |
| J | Zum nächsten lebenden Bewohner wechseln |
| V | Freie Beobachteransicht |
| G / C / R | Startgebiet / Höhle / Fluss |
| F | Zeitbeschleunigung umschalten |
| 0 | Echtzeit herstellen |
| N | Einen simulierten Tag vorwärts, anschließend pausieren |
| Leertaste | Pause / Fortsetzen |
| F9 | Grafik-Ruhemodus ein- und ausschalten |
| Esc | Bericht speichern und beenden |

Die eingestellte Zeitbeschleunigung ist ein Sollwert, kein garantierter Durchsatz. Die Welt wird weiterhin in ihren festgelegten Simulationsschritten berechnet.

Unter Windows verhindert Genesis während der aktiven Population-Berechnung vorübergehend den automatischen System-Standby; Bildschirmabschaltung und Grafik-Ruhemodus bleiben zulässig. Beim Pausieren und Beenden wird die Anforderung freigegeben. Ein erzwungener System-Standby unterbricht auch die Simulation.

- [Genesis – ausführliche Projektbeschreibung](Genesis/README.md)
- [Genesis Population – aktueller Entwicklungsstand, Steuerung und wissenschaftliche Grundlagen](Genesis/POPULATION.md)
- [Physikalische Profile und Weltkonfiguration](Genesis/config/)
- [Grundlage für das Windows-Energiemanagement (Microsoft)](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate)

## 3. Genesis auf dem Raspberry Pi

Die separate Linux-Ausgabe ist für den Raspberry Pi 5 mit 8 GB RAM und einem 64-Bit-System vorgesehen. Sie befindet sich in `raspberry/Universe/genesis/`.

Windows und Raspberry verwenden in Population 1.11 denselben Simulationskern. Die Raspberry-Ausgabe ist für ARM64/Linux eingerichtet und besitzt eigene Installations- und Grafikeinstellungen. Die tatsächlich erreichbare Simulationsgeschwindigkeit hängt unter anderem von CPU, Grafiktreiber, Weltzustand und Grafiklast ab.

**Erstinstallation auf dem Raspberry Pi:**

```bash
git clone --depth 1 --filter=blob:none --sparse --single-branch --branch main https://github.com/ClaMar68/Universe.git "$HOME/Universe-source"
git -C "$HOME/Universe-source" sparse-checkout set raspberry/Universe/genesis
bash "$HOME/Universe-source/raspberry/Universe/genesis/install.sh"
```

Der Installer verwendet eine eigene virtuelle Python-Umgebung. Voraussetzungen und benötigte Systempakete stehen in der [Raspberry-Installationsanleitung](raspberry/Universe/genesis/README.md).

Start aus der grafischen Raspberry-Desktop-Sitzung:

```bash
cd "$HOME/Universe/genesis"
./start.sh --population --days 730 --seed 20334247
```

Die Softwareberechnung der 3D-Grafik kann die Leistung erheblich begrenzen. Die Grafikdiagnose `./start.sh --check-graphics` prüft die verfügbaren Funktionen. Mit F9 lässt sich die Darstellung vorübergehend anhalten, ohne den Simulationsprozess zu stoppen.

## 4. Projektstruktur

```text
Universe/
├── src/universe/                 Universe Simulator
├── docs/                         Astronomische Dokumentation und Quellen
├── tests/                        Tests des Universe Simulators
├── Genesis/
│   ├── genesis/                  Simulationskern und 3D-Beobachter
│   ├── config/                   Naturgesetze und Weltkonfiguration
│   ├── tests/                    Genesis-Tests
│   ├── README.md                 Genesis-Projektbeschreibung
│   └── POPULATION.md             Aktueller Population-Entwicklungsstand
└── raspberry/Universe/genesis/  Eigenständige Ausgabe für Raspberry Pi
```

Universe und Genesis sind bewusst getrennte Projekte. Eine spätere Verbindung, etwa wenn die künstliche Population eigenständig mit der Erforschung des Weltraums beginnt, ist eine mögliche zukünftige Erweiterung und derzeit nicht umgesetzt. Web-, Mobil- und Mehrbenutzerbetrieb sind ebenfalls keine derzeit bereitgestellten Funktionen.

## 5. Aktualisierung und Tests

Windows, aus dem Repository-Hauptverzeichnis:

```powershell
cmd.exe /d /c "git pull --ff-only origin main 2>&1"
.\.venv\Scripts\python.exe -m pytest -v
```

Raspberry Pi, bei bereits installierter Ausgabe und beendeter Simulation:

```bash
git -C "$HOME/Universe-source" pull --ff-only origin main
bash "$HOME/Universe-source/raspberry/Universe/genesis/install.sh"
```

Genesis besitzt zusätzlich eigene Unit- und Simulationstests. Die entsprechenden Aufrufe stehen in [Genesis/POPULATION.md](Genesis/POPULATION.md).

## 6. Wissenschaftliche Transparenz und Quellen

Die beiden Projekte sind experimentelle Simulationen, keine zertifizierten wissenschaftlichen Messinstrumente. Quellen, Modellannahmen und bekannte Einschränkungen werden getrennt dokumentiert. Die Realitätstreue wird schrittweise anhand von Beobachtungen, Daten und reproduzierbaren Tests verbessert. Es wird nicht behauptet, unbekannte astronomische oder biologische Gesetzmäßigkeiten tatsächlich entdeckt oder vollständige künstliche Intelligenz beziehungsweise Bewusstsein erzeugt zu haben.

Ausgewählte fachliche Grundlagen:

- [NASA – Sonnensystem](https://science.nasa.gov/solar-system/)
- [ESA – Gaia](https://www.cosmos.esa.int/gaia)
- [Internationale astronomische Archive und Quellenverzeichnis](docs/international_sources.md)
- [Watkins und Dayan – Q-Learning](https://www.gatsby.ucl.ac.uk/~dayan/papers/wd92.html)
- [Keramati und Gutkin – Homeostatic reinforcement learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC4270100/)
- [NOAA – Berechnung des Sonnenstands](https://gml.noaa.gov/grad/solcalc/solareqns.PDF)
- [Genesis – Herkunft der Figurenmodelle und Assets](Genesis/genesis/assets/humans/SOURCES.md)

Die Herkunft und jeweiligen Nutzungsbedingungen externer wissenschaftlicher Daten, Bildmaterialien und Bibliotheken sind in den verlinkten Quellen und Asset-Hinweisen dokumentiert.

## Kontakt

**Claus Marseille** – Entwickler und Projektinhaber von Universe und Genesis

E-Mail: [claus@privat-marseille.de](mailto:claus@privat-marseille.de)

Projekt: [github.com/ClaMar68/Universe](https://github.com/ClaMar68/Universe)
