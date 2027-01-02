import os
import platform
import sys
from pathlib import Path


BUILD = "Raspberry 1.5"
POPULATION_BASE = "1.14"
BASE_COMMIT = "8ab9d65aa44d7d0b6a5c1f0dc3e3d40da91d4269"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
NORMAL_FPS = 30


def configure_cpu():
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ.setdefault(key, "1")


def configure_graphics(title):
    from panda3d.core import loadPrcFileData
    loadPrcFileData("Genesis Raspberry", "\n".join((
        "window-title " + title,
        f"win-size {WINDOW_WIDTH} {WINDOW_HEIGHT}",
        "sync-video true",
        "framebuffer-multisample false",
        "multisamples 0",
        "show-frame-rate-meter false",
        "audio-library-name null",
    )))


def limit_graphics():
    from panda3d.core import ClockObject, ConfigVariableDouble
    ConfigVariableDouble("clock-frame-rate").setValue(float(NORMAL_FPS))
    clock = ClockObject.getGlobalClock()
    clock.setFrameRate(float(NORMAL_FPS))
    clock.setMode(ClockObject.MLimited)


def device_model():
    try:
        return Path("/proc/device-tree/model").read_bytes().rstrip(b"\x00").decode("utf-8", errors="replace")
    except OSError:
        return platform.machine()


def check_environment():
    print(f"Genesis {BUILD} | Population {POPULATION_BASE}", flush=True)
    print(f"Device: {device_model()}", flush=True)
    print(f"OS: {platform.system()} | architecture: {platform.machine()} | Python: {platform.python_version()}", flush=True)
    if platform.machine().lower() not in ("aarch64", "arm64"):
        print("INFO: not the target ARM64 Raspberry Pi architecture; this can be a development machine.", flush=True)
    ok = sys.version_info >= (3, 10)
    try:
        import numpy
        print(f"NumPy: {numpy.__version__}", flush=True)
    except ImportError as error:
        print(f"ERROR: NumPy unavailable: {error}", flush=True)
        ok = False
    try:
        import panda3d
        from panda3d.core import PandaSystem
        print(f"Panda3D: {PandaSystem.getVersionString()}", flush=True)
    except ImportError as error:
        print(f"ERROR: Panda3D unavailable: {error}", flush=True)
        ok = False
    root = Path(__file__).resolve().parents[1]
    required = ("config/earth.json", "config/continent.json", "genesis/assets/humans/adam.npz",
                "genesis/assets/humans/eva.npz", "genesis/assets/humans/world_adam.npz", "genesis/assets/humans/world_eva.npz")
    missing = [name for name in required if not (root / name).is_file()]
    if missing:
        ok = False
        print("ERROR: missing project files: " + ", ".join(missing), flush=True)
    print("Environment: " + ("OK" if ok else "FAILED"), flush=True)
    return 0 if ok else 1


def check_graphics():
    if check_environment():
        return 1
    from panda3d.core import loadPrcFileData
    from direct.showbase.ShowBase import ShowBase
    from .nature_render import water_shader, cloud_shader
    from .celestial_render import star_shader, moon_shader
    from .inhabitant_viewer import terrain_season_shader, cave_rock_shader, skin_shader
    configure_graphics("Genesis Raspberry | graphics check")
    loadPrcFileData("Genesis diagnostic", "win-size 320 180\nwindow-type offscreen")
    app = None
    try:
        app = ShowBase(windowType="offscreen")
        if app.win is None or app.win.getGsg() is None:
            raise RuntimeError("No OpenGL graphics context was created")
        gsg = app.win.getGsg()
        print(f"GPU: {gsg.getDriverVendor()} | {gsg.getDriverRenderer()}", flush=True)
        print(f"OpenGL: {gsg.getDriverVersion()} | GLSL {gsg.getDriverShaderVersionMajor()}.{gsg.getDriverShaderVersionMinor():02d}", flush=True)
        if any(name in gsg.getDriverRenderer().lower() for name in ("llvmpipe", "softpipe", "software rasterizer")):
            print("WARNING: CPU software rendering; 3D performance will be limited.", flush=True)
        failed = []
        for factory in (terrain_season_shader, cave_rock_shader, skin_shader, water_shader, cloud_shader, star_shader, moon_shader):
            shader = factory()
            success = shader.prepareNow(gsg.getPreparedObjects(), gsg) is not None and not shader.getErrorFlag()
            print(f"{factory.__name__}: {'OK' if success else 'FAILED'}", flush=True)
            if not success:
                failed.append(factory.__name__)
        app.graphicsEngine.renderFrame()
        print("Graphics: " + ("FAILED" if failed else "OK"), flush=True)
        return 1 if failed else 0
    except Exception as error:
        print(f"Graphics check failed: {error}", flush=True)
        print("Start this test in the Raspberry desktop session with working OpenGL graphics.", flush=True)
        return 1
    finally:
        if app is not None:
            app.destroy()
