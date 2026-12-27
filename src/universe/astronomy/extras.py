from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
import csv
import gzip
import math

import numpy as np

from universe.astronomy.international import combined_scientific_entries, load_eu_catalog
from universe.astronomy.stellar_catalog import Star, PARSEC_M, SOLAR_RADIUS_M, sexagesimal
from universe.navigation.travel import ASTRONOMICAL_UNIT_M as AU, LIGHT_YEAR_M as LY

ARCHIVE = "https://exoplanetarchive.ipac.caltech.edu/"
ARCHIVE_PATH = Path(__file__).with_name("data") / "exoplanets_nasa.csv.gz"
EARTH_RADIUS = 6371000.
JUPITER_RADIUS = 69911000.
G = 6.67430e-11
SUN_MASS = 1.98847e30
C = 299792458.
CATEGORIES = ("Exoplanets", "Black holes", "Neutron stars", "Pulsars", "White dwarfs",
              "Brown dwarfs", "Binary systems", "Star clusters", "Supernova remnants", "Protoplanetary disks",
              "Quasars", "Candidates", "Other observations")


def scalar(row, key, *, positive=False):
    try:
        value = float(row.get(key, ""))
        return value if math.isfinite(value) and (not positive or value > 0) else None
    except (TypeError, ValueError):
        return None


def stable_fraction(name):
    return int.from_bytes(sha256(name.encode()).digest()[:8], "big") / 2**64


def load_archive(path=ARCHIVE_PATH):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def direction_basis(ra_deg, dec_deg):
    ra, dec = np.deg2rad([ra_deg, dec_deg])
    sight = np.array([np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)])
    east = np.array([-np.sin(ra), np.cos(ra), 0.])
    north = np.cross(sight, east)
    return sight, east, north


def catalog_location(ra, dec, distance_ly):
    a,d = sexagesimal(ra,dec)
    return direction_basis(a,d)[0]*distance_ly*LY


@dataclass(frozen=True)
class Orbit:
    a_m: float
    period_days: float
    eccentricity: float
    inclination: float
    peri: float
    node: float
    epoch_days: float
    mean_epoch: float
    phase_source: str

    def basis(self, sight, east, north):
        x = east*np.cos(self.node)+north*np.sin(self.node)
        y = (-east*np.sin(self.node)+north*np.cos(self.node))*np.cos(self.inclination)+sight*np.sin(self.inclination)
        return x*np.cos(self.peri)+y*np.sin(self.peri), -x*np.sin(self.peri)+y*np.cos(self.peri)

    def offset(self, days, sight, east, north):
        m = np.remainder(self.mean_epoch+(days-self.epoch_days)*2*np.pi/self.period_days, 2*np.pi)
        e = m if self.eccentricity < .8 else np.pi
        for _ in range(14):
            e -= (e-self.eccentricity*np.sin(e)-m)/(1-self.eccentricity*np.cos(e))
        p,q = self.basis(sight,east,north)
        return self.a_m*((np.cos(e)-self.eccentricity)*p+np.sqrt(1-self.eccentricity**2)*np.sin(e)*q)


def make_orbit(row):
    a = scalar(row,"pl_orbsmax",positive=True)
    period = scalar(row,"pl_orbper",positive=True)
    mass = scalar(row,"st_mass",positive=True)
    notes = []
    if a is None and period and mass:
        a = (G*mass*SUN_MASS*(period*86400/(2*np.pi))**2)**(1/3)/AU
        notes.append("a inferred")
    if period is None and a and mass:
        period = 2*np.pi*np.sqrt((a*AU)**3/(G*mass*SUN_MASS))/86400
        notes.append("period inferred")
    if not a or not period:
        return None
    ecc = scalar(row,"pl_orbeccen")
    if ecc is None or not 0 <= ecc < 1:
        ecc = 0.
        notes.append("circular assumption")
    i = scalar(row,"pl_orbincl")
    if i is None or not 0 <= i <= 180:
        i = 65.
        notes.append("inclination assumed")
    peri = scalar(row,"pl_orblper")
    if peri is None:
        peri = 0.
        if ecc > 0: notes.append("periapsis assumed")
    w = np.deg2rad(peri)
    t = scalar(row,"pl_orbtper")
    transit = scalar(row,"pl_tranmid")
    if t and t > 2e6:
        epoch = t-2451545.
        mean = 0.
        phase = "periapsis epoch extrapolated"
    elif transit and transit > 2e6:
        epoch = transit-2451545.
        true_anomaly = -np.pi/2-w
        eccentric = 2*np.arctan2(np.sqrt(1-ecc)*np.sin(true_anomaly/2),np.sqrt(1+ecc)*np.cos(true_anomaly/2))
        mean = eccentric-ecc*np.sin(eccentric)
        phase = "approx. transit epoch extrapolated"
    else:
        epoch = 0.
        mean = stable_fraction(row["pl_name"])*2*np.pi
        phase = "phase assumed"
    node = stable_fraction(row["hostname"])*2*np.pi
    return Orbit(a*AU,period,ecc,np.deg2rad(i),w,node,epoch,mean,
                 "; ".join([phase,"node assumed",*notes]))


