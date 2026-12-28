import os
import sys

import numpy as np
import pytest


@pytest.mark.skipif(sys.platform != "linux" or os.getenv("UNIVERSE_RENDER_TESTS") != "1",
                    reason="optional Linux EGL software-renderer regression")
def test_cockpit_contrast_is_local_and_preserves_scene():
    from panda3d.core import CardMaker, LineSegs, OrthographicLens, PNMImage, loadPrcFileData
    from direct.gui.DirectButton import DirectButton
    from direct.gui.OnscreenText import OnscreenText
    from direct.showbase.ShowBase import ShowBase
    from universe.rendering.hud_contrast import CockpitContrast

    loadPrcFileData("", "load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nwin-size 640 480\nsync-video false")
    viewer = ShowBase()
    contrast = None
    try:
        viewer.disableMouse()
        viewer.setBackgroundColor(0,0,0,1)
        lens = OrthographicLens()
        lens.setFilmSize(2,2)
        lens.setNearFar(.1,100)
        viewer.cam.node().setLens(lens)
        viewer.camera.setPos(0,-10,0)
        viewer.camera.lookAt(0,0,0)
        maker = CardMaker("bright-half")
        maker.setFrame(0,1,-1,1)
        card = viewer.render.attachNewNode(maker.generate())
        card.setColor(1,1,1,1)
        card.setLightOff()

        def capture():
            for _ in range(3):
                viewer.graphicsEngine.renderFrame()
            shot = PNMImage()
            assert viewer.win.getScreenshot(shot)
            return np.array([[shot.getGray(x,y) for x in range(shot.getXSize())]
                             for y in range(shot.getYSize())])

        original = capture()
        contrast = CockpitContrast(viewer)
        assert contrast.available
        np.testing.assert_array_equal(capture(), original)
        color = (.86,.90,.91,1)
        caption = OnscreenText(text="TRANSPARENT INSTRUMENTS", scale=.12, pos=(0,0),
                               fg=color, mayChange=True)
        contrast.text(caption, color)
        button = DirectButton(text="Button Click", pos=(0,0,-.3), text_scale=.1,
                              text_fg=color, frameColor=(0,0,0,0))
        for name in button.components():
            if name.startswith("text"):
                contrast.text(button.component(name), color)
        button["text"] = "DYNAMIC BUTTON"
        lines = LineSegs()
        lines.setThickness(3)
        lines.setColor(1,1,1,1)
        lines.moveTo(-1,0,.4)
        lines.drawTo(1,0,.4)
        contrast.lines(viewer.aspect2d.attachNewNode(lines.create()))
        image = capture()
        h,w = image.shape
        for y0,y1 in ((int(h*.415),int(h*.53)), (int(h*.61),int(h*.7)),
                      (int(h*.29),int(h*.31))):
            assert np.count_nonzero(image[y0:y1,w//6:w//2-5] > .8) > 20
            assert np.count_nonzero(image[y0:y1,w//2+5:5*w//6] < .2) > 20
        np.testing.assert_array_equal(image[:h//5], original[:h//5])
        np.testing.assert_array_equal(image[4*h//5:], original[4*h//5:])
        caption.destroy()
        button.destroy()
    finally:
        if contrast is not None:
            contrast.close()
        viewer.destroy()
