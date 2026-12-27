from hashlib import sha256
from math import pi

import numpy as np


def procedural_surface(body: str, width: int = 512, height: int = 256) -> np.ndarray:
    if width != height * 2 or height < 16:
        raise ValueError("Surface must use a 2:1 equirectangular image")

    seed = int.from_bytes(sha256(body.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    lon, lat = np.meshgrid(
        np.linspace(-pi, pi, width, endpoint=False),
        np.linspace(-pi / 2, pi / 2, height),
    )
    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.sin(lat)
    noise = np.zeros_like(x)

    for frequency, amplitude in ((4, 0.40), (9, 0.25), (22, 0.16), (50, 0.11), (114, 0.08)):
        for _ in range(3):
            vector = rng.normal(size=3)
            vector /= np.linalg.norm(vector)
            noise += amplitude / 3 * np.sin(
                frequency * (vector[0] * x + vector[1] * y + vector[2] * z)
                + rng.uniform(-pi, pi)
            )

    def color(base, modulation):
        return np.array(base)[None, None, :] * modulation[..., None]

    if body in ("sun", "star-red", "star-warm", "star-white", "star-blue"):
        palette = {
            "sun": (1.0, .62, .15), "star-red": (1.0, .58, .34),
            "star-warm": (1.0, .86, .58), "star-white": (.93, .95, 1.0),
            "star-blue": (.72, .83, 1.0),
        }
        image = color(palette[body], .91 + .24 * noise)
    elif body == "earth":
        water = color((0.035, 0.20, 0.45), 1 + 0.65 * noise)
        ground = color((0.26, 0.39, 0.14), 1 + 0.8 * noise)
        image = np.where((noise > 0.09)[..., None], ground, water)
        ice = np.abs(z) > 0.94 + 0.10 * noise
        image[ice] = (0.85, 0.90, 0.92)
    elif body in ("jupiter", "saturn", "uranus", "neptune", "venus", "exoplanet-gas", "exoplanet-ice"):
        palette = {
            "jupiter": ((0.84, 0.71, 0.55), (0.53, 0.34, 0.22), 18),
            "saturn": ((0.83, 0.72, 0.49), (0.66, 0.53, 0.34), 25),
            "uranus": ((0.53, 0.77, 0.77), (0.40, 0.64, 0.67), 13),
            "neptune": ((0.29, 0.47, 0.76), (0.19, 0.33, 0.62), 15),
            "venus": ((0.84, 0.71, 0.45), (0.69, 0.58, 0.38), 9),
            "exoplanet-gas": ((.57,.51,.43),(.38,.34,.30),19),
            "exoplanet-ice": ((.48,.57,.60),(.32,.43,.48),12),
        }
        bright, dark, bands = palette[body]
        stripe = 0.5 + 0.5 * np.sin(lat * bands + noise * 2.8)
        stripe = np.clip(stripe + noise * 0.32, 0, 1)[..., None]
        image = (np.array(bright) * stripe + np.array(dark) * (1 - stripe))
        image *= (1 + 0.20 * noise)[..., None]
    else:
        base = {
            "moon": (0.52, 0.51, 0.49),
            "exoplanet-rock": (.40,.38,.35),
            "io": (.78,.65,.25), "europa": (.80,.76,.62),
            "ganymede": (.52,.46,.39), "callisto": (.35,.31,.28),
            "titan": (.72,.51,.24), "enceladus": (.84,.87,.89),
            "triton": (.66,.73,.75), "charon": (.59,.57,.53),
            "phobos": (.36,.32,.29), "deimos": (.44,.39,.33),
            "iapetus": (.53,.50,.46), "phoebe": (.26,.24,.22),
            "mimas": (.63,.64,.65), "tethys": (.71,.73,.73),
            "halley": (.15,.145,.14), "67p": (.17,.16,.15),
            "hartley2": (.19,.18,.17), "tempel1": (.22,.205,.19),
            "minor-rock": (0.32, 0.28, 0.24),
            "minor-ice": (0.26, 0.25, 0.23),
            "mercury": (0.58, 0.54, 0.49),
            "mars": (0.70, 0.36, 0.18),
            "pluto": (0.70, 0.59, 0.49),
        }.get(body, (0.5, 0.5, 0.5))
        image = color(base, 0.91 + 0.72 * noise)

        if body == "mars":
            ice = np.abs(z) > 0.975 + 0.03 * noise
            image[ice] = (0.82, 0.81, 0.73)

    return np.ascontiguousarray(np.clip(image * 255, 0, 255).astype(np.uint8))