@dataclass(frozen=True)
class Target:
    name: str
    category: str
    radius_m: float
    mode: str
    source: str
    detail: str
    host: int = -1
    orbit: Orbit | None = None
    center: tuple = (0.,0.,0.)
    velocity: tuple = (0.,0.,0.)
    temperature: float = 0.
    absolute_mag: float = 100.
    texture: str = "rock"
    albedo: float = .15
    radius_model: bool = True
    available: bool = True
    aliases: tuple = ()
    inclination: float = 0.
    position_angle: float = 0.
    count: int = 0
    mass: float | None = None
    period: float | None = None
    uncertainty_m: float | None = None
    scientific_index: int | None = None


def make_stars(rows, catalog):
    from scipy.spatial import cKDTree
    existing = catalog.position_j2000_m
    norms = np.linalg.norm(existing,axis=1)
    tree = cKDTree(existing/norms[:,None])
    names = {s.name.casefold():i for i,s in enumerate(catalog.stars)}
    aliases = {"proxima cen":"proxima centauri","barnard's star":"barnard's star",
               "eps eri":"epsilon eridani","alf cen a":"alpha centauri a"}
    hosts = {}
    groups = {}
    for row in rows:
        groups.setdefault(row["hostname"],[]).append(row)
    for name,group in groups.items():
        def score(row):
            return sum(scalar(row,k) is not None for k in ("sy_dist","sy_pmra","sy_pmdec","st_radv","st_teff","st_rad","st_mass","sy_vmag"))
        valid = [r for r in group if scalar(r,"sy_dist",positive=True) and scalar(r,"ra") is not None and scalar(r,"dec") is not None]
        if not valid:
            continue
        r = max(valid,key=score)
        ra,dec,d = (scalar(r,k) for k in ("ra","dec","sy_dist"))
        if not 0<=ra<360 or not -90<=dec<=90:
            continue
        temp = scalar(r,"st_teff",positive=True) or 5772.
        radius = scalar(r,"st_rad",positive=True)
        mag = scalar(r,"sy_vmag")
        if mag is None:
            mag = 4.83-2.5*np.log10(max((radius or 1.)**2*(temp/5772.)**4,1e-12))+5*np.log10(d/10.)
        gaia = r.get("gaia_dr3_id","").strip().casefold()
        idx = names.get(aliases.get(name.casefold(),name.casefold()))
        if idx is None and gaia:
            idx = names.get(gaia)
        if idx is None:
            sight = direction_basis(ra,dec)[0]
            separation,match = tree.query(sight)
            if separation < np.deg2rad(1./3600) and abs(norms[match]-d*PARSEC_M)<.1*d*PARSEC_M:
                idx = int(match)
        if idx is None:
            idx=len(catalog.stars)
            catalog.stars.append(Star(name,ra,dec,1000/d,scalar(r,"sy_pmra") or 0.,
                scalar(r,"sy_pmdec") or 0.,scalar(r,"st_radv") or 0.,float(mag),
                float(np.clip(temp,2000,60000)),float(radius or 1.),2000.,ARCHIVE,radius is None))
            names[name.casefold()] = idx
            if gaia:
                names[gaia]=idx
        hosts[name]=idx
        catalog.aliases[name.casefold()] = idx
    catalog._arrays()
    return hosts


