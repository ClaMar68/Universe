from argparse import ArgumentParser
from importlib.metadata import PackageNotFoundError, version
from math import hypot
from sys import argv
from time import sleep

from universe.astronomy.solar_system import SolarSystem, solar_id
from universe.core.relations import UniverseModel
from universe.core.universe_clock import UniverseClock
from universe.navigation.travel import ASTRONOMICAL_UNIT_M


def format_report(model: UniverseModel) -> str:
    sun = model.get_object(solar_id("sun")).state
    earth = model.get_object(solar_id("earth")).state
    if sun is None or earth is None or sun.velocity_m_s is None:
        raise ValueError("The solar system snapshot is incomplete")

    lines = [
        f"UTC: {sun.epoch_utc.isoformat(timespec='milliseconds')}",
        f"Ephemeris: {sun.provenance.source}",
        f"Pluto: {model.get_object(solar_id('pluto')).state.provenance.source}",
        "Frame: ICRS; positions and velocities relative to the Sun",
        "",
        f"{'Body':<23}{'X [AU]':>14}{'Y [AU]':>14}{'Z [AU]':>14}"
        f"{'Dist. Earth [km]':>21}{'Speed [km/s]':>16}",
        "-" * 102,
    ]

    for body in model.objects:
        state = body.state
        if state is None or state.velocity_m_s is None:
            raise ValueError(f"Missing ephemeris state: {body.name}")
        position_au = tuple(
            (value - origin) / ASTRONOMICAL_UNIT_M
            for value, origin in zip(state.position_m, sun.position_m, strict=True)
        )
        velocity = tuple(
            value - origin
            for value, origin in zip(state.velocity_m_s, sun.velocity_m_s, strict=True)
        )
        lines.append(
            f"{body.name:<23}"
            f"{position_au[0]:14.6f}{position_au[1]:14.6f}{position_au[2]:14.6f}"
            f"{state.distance_to_m(earth) / 1000:21,.1f}"
            f"{hypot(*velocity) / 1000:16.3f}"
        )

    return "\n".join(lines)


def main(args: list[str] | None = None) -> None:
    parser = ArgumentParser(description="Universe Simulator | Real-time solar system")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true", help="Refresh once per second")
    mode.add_argument("--view", action="store_true", help="Open the 3D solar system")
    mode.add_argument("--download-textures", action="store_true", help="Download observational planetary maps and reference photos")
    mode.add_argument("--download-stars", action="store_true", help="Download a Gaia DR3 star catalogue sample")
    mode.add_argument("--download-comets", action="store_true", help="Refresh named comet orbits from JPL SBDB")
    mode.add_argument("--download-international", action="store_true", help="Download and validate international observational archives")
    mode.add_argument("--compare-ephemerides", action="store_true", help="Compare verified JPL, Russian and French solar system ephemerides")
    options = parser.parse_args([] if args is None else args)

    if options.download_international:
        from universe.astronomy.international import download_international, report_catalogue_matches
        from universe.astronomy.international_ephemeris import compare_ephemerides

        failed = download_international()
        report_catalogue_matches()
        comparison = compare_ephemerides()
        if failed or comparison:
            raise SystemExit(1)
        return
    if options.compare_ephemerides:
        from universe.astronomy.international_ephemeris import compare_ephemerides

        if compare_ephemerides():
            raise SystemExit(1)
        return
    if options.download_comets:
        from universe.astronomy.known_comets import download_comets

        if download_comets():
            raise SystemExit(1)
        return
    if options.download_stars:
        from universe.astronomy.stellar_catalog import download_gaia

        try:
            status = download_gaia()
        except Exception as error:
            print(f"Gaia download failed: {error}", flush=True)
            raise SystemExit(1) from error
        if status:
            raise SystemExit(status)
        return
    if options.download_textures:
        from universe.rendering.texture_catalog import download_textures

        if download_textures():
            raise SystemExit(1)
        return
    if options.view:
        from universe.rendering.viewer import run_viewer

        run_viewer()
        return

    try:
        project_version = version("universe-simulator")
    except PackageNotFoundError:
        project_version = "source checkout"

    print(f"Universe Simulator | {project_version}", flush=True)
    clock = UniverseClock()
    solar_system = SolarSystem()

    try:
        while True:
            sample = clock.sample()
            print(format_report(solar_system.snapshot(sample.utc)), flush=True)
            if not options.watch:
                break
            sleep(1)
    except KeyboardInterrupt:
        print("\nUniverse Simulator closed.")


if __name__ == "__main__":
    main(argv[1:])

