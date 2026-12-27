from dataclasses import dataclass

import numpy as np

from universe.astronomy.extras import scalar
from universe.astronomy.physical import PHYSICAL_BODIES
from universe.astronomy.satellites import SATELLITES
from universe.astronomy.nebulae import NEBULAE
from universe.astronomy.international import compare_planet, EU_REFERENCE, MARS_REFERENCE
from universe.navigation.travel import ASTRONOMICAL_UNIT_M as AU, LIGHT_YEAR_M as LY


@dataclass(frozen=True)
class ObjectInfo:
    name: str
    category: str
    status: str
    description: str
    facts: tuple[str, ...]
    sources: tuple[str, ...]


MAJOR_DESCRIPTIONS = {
    "sun": "The star that supplies most of the Solar System's mass and visible light.",
    "mercury": "Rocky inner planet with a heavily cratered surface.",
    "venus": "Rocky planet hidden beneath dense clouds in visible light.",
    "earth": "Rocky planet with liquid surface oceans and a nitrogen-oxygen atmosphere.",
    "mars": "Rocky planet with a thin atmosphere and iron-rich surface dust.",
    "jupiter": "Gas giant with atmospheric bands and storms.",
    "saturn": "Gas giant surrounded by rings of ice-rich material.",
    "uranus": "Ice giant with a strongly tilted rotation axis.",
    "neptune": "Ice giant with a dynamic atmosphere.",
    "moon": "Earth's natural satellite, with cratered highlands and dark volcanic plains.",
    "pluto": "Dwarf planet in the Kuiper belt with a volatile-ice surface.",
}