def planet_target(row,hosts):
    name,host = row["pl_name"],row["hostname"]
    radius = scalar(row,"pl_rade",positive=True)
    mass = scalar(row,"pl_bmasse",positive=True)
    modeled = radius is None
    if radius is None:
        radius = min(12.,mass**.27) if mass else 1.
    tex = "rock" if radius<1.6 else "ice" if radius<4. else "gas"
    orbit = make_orbit(row)
    distance = scalar(row,"sy_dist",positive=True)
    dist_err = scalar(row,"sy_disterr1",positive=True)
    detail = f"{host} | NASA archive; surface illustrative"
    detail += f" | {orbit.phase_source}" if orbit else " | orbit unavailable; host waypoint only"
    if modeled:
        detail += " | radius assumed"
    else:
        detail += " | catalogue radius (may be inferred)"
    alias = name.replace("Proxima Cen","Proxima Centauri").replace("eps Eri","Epsilon Eridani")
    return Target(name,"Exoplanets",radius*EARTH_RADIUS,"planet" if orbit else "waypoint",ARCHIVE,detail,
                  hosts.get(host,-1),orbit,texture=tex,albedo=.18 if tex=="rock" else .45,
                  radius_model=modeled,available=host in hosts,aliases=(alias,host),
                  mass=mass,period=orbit.period_days if orbit else None,uncertainty_m=dist_err*PARSEC_M if dist_err else None)


def abs_mag(apparent,distance_ly):
    return apparent-5*np.log10(distance_ly*LY/PARSEC_M/10)


