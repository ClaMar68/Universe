import argparse
import webbrowser
from pathlib import Path
from .physics import PhysicsProfile, fall_from_rest
from .world import WorldSettings, generate_world, save_world, load_saved_world
from .raspi_profile import BUILD, POPULATION_BASE, configure_cpu, check_environment, check_graphics


def main():
    configure_cpu()
    parser = argparse.ArgumentParser(description="Genesis Raspberry | physics, continent and 3D observer")
    parser.add_argument("--version", action="version", version=f"Genesis {BUILD} | Population {POPULATION_BASE}")
    parser.add_argument("--profile", default=str(Path(__file__).resolve().parents[1]/"config"/"earth.json"))
    parser.add_argument("--height", type=float, default=10.)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check the Raspberry Python environment and project files")
    mode.add_argument("--check-graphics", action="store_true", help="Check OpenGL and compile all five world shaders")
    mode.add_argument("--world", action="store_true", help="Generate the continent and open the local observer map")
    mode.add_argument("--view", action="store_true", help="Open the saved continent in the native 3D observer")
    mode.add_argument("--inhabitant", action="store_true", help="Walk as a manually controlled inhabitant in the saved continent")
    mode.add_argument("--population", action="store_true", help="Run 20 adult and two child learners in the shared living continent")
    mode.add_argument("--ecosystem", action="store_true", help="Simulate the continent ecosystem without humans")
    mode.add_argument("--life-test", action="store_true", help="Benchmark two independent learning agents in 3D (--no-open for headless)")
    parser.add_argument("--world-config", default=str(Path(__file__).resolve().parents[1]/"config"/"continent.json"))
    parser.add_argument("--output", default=str(Path(__file__).resolve().parents[1]/"output"))
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--days", type=int, help="Ecosystem duration in simulated days (default: 730)")
    parser.add_argument("--prophet", action="store_true", help="Enable Eva dialogue in the 3D life test")
    seed_mode = parser.add_mutually_exclusive_group()
    seed_mode.add_argument("--reference", action="store_true", help="Use the original fixed world and agent seeds")
    seed_mode.add_argument("--seed", type=int, help="Repeat a recorded master seed")
    parser.add_argument("--lang", choices=("de","en"), default="de", help="Population observer and readable reports / Sprache: de oder en")
    args = parser.parse_args()
    if args.check:
        raise SystemExit(check_environment())
    if args.check_graphics:
        raise SystemExit(check_graphics())
    print(f"Genesis {BUILD} | Population {POPULATION_BASE}", flush=True)
    if args.reference and not args.life_test:
        parser.error("--reference requires --life-test")
    if args.seed is not None and not (args.life_test or args.ecosystem or args.population):
        parser.error("--seed requires --life-test, --ecosystem or --population")
    if args.days is not None and not (args.ecosystem or args.population):
        parser.error("--days requires --ecosystem or --population")
    days=730 if args.days is None else args.days
    if (args.ecosystem or args.population) and not 1<=days<=36500:
        parser.error("--days must be between 1 and 36500")
    if args.prophet and (not args.life_test or args.no_open):
        parser.error("--prophet requires the graphical --life-test")
    try:
        if args.life_test:
            from .life_benchmark import memory_bytes, run_benchmark
            from .life_seeds import select_life_seeds
            seeds = select_life_seeds(args.reference, args.seed)
            gravity = PhysicsProfile.load(args.profile).surface_gravity
            if args.no_open:
                run_benchmark(args.output, gravity=gravity, seeds=seeds)
            else:
                before = memory_bytes()
                try:
                    from .life_viewer import run_graphical_benchmark
                except ImportError as error:
                    parser.error(f"3D benchmark requires Panda3D and NumPy: {error}")
                run_graphical_benchmark(args.output, before, gravity=gravity, seeds=seeds, prophet=args.prophet)
            return
        if args.view or args.inhabitant or args.ecosystem or args.population:
            saved=Path(args.output)/"continent.json"
            if saved.exists():
                world=load_saved_world(saved)
            else:
                print("Genesis | No saved continent; generating deterministic continent...",flush=True)
                profile=PhysicsProfile.load(args.profile)
                world=generate_world(WorldSettings.load(args.world_config),profile)
                save_world(world,args.output)
            if args.population:
                if args.no_open:
                    from .population import run_headless
                    run_headless(world,args.output,days,args.seed,language=args.lang)
                    return
                try:
                    from .population_viewer import PopulationViewer
                except ImportError as error:
                    parser.error(f"Population viewer requires Panda3D and NumPy: {error}")
                observer=PopulationViewer(world,args.output,days,args.seed,language=args.lang)
            elif args.ecosystem:
                if args.no_open:
                    from .ecosystem import run_headless
                    run_headless(world,args.output,days,args.seed)
                    return
                try:
                    from .ecosystem_viewer import EcosystemViewer
                except ImportError as error:
                    parser.error(f"Ecosystem viewer requires Panda3D and NumPy: {error}")
                observer=EcosystemViewer(world,args.output,days,args.seed,language=args.lang)
            elif args.inhabitant:
                print(f"Genesis | Manual inhabitant | world {world['meta']['fingerprint']}",flush=True)
                if args.no_open:
                    from .inhabitant import ManualPerson, archaic_adam, archaic_eva, place_eva
                    from .habitat import starting_region
                    region=starting_region(world)
                    eva=place_eva(region)
                    person=ManualPerson(region,companion=eva)
                    mesh=archaic_adam()
                    eva_mesh=archaic_eva()
                    print(f"Local area: {2*region.radius:.0f} x {2*region.radius:.0f} m | origin: {region.origin_km} km | feet: {person.feet} m | Adam {mesh.triangle_count:,} / Eva {eva_mesh.triangle_count:,} body triangles | no AI")
                    return
                try:
                    from .inhabitant_viewer import InhabitantViewer
                except ImportError as error:
                    parser.error(f"3D inhabitant requires Panda3D and NumPy: {error}")
                observer=InhabitantViewer(world)
            else:
                try:
                    from .viewer import ContinentViewer
                except ImportError as error:
                    parser.error(f"3D viewer requires Panda3D and NumPy: {error}")
                print(f"Genesis | Read-only 3D observer | world {world['meta']['fingerprint']}",flush=True)
                observer=ContinentViewer(world)
            try:
                observer.run()
            finally:
                observer.destroy()
            return
        profile = PhysicsProfile.load(args.profile)
        if args.world:
            settings = WorldSettings.load(args.world_config)
            print("Genesis | Generating deterministic continent...", flush=True)
            world = generate_world(settings, profile)
            viewer = save_world(world, args.output)
            print(f"Land area: {world['meta']['land_km2']:,} km²")
            print(f"Highest point: {world['meta']['highest_m']:.1f} m")
            print(f"World SHA-256: {world['meta']['fingerprint']}")
            print(f"Local observer: {viewer}")
            if not args.no_open:
                webbrowser.open(viewer.as_uri())
            return
        duration, speed = fall_from_rest(args.height, profile.surface_gravity)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Genesis | Classical mechanics | Physics profile v1")
    print(f"Profile: {profile.name}")
    print(f"Gravity law: {profile.gravity_law}")
    print(f"G: {profile.gravity.constant:.8g} m^3/(kg s^2) | {'experimental constant' if profile.modified_constant else 'CODATA 2022'}")
    print(f"Planet radius: {profile.planet.radius_m:.9g} m")
    print(f"Planet mass: {profile.planet.mass_kg:.9g} kg")
    print(f"Surface gravity: {profile.surface_gravity:.9g} m/s^2")
    print(f"Free fall from {args.height:g} m: {duration:.6f} s | {speed:.6f} m/s")
    print("Assumptions: uniform near-surface gravity, vacuum, starting at rest; no atmosphere")
    print(f"Profile SHA-256: {profile.fingerprint}")


if __name__ == "__main__":
    main()