def object_info(view, kind, key):
    if kind == "major":
        body = PHYSICAL_BODIES[key]
        category = "Star" if key == "sun" else "Moon" if key == "moon" or key in SATELLITES else "Dwarf planet" if key == "pluto" else "Planet"
        facts = [f"Mean/model radius: {body.radius_m.value/1000:,.5g} km"]
        if body.mass_kg is not None:
            facts.append(f"Mass: {body.mass_kg.value:.4g} kg")
        facts.append(f"Model rotation period: {body.rotation.period_seconds/3600:,.4g} h")
        sources = [body.radius_m.provenance.reference]
        if key in SATELLITES:
            sat = SATELLITES[key]
            facts.extend((f"Parent: {sat.parent.title()}", f"Mean orbital period: {sat.period_days:.5g} d"))
            sources.append("https://ssd.jpl.nasa.gov/sats/elem/sep.html")
        state = getattr(view,"states",{}).get(key)
        if state is not None:
            facts.append("Position: "+state.provenance.source)
            sources.append(state.provenance.reference)
        comparison = getattr(view,"international_comparison",None)
        if comparison:
            rows = [r for r in comparison.get("comparisons",[]) if r.get("body")==key]
            if rows:
                spread = max(r["sun_relative_difference_m"] for r in rows)/1000.
                facts.append(f"Heliocentric model spread {spread:,.4g} km ({comparison['utc'][:16]}Z; not error bound)")
                sources.extend(comparison.get("sources",{}).values())
        surface = getattr(view,"surface_sources",{}).get(key)
        if surface:
            facts.append("Surface: "+surface)
            if "Tianwen-1" in surface:
                sources.append(MARS_REFERENCE)
        if key == "moon":
            facts.append("Chandrayaan-1 (ISRO/NASA): surface mineral hydration detected spectroscopically; not visible color.")
            sources.append("https://science.nasa.gov/mission/chandrayaan-1/")
            sources.append("https://www.isro.gov.in/CHANDRAAYAN.html")
        description = MAJOR_DESCRIPTIONS.get(key, f"Natural satellite of {SATELLITES[key].parent.title()}." if key in SATELLITES else "Solar System body.")
        return ObjectInfo(key.title(),category,"OBSERVED | MODEL EPHEMERIS",description,tuple(facts),tuple(dict.fromkeys(s for s in sources if s)))
    if kind == "minor-object":
        pop = view.minor_population
        comet = pop.known.get(key)
        facts = (f"Orbit a: {pop.a[key]:,.5g} AU | e: {pop.e[key]:.4g}",
                 f"Model nucleus radius: {pop.radius[key]/1000:.4g} km")
        if comet:
            return ObjectInfo(comet.name,"Comet","OBSERVED | MODEL SHAPE",
                "Icy nucleus; activity depends on solar heating. " + pop.orbit_detail(key,view.galaxy_epoch),
                facts,(comet.source,"https://ssd.jpl.nasa.gov/horizons/"))
        return ObjectInfo(pop.name(key),pop.spec(key).label,"SIMULATED SAMPLE",
            "Statistical population sample, not a catalogued individual body.",facts,())
    if kind == "catalog-star":
        star = view.star_catalog.stars[key]
        return ObjectInfo(star.name,"Star","OBSERVED | MODEL STATE",
            "Catalogue astrometry; positions are linearly propagated, not an exact future ephemeris.",
            (f"Parallax: {star.parallax_mas:.5g} mas | epoch: {star.epoch:g}",
             f"Catalogue RA/Dec: {star.ra_deg:.6f} / {star.dec_deg:+.6f} deg",
             f"Model temperature: {star.temperature_k:,.4g} K",
             f"{'Model' if star.model_radius else 'Catalogue'} radius: {star.radius_solar:.4g} solar radii"),
            (star.source,))
    if kind == "model-star":
        model = view.galaxy_model
        return ObjectInfo(model.name(key),"Star","SIMULATED SAMPLE",
            "Statistical Milky Way population, not a measured individual star.",
            (f"Model effective temperature: {model.temperature_k[key]:,.4g} K",),())
    if kind == "external-object":
        t = view.extras.targets[key]
        if t.scientific_index is not None:
            item = view.extras.scientific_entries[t.scientific_index]
            return ObjectInfo(item.name,item.category,item.status,item.description,item.facts,item.sources)
        facts = []
        sources = [t.source]
        if t.mode == "waypoint":
            facts.append("Host waypoint only; planet orbit not known.")
        if not t.available:
            facts.append("No usable distance; no flight target.")
        if t.radius_m > 0 and t.category != "Black holes":
            radius = f"{t.radius_m/LY:.4g} ly" if t.radius_m >= LY else f"{t.radius_m/1000:,.4g} km"
            facts.append(f"{'Model' if t.radius_model else 'Catalogue'} radius/extent: {radius}")
        if t.category == "Black holes":
            facts.append(f"Modeled shadow radius: {t.radius_m/1000:,.4g} km")
            if t.mass is not None:
                facts.append(f"Estimated mass: {t.mass:,.4g} solar masses")
        if t.orbit is not None:
            facts.append(f"Model orbit a: {t.orbit.a_m/AU:.4g} AU | e: {t.orbit.eccentricity:.4g}")
        if t.period is not None:
            facts.append(f"Period: {t.period*86400:.5g} s" if t.period < .01 else f"Period: {t.period:.5g} d")
        if key < view.extras.n_exoplanets and t.category == "Exoplanets":
            row = view.extras.rows[key]
            facts.insert(0,"Host: "+row["hostname"])
            mass = scalar(row,"pl_bmasse",positive=True)
            if mass is not None:
                facts.append(f"Catalogue mass estimate: {mass:.4g} Earth masses")
            match = compare_planet(row,view.extras.eu_catalog)
            if match:
                sources.append(EU_REFERENCE)
                facts.append("Exoplanet.eu: unique name match; NASA values retained.")
                for field in match["comparisons"]:
                    facts.append(f"{field['field']} NASA / EU: {field['nasa']:.6g} / {field['eu']:.6g} {field['unit']}")
                facts.append("Catalogue differences are not independent error bars.")
        return ObjectInfo(t.name,t.category,"OBSERVED | MODEL APPROXIMATION",t.detail,tuple(facts),tuple(sources))
    if kind == "nebula":
        n = NEBULAE[key]
        return ObjectInfo(n.name,"Emission nebula","OBSERVED | MODEL VOLUME",
            "Ionized gas and dust; the rendered density and brightness are illustrative, not measured 3D tomography.",
            (f"Approximate Sun distance: {n.distance_ly:g} ly",f"Model extent radius: {n.radius_ly:g} ly"),(n.source,))
    return None
