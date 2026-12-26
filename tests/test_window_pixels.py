import os
import sys

import numpy as np
import pytest


@pytest.mark.skipif(sys.platform != "linux" or os.getenv("UNIVERSE_RENDER_TESTS") != "1",
                    reason="optional Linux EGL software-renderer regression")
def test_natural_window_pixels_inside_nebula_and_near_named_comets():
    from panda3d.core import PNMImage, loadPrcFileData
    loadPrcFileData("", "load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false")
    from universe.astronomy.nebulae import ORION
    from universe.navigation.flight import FlightState
    from universe.rendering.optics import EyeAdaptation
    from universe.rendering.viewer import SolarSystemViewer
    viewer = SolarSystemViewer()

    def sample():
        for _ in range(3):
            viewer.taskMgr.step()
        shot = PNMImage()
        assert viewer.win.getScreenshot(shot)
        w,h = shot.getXSize(),shot.getYSize()
        return np.array([shot.getGray(x,y)*255 for y in range(h//3,2*h//3,5)
                         for x in range(w//3,2*w//3,5)])

    try:
        viewer.taskMgr.step()
        center = ORION.center_m
        viewer.flight = FlightState(tuple(center))
        viewer.flight.orient(tuple(center/np.linalg.norm(center)))
        viewer.flight_target = ORION.key
        viewer.eye_adaptation = EyeAdaptation()
        naked = sample()
        assert np.median(naked) > 14
        assert np.percentile(naked,95)-np.percentile(naked,5) > 4
        viewer.exposure_index = 1
        assert np.median(sample()) > np.median(naked)
        viewer.exposure_index = 0
        for key in ("halley","67p"):
            index = next(i for i,c in viewer.minor_population.known.items() if key in c.key.lower())
            position = viewer.minor_positions_m[index]
            radius = float(viewer.minor_population.radius[index])
            outward = position/np.linalg.norm(position)
            offset = -outward*4.2*radius
            viewer.flight = FlightState(tuple(np.asarray(viewer.positions["sun"])+position+offset))
            viewer.flight.orient(tuple(outward))
            viewer.flight.arrived = True
            viewer.flight.holding_offset = tuple(offset)
            viewer.flight_target = "minor-object"
            viewer.minor_target_index = index
            viewer.eye_adaptation = EyeAdaptation()
            assert np.percentile(sample(),75)>10
            assert index in viewer.minor_field.detailed_indices
    finally:
        viewer.destroy()