def special_targets(catalog, hosts):
    records=[]
    def fixed(name,category,ra,dec,distance,radius,mode,source,detail,**kwargs):
        records.append(Target(name,category,radius,mode,source,detail,center=tuple(catalog_location(ra,dec,distance)),**kwargs))
    def moving(name,category,ra,dec,distance,radius,mode,source,detail,pmra=0.,pmdec=0.,rv=0.,**kwargs):
        a,d=sexagesimal(ra,dec)
        s=Star(name,a,d,1000/(distance*LY/PARSEC_M),pmra,pmdec,rv,20.,5000.,1.,2000.,source)
        pos,vel=s.state()
        records.append(Target(name,category,radius,mode,source,detail,center=tuple(pos),velocity=tuple(vel),**kwargs))
    bh=3*np.sqrt(3)*G*4e6*SUN_MASS/C**2
    fixed("Sagittarius A*","Black holes","17 45 40.03599","-29 00 28.1699",27000,bh,"black",
          "https://science.nasa.gov/image-article/apod-2012-november-2-the-black-hole-in-the-milky-way/",
          "4 million solar masses; Schwarzschild shadow approximation; no GR lensing or optical accretion brightness",
          aliases=("Sgr A*","galactic black hole"),mass=4e6)
    fixed("Cygnus X-1","Black holes","19 58 21.6757","+35 12 05.7845",7200,
          3*np.sqrt(3)*G*21.2*SUN_MASS/C**2,"black","https://doi.org/10.1126/science.abb3363",
          "21.2 solar masses; system astrometry, compact shadow model; binary separation and accretion not reconstructed",
          aliases=("Cyg X-1",),mass=21.2)
    fixed("RX J1856.5-3754","Neutron stars","18 56 35.11","-37 54 30.5",123*PARSEC_M/LY,
          12000.,"compact","https://iopscience.iop.org/article/10.3847/1538-4357/ad452b",
          "Parallax distance 123 pc; model 12 km radius, 7.055 s X-ray pulsations, optical appearance unknown",
          temperature=700000.,absolute_mag=abs_mag(25.7,123*PARSEC_M/LY),period=7.055/86400,aliases=("RX J1856",))
    fixed("Crab Pulsar","Pulsars","05 34 31.973","+22 00 52.06",6500,10000.,"compact",
          "https://science.nasa.gov/missions/hubble/the-crab-nebula/",
          "PSR J0534+2200; ~30 rotations/s; 10 km modeled radius; no visible laser beams",
          temperature=900000.,absolute_mag=abs_mag(16.5,6500),period=(1/30)/86400,aliases=("PSR J0534+2200","B0531+21","Crab neutron star"))
    moving("Vela Pulsar","Pulsars","08 35 20.65525","-45 10 35.1545",287*PARSEC_M/LY,
           12000.,"compact","https://simbad.harvard.edu/simbad/sim-id?Ident=PSR+J0835-4510",
           "PSR J0835-4510; VLBI distance ~287 pc, ~89 ms rotation; radius and visible photosphere modeled",
           pmra=-49.68,pmdec=29.9,temperature=700000.,absolute_mag=abs_mag(23.6,287*PARSEC_M/LY),
           period=.08933/86400,aliases=("PSR J0835-4510","B0833-45","Vela"))
    moving("Van Maanen 2","White dwarfs","00 49 09.89834","+05 23 18.9938",14.072,
           .01129*SOLAR_RADIUS_M,"compact","https://simbad.harvard.edu/simbad/sim-id?Ident=Wolf+28",
           "White dwarf, parallax distance; approximate radius and effective temperature",
           pmra=1231.399,pmdec=-2711.883,rv=-12.,temperature=6130.,absolute_mag=abs_mag(12.374,14.072),
           aliases=("Wolf 28","Van Maanen's star"))
    for name,cat,host,a,p,e,r,temp,vmag,src,alias in (
        ("Sirius B","White dwarfs","Sirius",19.8,50.13,.59,0.0084,25000.,8.4,
         "https://doi.org/10.3847/1538-4357/aa6af8",("Sirius AB","Sirius binary")),
        ("Alpha Centauri B","Binary systems","Alpha Centauri A",23.78,79.91,.5179,.86,5230.,1.33,
         "https://doi.org/10.3847/1538-3881/aaa197",("Alpha Centauri AB","Alpha Cen binary")),
    ):
        index=catalog.find(host)
        if index is None: continue
        dist=np.linalg.norm(catalog.reference_m[index])/LY
        orbit=Orbit(a*AU,p*365.25,e,np.deg2rad(79 if host.startswith("Alpha") else 136),0.,
                    stable_fraction(name+"node")*2*np.pi,0.,stable_fraction(name)*2*np.pi,
                    "relative binary orbit; orientation and phase modeled")
        records.append(Target(name,cat,r*SOLAR_RADIUS_M,"compact" if cat=="White dwarfs" else "star",
                              src,"Observed binary; relative orbit modeled around catalogue primary; absolute component phase uncertain",
                              index,orbit,temperature=temp,absolute_mag=abs_mag(vmag,dist),radius_model=True,
                              aliases=alias,period=orbit.period_days))
    moving("WISE 0855-0714","Brown dwarfs","08 55 16.53798","-07 14 49.3728",7.2,JUPITER_RADIUS,
           "brown","https://science.nasa.gov/universe/exoplanets/astronomers-find-water-clouds-in-cold-jupiter-like-object/",
           "Cold brown dwarf; radius modeled, optical emission not artificially boosted; IR spectrum is not visible light",
           pmra=-8123.7,pmdec=673.2,temperature=250.,aliases=("WISE 0855",))
    moving("Pleiades (M45)","Star clusters","03 46 24.2","+24 06 50",445,7.2*LY,"cluster",
           "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-45/",
           "Open cluster; observed center, illustrative population, integrated V magnitude normalized; not measured individual positions",
           pmra=19.997,pmdec=-45.548,rv=5.88,absolute_mag=abs_mag(1.6,445),count=1000,aliases=("M45","Seven Sisters"))
    fixed("Hercules Cluster (M13)","Star clusters","16 41 41.634","+36 27 40.75",25000,70*LY,"cluster",
          "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-13/",
          "Globular cluster; approximate extent, 300,000 modeled stars; population normalized to integrated V magnitude; not measured individual positions",
          absolute_mag=abs_mag(5.8,25000),count=300000,aliases=("M13","Hercules"))
    fixed("Crab Nebula (M1)","Supernova remnants","05 34 31.8","+22 01 03",6500,3*LY,"remnant",
          "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-1/",
          "Observed six-light-year extent; illustrative expanding-filament emission volume, optical brightness approximate",
          absolute_mag=abs_mag(8.4,6500),aliases=("M1","Crab Nebula"))
    fixed("Cassiopeia A","Supernova remnants","23 23 26.0","+58 48 41",11000,5*LY,"remnant",
          "https://science.nasa.gov/asset/webb/cassiopeia-a-miri-image/",
          "Observed ten-light-year extent; illustrative faint optical shell; infrared colors not reproduced",aliases=("Cas A",))
    if "PDS 70" in hosts:
        index=hosts["PDS 70"]
        distance=np.linalg.norm(catalog.reference_m[index])/PARSEC_M
        records.append(Target("PDS 70 disk","Protoplanetary disks",1.25*distance*AU,"disk",
            "https://webdisks.jpl.nasa.gov/show.php?id=144",
            "JPL 2.5 arcsec disk, extent scaled to host distance; illustrative dust structure, not infrared photograph",
            index,inclination=62,position_angle=155,aliases=("PDS 70 protoplanetary disk",)))
    hl=catalog.find("HL Tau")
    if hl is None:
        ra,dec=sexagesimal("04 31 38.47","+18 13 58.1")
        hl=len(catalog.stars)
        catalog.stars.append(Star("HL Tau",ra,dec,1000/140.,0.,0.,0.,11.4,4400.,2.,2000.,
                                  "https://webdisks.jpl.nasa.gov/show.php?id=80",True))
        catalog._arrays()
    records.append(Target("HL Tauri disk","Protoplanetary disks",97.5*AU,"disk",
        "https://webdisks.jpl.nasa.gov/show.php?id=80",
        "JPL 195 AU disk; observed extent and orientation, illustrative dust profile and optical lighting",
        hl,inclination=47,position_angle=138,aliases=("HL Tau","HL Tauri")))
    return records


