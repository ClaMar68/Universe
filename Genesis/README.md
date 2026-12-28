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
