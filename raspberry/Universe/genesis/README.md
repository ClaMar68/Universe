# Genesis Raspberry 1.3

Eigenständige Linux-/ARM64-Ausgabe von Genesis Population 1.12 für Raspberry Pi 5 mit 8 GB RAM. Die Ausgabe unter `Genesis/` bleibt ein eigenständiges Windows-Projekt. Welt, 22 unabhängige Lernagenten, Flora, Fauna, Naturgesetze, Materialien, Wassertransport und Lernverfahren entsprechen Population 1.12 unter Windows. Beide Editionen enthalten dieselben Rechenoptimierungen; der Raspberry behält seine eigenen Grafikeinstellungen und Energieverwaltung.

## Voraussetzungen

Raspberry Pi OS 64 Bit mit Desktop und funktionierendem OpenGL-Treiber (für 3D), Python 3.10 oder höher, NumPy und Panda3D 1.10.16. Die Installation verwendet eine eigene virtuelle Python-Umgebung; eine vorhandene `.venv` im Zielverzeichnis wird weiterverwendet.

```bash
uname -m
python3 --version
sudo apt install -y git python3-venv libgl1 libegl1 libglx-mesa0 mesa-utils
```

Die Architektur soll `aarch64` sein. Hardwarebeschleunigung und Leistung müssen auf dem konkreten Pi geprüft werden.

## Erstinstallation

```bash
git clone --depth 1 --filter=blob:none --sparse --single-branch --branch main https://github.com/ClaMar68/Universe.git "$HOME/Universe-source"
git -C "$HOME/Universe-source" sparse-checkout set raspberry/Universe/genesis
bash "$HOME/Universe-source/raspberry/Universe/genesis/install.sh"
```

Bei Benutzer `raspi` ist der Programmpfad `/home/raspi/Universe/genesis`. Der Quellcode wird separat unter `$HOME/Universe-source` gehalten. Die Installation übernimmt die Programmdateien, Modelle, Tests und fehlende Standardkonfigurationen. Vorhandene Konfigurationsdateien, Simulationsergebnisse und die virtuelle Umgebung bleiben erhalten. Laufende Programme vor einem Update beenden.

## Grafik prüfen und starten

Im Terminal der grafischen Raspberry-Desktop-Sitzung:

```bash
cd "$HOME/Universe/genesis"
./start.sh --check-graphics
./start.sh --population --days 730 --seed 20334247
```

Der Grafiktest prüft OpenGL und kompiliert die fünf Umgebung-/Hautshader. Software-Rendering wird als Warnung gemeldet. Die Grafik läuft zunächst mit 1280 × 720, maximal 30 FPS im Normalbetrieb und mit der vorhandenen Begrenzung auf 15 FPS im beschleunigten Modus. Die Berechnung läuft wie unter Windows getrennt vom Grafikprozess. Es werden keine Simulationsschritte ausgelassen, um eine höhere Geschwindigkeit vorzutäuschen.

Leertaste startet/pausiert; F erhöht das Zeittempo, 0 stellt Echtzeit ein; J wechselt zur nächsten lebenden Person, V zur freien Beobachtung. F9 schaltet die 3D-Grafik aus/ein, ohne die Simulation zu unterbrechen. Minimieren oder Bildschirm-Standby via X11 DPMS schaltet die Grafik automatisch aus, wenn die Sitzung entsprechende Signale unterstützt. ESC beendet das Fenster und speichert den Beobachtungsbericht. `--days` begrenzt die simulierte Dauer, `--seed` erlaubt wiederholbare Startbedingungen.

## Ohne Grafik starten

```bash
cd "$HOME/Universe/genesis"
./start.sh --population --no-open --days 730 --seed 20334247
```

Dies berechnet eine eigene Simulation ohne 3D-Fenster. Ergebnisse stehen unter `output/`. Ein nachträgliches Verbinden eines grafischen Beobachters mit einem laufenden Headless-Prozess, ein Netzbetrieb über beide Pis und das Fortsetzen eines vollständig gespeicherten KI-Zustandes sind noch nicht implementiert.

## Aktualisieren

```bash
git -C "$HOME/Universe-source" pull --ff-only origin main
bash "$HOME/Universe-source/raspberry/Universe/genesis/install.sh"
```

Weitere Informationen zur Simulation: [POPULATION.md](POPULATION.md).

Quellen: [Panda3D 1.10.16](https://pypi.org/project/Panda3D/1.10.16/), [Panda3D Konfiguration](https://docs.panda3d.org/1.10/python/programming/configuration/configuring-panda3d), [Genesis Population 1.10.2 (Ausgangsstand)](https://github.com/ClaMar68/Universe/commit/3879800f12859abbf5a0162ecb71dda65ecb65bd).