class ExtraCatalog:
    def __init__(self,stars,path=ARCHIVE_PATH):
        self.stars=stars
        self.rows=load_archive(path)
        self.eu_catalog=load_eu_catalog()
        self.scientific_entries=combined_scientific_entries()
        before=len(stars)
        self.hosts=make_stars(self.rows,stars)
        self.added_host_count=len(stars)-before
        self.targets=[planet_target(r,self.hosts) for r in self.rows]+special_targets(stars,self.hosts)
        self.n_exoplanets=len(self.rows)
        for i,row in enumerate(self.rows):
            if row["pl_name"]!="Luhman 16 b":
                continue
            orbit=make_orbit(row)
            center_star=Star("Luhman 16 AB",10.82187776*15,-53.3193958,501.398,
                -2762.2,354.5,0.,30.,1300.,.1,2000.,"https://www.media.inaf.it/wp-content/uploads/2017/06/preprint_MEDIA-INAF.pdf")
            center,velocity=center_star.state()
            q=.848
            common=dict(center=tuple(center),velocity=tuple(velocity),available=True,temperature=1250.,
                        source="https://exoplanetarchive.ipac.caltech.edu/overview/Luhman%2016",
                        detail="Observed brown-dwarf binary; archive row plus Bedin et al. 2017 barycentric astrometry; orientation/phase approximate; no calibrated optical spectrum")
            self.targets[i]=replace(self.targets[i],mode="brown",orbit=replace(orbit,a_m=orbit.a_m/(1+q)),
                aliases=("Luhman 16 B","Luhman 16 AB"),**common)
            self.targets.append(Target("Luhman 16 A","Brown dwarfs",JUPITER_RADIUS,"brown",
                orbit=replace(orbit,a_m=orbit.a_m*q/(1+q),peri=orbit.peri+np.pi),aliases=("Luhman 16 AB",),**common))
            break
        self.targets.extend(Target(entry.name,entry.category,0.,"information",entry.sources[0],
            entry.description,available=False,aliases=entry.aliases,scientific_index=i)
            for i,entry in enumerate(self.scientific_entries))
        self.available=np.array([t.available for t in self.targets])
        self.host=np.array([t.host for t in self.targets],dtype=int)
        self.radius=np.array([t.radius_m for t in self.targets])
        self.mode=np.array([t.mode for t in self.targets])
        self.centers=np.array([t.center for t in self.targets])
        self.velocities=np.array([t.velocity for t in self.targets])
        self.orbit_indices=np.array([i for i,t in enumerate(self.targets) if t.orbit and t.available],dtype=int)
        orbits=[self.targets[i].orbit for i in self.orbit_indices]
        self.a=np.array([o.a_m for o in orbits])
        self.p=np.array([o.period_days for o in orbits])
        self.e=np.array([o.eccentricity for o in orbits])
        self.epoch=np.array([o.epoch_days for o in orbits])
        self.mean=np.array([o.mean_epoch for o in orbits])
        basis=[]
        for i,o in zip(self.orbit_indices,orbits):
            if self.host[i]>=0:
                star=stars.stars[self.host[i]]
                frame=direction_basis(star.ra_deg,star.dec_deg)
            else:
                center=self.centers[i]
                ra=np.rad2deg(np.arctan2(center[1],center[0]))%360
                dec=np.rad2deg(np.arcsin(center[2]/np.linalg.norm(center)))
                frame=direction_basis(ra,dec)
            basis.append(o.basis(*frame))
        self.u=np.array([b[0] for b in basis]).reshape((-1,3))
        self.v=np.array([b[1] for b in basis]).reshape((-1,3))
        self.absolute=np.array([t.absolute_mag for t in self.targets])
        self.renderable=self.available & (self.mode!="waypoint")
        self.planet_indices=np.flatnonzero(self.renderable & (self.mode=="planet"))
        self.orbit_count=int(np.count_nonzero(self.available[:self.n_exoplanets] & (self.mode[:self.n_exoplanets]=="planet")))
        self.catalog_date="2026-12-27"
        self.planet_available=int(np.count_nonzero(self.available[:self.n_exoplanets]))

    def positions_m(self,days,stellar_positions):
        positions=self.centers+self.velocities*(days*86400.)
        good=self.host>=0
        positions[good]=stellar_positions[self.host[good]]
        m=np.remainder(self.mean+(days-self.epoch)*2*np.pi/self.p,2*np.pi)
        E=np.where(self.e<.8,m,np.pi)
        for _ in range(12):
            E-=(E-self.e*np.sin(E)-m)/(1-self.e*np.cos(E))
        offsets=self.a[:,None]*((np.cos(E)-self.e)[:,None]*self.u+
            (np.sqrt(1-self.e**2)*np.sin(E))[:,None]*self.v)
        positions[self.orbit_indices]+=offsets
        return positions

    def velocity_m_s(self, index, days, stellar_velocities):
        host = self.host[index]
        velocity = (stellar_velocities[host] if host >= 0 else self.velocities[index]).copy()
        i = int(np.searchsorted(self.orbit_indices, index))
        if i >= len(self.orbit_indices) or self.orbit_indices[i] != index:
            return velocity
        e = self.e[i]
        m = np.remainder(self.mean[i]+(days-self.epoch[i])*2*np.pi/self.p[i], 2*np.pi)
        E = m if e < .8 else np.pi
        for _ in range(12):
            E -= (E-e*np.sin(E)-m)/(1-e*np.cos(E))
        rate = 2*np.pi/(self.p[i]*86400.*(1-e*np.cos(E)))
        velocity += self.a[i]*rate*(-np.sin(E)*self.u[i] +
            np.sqrt(1-e*e)*np.cos(E)*self.v[i])
        return velocity

    def matches(self,query="",category=None):
        def normalize(s):
            return " ".join(s.casefold().replace("-"," ").split())
        q=normalize(query)
        result=[]
        for i,t in enumerate(self.targets):
            if category and t.category!=category and not (category=="Binary systems" and
                (t.name=="Sirius B" or t.name.startswith("Luhman 16"))) and not (category=="Brown dwarfs" and t.mode=="brown") and not (category=="Neutron stars" and t.category=="Pulsars"):
                continue
            labels=(t.name,*t.aliases)
            if not q or any(q in normalize(x) for x in labels):
                result.append(i)
        if q:
            result.sort(key=lambda i:(normalize(self.targets[i].name)!=q,
                not any(normalize(a)==q for a in self.targets[i].aliases),self.targets[i].name.casefold()))
        return result

    def stop_radius(self,index,position):
        t=self.targets[index]
        if not t.available:
            raise ValueError("Information-only entry has no navigation radius")
        roundoff=64*max(abs(np.spacing(float(x))) for x in position)
        if t.mode=="waypoint":
            return max(4.2*self.stars.radii_m[t.host],roundoff)
        factor=2.8 if t.mode=="disk" else 1.3 if t.mode in ("remnant","cluster") else 4.2
        return max(factor*t.radius_m,roundoff)
