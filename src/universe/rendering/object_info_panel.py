from textwrap import wrap

from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectButton import DirectButton
from direct.gui.DirectFrame import DirectFrame
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode


class ObjectInfoPanel:
    def __init__(self, viewer):
        self.viewer = viewer
        self.key = None
        self.height = .96
        self.root = DirectFrame(parent=viewer.a2dTopLeft,pos=(.045,0,-.045),
            frameSize=(0,1.52,-.96,0),frameColor=(.035,.051,.064,.98),sortOrder=65)
        self.title = OnscreenText(text="",parent=self.root,pos=(.045,-.065),scale=.043,
            align=TextNode.ALeft,fg=(.86,.94,.96,1),mayChange=True,sort=66)
        self.body = OnscreenText(text="",parent=self.root,pos=(.045,-.16),scale=.031,
            align=TextNode.ALeft,fg=(.82,.89,.92,1),mayChange=True,sort=66)
        self.live = OnscreenText(text="",parent=self.root,pos=(.045,-.865),scale=.029,
            align=TextNode.ALeft,fg=(.49,.85,.76,1),mayChange=True,sort=66)
        DirectButton(text="Close",parent=self.root,pos=(1.34,0,-.065),text_scale=.029,
            text_pos=(0,-.009),frameSize=(-.13,.13,-.032,.032),text_fg=(.86,.94,.96,1),
            frameColor=(.10,.17,.21,1),relief=DGG.FLAT,command=self.close,sortOrder=67)
        self.root.hide()

    def show(self, key, info):
        self.key = key
        self.title.setText(info.name)
        self.title.setScale(min(.043,1.12/max(self.title.textNode.getWidth(),.01)))
        lines = [info.category+" | "+info.status,""]
        lines += wrap(info.description,61)
        for fact in info.facts:
            lines += wrap(fact,61)
        if info.sources:
            lines += ["","Sources (catalogue / research):"]
            for source in info.sources:
                lines += wrap(source,61,break_on_hyphens=False)
        self.body.setText("\n".join(lines))
        scale = min(.036,.67/max(1,len(lines)))
        width = self.body.textNode.getWidth()
        scale = min(scale,1.42/max(width,.01))
        self.body.setScale(scale)
        self.height = min(.96,.27+len(lines)*scale*1.1)
        self.root["frameSize"] = (0,1.52,-self.height,0)
        self.live.setPos(.045,-self.height+.09)
        self.live.setText("")
        self.root.show()
        self.resize()

    def resize(self):
        self.root.setScale(min(1.,self.viewer.getAspectRatio()/1.45))

    def close(self):
        self.root.hide()
        self.key = None

    def contains(self, x, y):
        if self.key is None:
            return False
        aspect = self.viewer.getAspectRatio()
        scale = self.root.getSx()
        return -aspect+.045 <= x <= -aspect+.045+1.52*scale and 1-.045-self.height*scale <= y <= 1-.045
