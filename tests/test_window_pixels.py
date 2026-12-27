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
        from universe.astronomy.physical import PHYSICAL_BODIES
        for key in ("moon","saturn"):
            position = np.asarray(viewer.positions[key])
            toward_sun = np.asarray(viewer.positions["sun"])-position
            toward_sun /= np.linalg.norm(toward_sun)
            radius = PHYSICAL_BODIES[key].radius_m.value
            offset = toward_sun*4.2*radius
            viewer.flight = FlightState(tuple(position+offset))
            viewer.flight.orient(tuple(-offset))
            viewer.flight.arrived = True
            viewer.flight.holding_offset = tuple(offset)
            viewer.flight_target = key
            viewer.eye_adaptation = EyeAdaptation()
            for exposure in range(3):
                viewer.exposure_index = exposure
                values = sample()
                assert np.median(values) > 25, (key, exposure, np.median(values))
                assert np.percentile(values,95) < 245, (key, exposure, np.percentile(values,95))
                assert np.percentile(values,95)-np.percentile(values,5) > 5, (key, exposure)
            if os.getenv("UNIVERSE_RENDER_CAPTURE"):
                shot = PNMImage()
                assert viewer.win.getScreenshot(shot)
                shot.write(os.path.join(os.getenv("UNIVERSE_RENDER_CAPTURE"),f"{key}-v8.png"))
        viewer.exposure_index = 0
        viewer._open_extra_dialog()
        viewer._search_extra("Proxima Centauri b")
        assert "1 results" in viewer.extra_dialog_status.getText()
        index=viewer.extras.matches("Proxima Centauri b")[0]
        viewer._select_extra_info(index)
        assert viewer.object_info_panel.key==("external-object",index)
        assert "OBSERVED" in viewer.object_info_panel.body.getText()
        viewer._update_object_info()
        assert "light travel" in viewer.object_info_panel.live.getText()
        viewer.object_info_panel.close()
        assert viewer.flight_target=="external-object"
        assert viewer._target_name()=="Proxima Cen b"
        assert viewer.extra_dialog is None
        old_route=(viewer.flight_target,viewer.extra_target_index,viewer.flight.position_m)
        viewer._open_extra_dialog()
        viewer._search_extra("Planet Nine")
        viewer._select_extra_info(viewer.extras.matches("Planet Nine")[0])
        viewer._update_object_info()
        assert "HYPOTHESIS" in viewer.object_info_panel.body.getText()
        assert "no navigation point" in viewer.object_info_panel.live.getText()
        assert old_route==(viewer.flight_target,viewer.extra_target_index,viewer.flight.position_m)
        viewer._escape()
        assert viewer.object_info_panel.key is None

        def place_extra(name,offset_direction=None,factor=None):
            index=viewer.extras.matches(name)[0]
            target=viewer.extras.targets[index]
            center=viewer.extra_positions_m[index]
            if target.mode=="planet":
                direction=viewer.star_positions_m[target.host]-center
            elif offset_direction is not None:
                direction=np.asarray(offset_direction,float)
            else:
                direction=-center
            direction=direction/np.linalg.norm(direction)
            stop=viewer.extras.stop_radius(index,center) if factor is None else target.radius_m*factor
            offset=direction*stop
            viewer.flight=FlightState(tuple(center+offset))
            viewer.flight.orient(tuple(-offset))
            viewer.flight.arrived=True
            viewer.flight.holding_offset=tuple(offset)
            viewer.minor_inspection=[]
            viewer.flight_target="external-object"
            viewer.extra_target_index=index
            viewer.eye_adaptation=EyeAdaptation()
            return index

        index=place_extra("Proxima Centauri b")
        for exposure in range(3):
            viewer.exposure_index=exposure
            values=sample()
            assert index in viewer.extra_field.resolved
            assert np.percentile(values,75)>15, (exposure,np.percentile(values,75))
            assert np.percentile(values,95)<245
        viewer.exposure_index=0
        viewer._start_minor_inspection()
        assert viewer._inspection_active()
        viewer.flight.stop()
        viewer.minor_inspection=[]
        index=place_extra("Sagittarius A*")
        values=sample()
        assert index in viewer.extra_field.resolved
        assert np.median(values)<12
        viewer.radar_range_index=2
        viewer.sensor_enabled=True
        sample()
        assert viewer.sensor_count>0
        viewer.sensor_enabled=False
        viewer.radar_range_index=0
        index=place_extra("Crab Nebula")
        viewer.exposure_index=2
        values=sample()
        assert not viewer.extra_field.volumes[index].isHidden()
        assert np.percentile(values,90)>2
        index=place_extra("Hercules Cluster")
        def cluster_pixels():
            shot=PNMImage()
            assert viewer.win.getScreenshot(shot)
            w,h=shot.getXSize(),shot.getYSize()
            return np.array([shot.getGray(x,y)*255 for y in range(h//3,2*h//3)
                             for x in range(w//3,2*w//3)])
        for exposure in range(3):
            viewer.exposure_index=exposure
            sample()
            cluster=viewer.extra_field.cluster_points[index].node
            assert not cluster.isHidden()
            count=viewer.extra_field.cluster_visible_counts[index]
            assert count>5000, (exposure,count)
            visible=cluster_pixels()
            cluster.hide()
            viewer.graphicsEngine.renderFrame()
            viewer.graphicsEngine.renderFrame()
            baseline=cluster_pixels()
            changed=np.count_nonzero(visible-baseline>15)
            assert changed>1500, (exposure,count,changed)
            cluster.show()
            viewer.graphicsEngine.renderFrame()
            if os.getenv("UNIVERSE_RENDER_CAPTURE"):
                shot=PNMImage()
                assert viewer.win.getScreenshot(shot)
                shot.write(os.path.join(os.getenv("UNIVERSE_RENDER_CAPTURE"),f"m13-v91-{exposure}.png"))
        viewer.exposure_index=2
        index=viewer.extras.matches("HL Tauri disk")[0]
        normal=viewer.extra_field.disks[index].getQuat().getUp()
        place_extra("HL Tauri disk",tuple(normal))
        values=sample()
        assert not viewer.extra_field.disks[index].isHidden()
        assert np.percentile(values,75)>3
        for name in ("Sirius B","RX J1856.5-3754","Crab Pulsar","Vela Pulsar",
                     "WISE 0855-0714","Alpha Centauri B","Luhman 16 A","Luhman 16 b"):
            index=place_extra(name)
            sample()
            assert index in viewer.extra_field.resolved, name
        viewer.exposure_index = 0
        index = 0
        center = np.asarray(viewer.positions["sun"]) + viewer.minor_positions_m[index]
        outward = center/np.linalg.norm(center)
        radius = float(viewer.minor_population.radius[index])
        viewer.flight=FlightState(tuple(center-outward*max(30.*radius,10000.)))
        viewer.flight.orient(tuple(outward))
        viewer.radar_range_index=5
        viewer._open_contacts()
        assert viewer.contact_dialog is not None
        viewer._choose_contact(index)
        assert viewer.minor_target_index==index and not viewer.flight.autopilot
        assert viewer.contact_dialog is None
        assert np.dot(viewer.flight.direction,outward)>.999
        viewer._toggle_relative()
        viewer.flight.set_speed(25./299792458.)
        viewer._advance_flight(1.,viewer.positions,(0.,0.,0.))
        previous=viewer.flight.position_m
        viewer.minor_positions_m[index]+=np.array([100.,200.,300.])
        viewer._advance_flight(1.,viewer.positions,viewer.flight.manual_direction(1.,0.,0.))
        np.testing.assert_allclose(np.asarray(viewer.flight.position_m)-previous,np.array([100.,200.,300.])+25.*outward,atol=.01)
        assert not viewer.flight.autopilot
        viewer._stop_flight()
        assert not viewer.relative_assist
        viewer.sensor_enabled=True
        viewer.view.labels=True
        viewer._toggle_cockpit()
        sample()
        assert viewer.cockpit.root.isHidden()
        assert viewer.crosshair.isHidden()
        assert viewer.sensor_count==0
        assert all(label.isHidden() for label in viewer.labels.values())
        if os.getenv("UNIVERSE_RENDER_CAPTURE"):
            shot=PNMImage()
            assert viewer.win.getScreenshot(shot)
            shot.write(os.path.join(os.getenv("UNIVERSE_RENDER_CAPTURE"),"window-only-v10.png"))
        viewer._toggle_cockpit()
        sample()
        assert not viewer.cockpit.root.isHidden()
        assert not viewer.nav_map.isHidden()
        viewer._set_preset_speed(1000.)
        sample()
        assert viewer.cockpit.warp_slider.getValue() == 10.
        assert "Warp 10" in viewer.cockpit.command.getText()
        assert viewer.cockpit.speed.getText() == "Ship  Impulse 0 km/s"
        assert viewer.cockpit.motion.relative_m_s == pytest.approx(viewer.cockpit.motion.target_m_s)
        viewer.cockpit.warp_slider.setValue(30.)
        viewer.cockpit._warp_changed()
        assert viewer.flight.speed.light_speed_multiple == 27000.
        sample()
        assert "Warp 30" in viewer.cockpit.command.getText()
        viewer.flight.set_speed(1e12)
        sample()
        assert "Extended" in viewer.cockpit.command.getText()
        assert viewer.flight.speed.light_speed_multiple == 1e12
        viewer.cockpit.warp_slider.setValue(5.2)
        viewer.cockpit._warp_changed()
        assert viewer.flight.speed.light_speed_multiple == 125.
        assert viewer.cockpit.warp_slider.getValue() == 5.
        viewer._open_target_menu()
        assert viewer.target_menu is not None
        viewer._close_target_menu()
        viewer._toggle_details()
        sample()
        assert not viewer.details_panel.isHidden()
        assert "Model ICRS/SSB" in viewer.info.getText()
        if os.getenv("UNIVERSE_RENDER_CAPTURE"):
            shot=PNMImage()
            assert viewer.win.getScreenshot(shot)
            shot.write(os.path.join(os.getenv("UNIVERSE_RENDER_CAPTURE"),"details-v10.png"))
        viewer._toggle_details()
        viewer.sensor_enabled=False
        viewer.view.labels=False
        viewer.radar_range_index=0
        from universe.navigation.travel import LIGHT_YEAR_M
        viewer.flight = FlightState(tuple(ORION.center_m*109.9/1300))
        viewer.flight_target = ORION.key
        viewer.flight.set_speed(1e9)
        viewer.flight.start_autopilot()
        viewer.flight.orient(tuple(ORION.center_m-np.asarray(viewer.flight.position_m)))
        viewer._reset_encounters()
        sample()
        assert len(viewer.closest_passes) == 3
        assert viewer.closest_passes["minor"].distance_m > 100*LIGHT_YEAR_M
        assert "Minor" in viewer.nav_map_details.getText()
        viewer._cycle_radar_range()
        viewer._cycle_radar_range()
        assert viewer._radar_radius() == LIGHT_YEAR_M
        sample()
        assert "FIXED" in viewer.nav_map_scale.getText()
    finally:
        viewer.destroy()
