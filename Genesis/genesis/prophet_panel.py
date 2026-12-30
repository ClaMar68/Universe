from textwrap import fill

from direct.gui.DirectGui import DirectFrame, DirectEntry, DirectButton
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode


class ProphetPanel:
    def __init__(self,viewer):
        self.viewer=viewer
        self.dialogue=viewer.pair.prophet
        self.visible=False
        self.editing=False
        self.last_count=-1
        self.frame=DirectFrame(parent=viewer.aspect2d,frameSize=(-.91,.91,-.45,.43),
                               frameColor=(.035,.053,.069,.97),pos=(0,0,-.06))
        OnscreenText(parent=self.frame,text="EVA | PROPHETENKANAL",pos=(-.85,.35),scale=.052,
                     align=TextNode.ALeft,fg=(.84,.93,.97,1))
        OnscreenText(parent=self.frame,text="Nur vorhandene Handlungen | kein direkter Eingriff",pos=(-.85,.28),
                     scale=.034,align=TextNode.ALeft,fg=(.63,.76,.83,1))
        self.transcript=OnscreenText(parent=self.frame,text="",pos=(-.85,.20),scale=.037,
                                    align=TextNode.ALeft,fg=(.92,.94,.96,1),mayChange=True)
        self.entry=DirectEntry(parent=self.frame,initialText="",scale=.042,width=32,numLines=1,
                               pos=(-.85,0,-.275),focus=0,command=self.send,
                               focusInCommand=self.begin_edit,focusOutCommand=self.end_edit,
                               frameColor=(.12,.17,.21,1),text_fg=(.98,.98,.98,1))
        self.send_button=DirectButton(parent=self.frame,text="Senden",scale=.045,pos=(.68,0,-.27),
                                      command=self.send_current,frameColor=(.18,.36,.41,1),text_fg=(1,1,1,1))
        DirectButton(parent=self.frame,text="X",scale=.045,pos=(.84,0,.35),command=self.close,
                     frameColor=(.22,.25,.28,1),text_fg=(1,1,1,1))
        OnscreenText(parent=self.frame,text="Beispiele: Nimm einen Stock | Erforsche Feuer | Was weißt du über Feuer?",
                     pos=(-.85,-.37),scale=.030,align=TextNode.ALeft,fg=(.71,.81,.86,1))
        OnscreenText(parent=self.frame,text="Beim Schreiben pausiert die Simulation. Enter sendet, Esc schließt.",
                     pos=(-.85,-.415),scale=.029,align=TextNode.ALeft,fg=(.63,.76,.83,1))
        self.frame.hide()

    def begin_edit(self):
        if self.visible:
            self.editing=True
            self.viewer.next_tick=None

    def end_edit(self):
        self.editing=False
        self.viewer.next_tick=None

    def toggle(self):
        if self.editing:
            return
        if self.visible:
            self.close()
        else:
            self.visible=True
            self.frame.show()
            self.refresh()
            self.begin_edit()
            self.entry["focus"]=1

    def close(self):
        self.visible=False
        self.entry["focus"]=0
        self.editing=False
        self.frame.hide()
        self.viewer.next_tick=None

    def send_current(self):
        self.send(self.entry.get())

    def send(self,text):
        self.dialogue.submit(self.viewer.pair.env,text,self.viewer.pair.subjects[1].bot)
        self.entry.enterText("")
        self.entry["focus"]=0
        self.end_edit()
        self.refresh()

    def refresh(self):
        if not self.visible or len(self.dialogue.history)==self.last_count:
            return
        self.last_count=len(self.dialogue.history)
        lines=[]
        for m in self.dialogue.history[-6:]:
            lines.extend(fill(f"{m['speaker']}: {m['text']}",width=72,subsequent_indent="  ").splitlines())
        self.transcript.setText("\n".join(lines[-8:]) if lines else "Du kannst Eva eine Nachricht schicken.")
