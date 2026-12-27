from math import floor, isclose, isfinite

from universe.navigation.travel import LIGHT_SPEED_M_S

MAX_WARP = 30
MAX_WARP_C = float(MAX_WARP ** 3)
IMPULSE_PRESET_C = 0.1


def warp_multiple(factor: float) -> float:
    if not isfinite(factor) or not 1 <= factor <= MAX_WARP:
        raise ValueError(f"Warp factor must be between 1 and {MAX_WARP}")
    return factor ** 3


def warp_slider_step(multiple: float) -> int:
    if multiple < 1:
        return 0
    return min(MAX_WARP, floor(multiple ** (1 / 3) + .5))


def slider_multiple(step: int) -> float:
    return IMPULSE_PRESET_C if step == 0 else warp_multiple(step)


def compact_multiple(multiple: float) -> str:
    if multiple >= 1e6:
        return f"{multiple:.3g} c"
    return f"{multiple:,.3f}".rstrip("0").rstrip(".") + " c"


def physical_speed(m_s: float) -> str:
    if m_s >= LIGHT_SPEED_M_S:
        return compact_multiple(m_s / LIGHT_SPEED_M_S)
    if m_s == 0:
        return "0 km/s"
    if m_s < 1000:
        return f"{m_s:.4g} m/s"
    return f"{m_s / 1000:,.3f}".rstrip("0").rstrip(".") + " km/s"


def drive_speed(multiple: float) -> str:
    if multiple == 0:
        return "Impulse 0 km/s"
    if multiple < 1 and not isclose(multiple, 1., rel_tol=1e-12):
        speed = physical_speed(multiple * LIGHT_SPEED_M_S)
        return f"Impulse {multiple * 100:.3g}% c | {speed}"
    if multiple > MAX_WARP_C and not isclose(multiple, MAX_WARP_C, rel_tol=1e-12):
        return f"Extended | {compact_multiple(multiple)}"
    factor = multiple ** (1 / 3)
    number = f"{factor:.3f}".rstrip("0").rstrip(".")
    return f"Warp {number} | {compact_multiple(multiple)}"
