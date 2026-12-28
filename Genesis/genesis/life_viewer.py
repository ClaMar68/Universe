from math import cos, sin, pi
from pathlib import Path
import time

from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AmbientLight, CardMaker, DirectionalLight, Geom, GeomNode,
    GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter,
    LineSegs, TextNode, loadPrcFileData,
)
from .learning import SIZE, Learner, ACTIONS
from .life_benchmark import (
    BenchmarkSubject, DECISIONS_PER_BOT, evaluate, finish_benchmark,
    frame_statistics, memory_bytes, mib,
)

CELL = 2.
ARENA_SPACING = 22.
BATCH = 25


def sphere_mesh():
    data = GeomVertexData("unit-sphere", GeomVertexFormat.getV3n3(), Geom.UHStatic)
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    rings, sides = 10, 16
    for ring in range(rings+1):
        angle = pi*ring/rings
        for side in range(sides+1):
            phi = 2*pi*side/sides
            point = (sin(angle)*cos(phi), sin(angle)*sin(phi), cos(angle))
            v.addData3f(*point)
            n.addData3f(*point)
    triangles = GeomTriangles(Geom.UHStatic)
    for ring in range(rings):
        for side in range(sides):
            a = ring*(sides+1)+side
            b = a+sides+1
            if ring > 0:
                triangles.addVertices(a, b, a+1)
            if ring < rings-1:
                triangles.addVertices(a+1, b, b+1)
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("sphere")
    node.addGeom(geom)
    return node


class Arena:
    def __init__(self, viewer, subject, offset, color):
        self.viewer = viewer
        self.subject = subject
        self.root = viewer.render.attachNewNode(subject.bot.name)
        self.root.setX(offset)
        card = CardMaker("ground")
        card.setFrame(-CELL/2, (SIZE-.5)*CELL, -CELL/2, (SIZE-.5)*CELL)
        ground = self.root.attachNewNode(card.generate())
        ground.setP(-90)
        ground.setColor(.30, .40, .25, 1)
        ground.setTwoSided(True)
        grid = LineSegs("cell-grid")
        grid.setColor(.37, .48, .32, 1)
        for i in range(SIZE+1):
            p = (i-.5)*CELL
            grid.moveTo(p, -CELL/2, .015)
            grid.drawTo(p, (SIZE-.5)*CELL, .015)
            grid.moveTo(-CELL/2, p, .015)
            grid.drawTo((SIZE-.5)*CELL, p, .015)
        self.root.attachNewNode(grid.create())
        self.food = {}
        self.water = {}
        for y in range(SIZE):
            for x in range(SIZE):
                p = (x, y)
                self.food[p] = self.ball(self.root, (x*CELL-.42, y*CELL, .24),
                                         (.42, .42, .24), (.37, .72, .24, 1))
                self.water[p] = self.ball(self.root, (x*CELL+.42, y*CELL, .055),
                                          (.54, .54, .055), (.16, .55, .81, 1))
        self.actor = self.root.attachNewNode("humanoid")
        self.ball(self.actor, (0, 0, 1.22), (.25, .17, .37), color)
        self.ball(self.actor, (0, 0, 1.71), (.14, .14, .17), (.78, .68, .55, 1))
        for side in (-1, 1):
            self.ball(self.actor, (.32*side, 0, 1.18), (.085, .085, .31), color)
            self.ball(self.actor, (.13*side, 0, .48), (.10, .12, .46), (.25, .28, .32, 1))
            self.ball(self.actor, (.13*side, -.05, .09), (.11, .17, .09), (.19, .20, .22, 1))
        self.previous_env = None
        self.previous_position = None
        self.update()

    def ball(self, parent, pos, scale, color):
        node = parent.attachNewNode("part")
        node.attachNewNode(self.viewer.sphere)
        node.setPos(*pos)
        node.setScale(*scale)
        node.setColor(*color)
        node.setTwoSided(True)
        return node

    def update(self):
        env = self.subject.env
        if env is not self.previous_env:
            for cell, node in self.water.items():
                node.show() if cell in env.water else node.hide()
            self.previous_env = env
            self.previous_position = None
        for cell, node in self.food.items():
            node.show() if env.food.get(cell, 0) > 0 else node.hide()
        x, y = env.position
        pos = (x*CELL, y*CELL, 0)
        if self.previous_position is not None and pos != self.previous_position:
            self.actor.setPos(*self.previous_position)
            self.actor.lookAt(*pos)
        self.actor.setPos(*pos)
        self.previous_position = pos


class LifeViewer(ShowBase):
    def __init__(self, output, memory_before, decisions=DECISIONS_PER_BOT):
        if type(decisions) is not int or decisions <= 0:
            raise ValueError("Positive decision count required")
        loadPrcFileData("", "window-title Genesis | Adam and Eva | 3D performance test\n"
                           "win-size 1440 900\nsync-video false\n"
                           "show-frame-rate-meter false\naudio-library-name null")
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(.12, .16, .20, 1)
        self.camLens.setFov(62)
        self.camLens.setNearFar(.1, 160)
        self.camera.setPos(19, -31, 33)
        self.camera.lookAt(19, 8, 0)
        light = AmbientLight("ambient")
        light.setColor((.55, .55, .55, 1))
        self.render.setLight(self.render.attachNewNode(light))
        sun = DirectionalLight("sun")
        sun.setColor((.76, .74, .67, 1))
        node = self.render.attachNewNode(sun)
        node.setHpr(-35, -55, 0)
        self.render.setLight(node)
        self.sphere = sphere_mesh()
        self.subjects = [BenchmarkSubject("Adam", 1729), BenchmarkSubject("Eva", 2718)]
        self.baseline = evaluate(Learner("Untrained reference", 123))
        self.arenas = [Arena(self, self.subjects[0], 0, (.24, .45, .79, 1)),
                       Arena(self, self.subjects[1], ARENA_SPACING, (.77, .39, .25, 1))]
        self.title = OnscreenText(text="GENESIS / ADAM & EVA", parent=self.a2dTopLeft,
                                  pos=(.05, -.09), scale=.057, align=TextNode.ALeft,
                                  fg=(.94, .96, .98, 1))
        self.status = OnscreenText(text="", parent=self.a2dTopLeft, pos=(.05, -.16),
                                   scale=.039, align=TextNode.ALeft, mayChange=True,
                                   fg=(.90, .94, .98, 1))
        self.person_text = [
            OnscreenText(text="", parent=self.a2dBottomLeft, pos=(.08, .27), scale=.040,
                         align=TextNode.ALeft, mayChange=True, fg=(.86, .93, 1, 1)),
            OnscreenText(text="", parent=self.a2dBottomRight, pos=(-.08, .27), scale=.040,
                         align=TextNode.ARight, mayChange=True, fg=(1, .87, .78, 1)),
        ]
        self.help = OnscreenText(text="Green: food | Blue: water | Esc: exit",
                                  parent=self.a2dBottomCenter, pos=(0, .055), scale=.033,
                                  fg=(.91, .94, .96, 1), align=TextNode.ACenter,
                                  mayChange=True)
        self.output = Path(output)/"life-test"/"3d"
        self.memory_before = memory_before
        self.decisions = decisions
        self.frames = []
        self.done = False
        self.live = False
        self.warmup = 30
        self.steps = 0
        self.start = None
        self.last = None
        self.cpu_start = None
        self.rss_start = None
        self.last_ui = 0.
        self.last_live = 0.
        self.report = None
        self.accept("escape", self.userExit)
        self.accept("space", self.toggle_live)
        self.taskMgr.add(self.update, "life-benchmark", sort=0)
        self.refresh("Warm-up / preparing identical test subjects")

    def refresh(self, status):
        self.status.setText(status)
        for subject, text in zip(self.subjects, self.person_text):
            e, b = subject.env, subject.bot
            text.setText(f"{b.name} | {b.decisions:,} decisions\n"
                         f"Hunger {e.hunger:.0%} | thirst {e.thirst:.0%} | fatigue {e.fatigue:.0%}\n"
                         f"Health {e.health:.0%} | learned states {len(b.q):,}")

    def toggle_live(self):
        if self.done:
            self.live = not self.live
            self.last_live = time.perf_counter()
            self.help.setText("Green: food | Blue: water | Space: pause/resume | Esc: exit")

    def finish(self, now):
        cpu = time.process_time()-self.cpu_start
        rss_after, peak_after = memory_bytes()
        graphics = frame_statistics(self.frames)
        gsg = self.win.getGsg()
        for field, method in (("renderer", "getDriverRenderer"), ("vendor", "getDriverVendor")):
            getter = getattr(gsg, method, None)
            graphics[field] = str(getter()) if getter is not None else None
        graphics.update(width=self.win.getXSize(), height=self.win.getYSize(),
                        decisions_per_bot_per_frame=BATCH, sync_video_requested=False)
        self.report = finish_benchmark(
            self.output, self.subjects, self.decisions, self.baseline,
            now-self.start, cpu, *self.memory_before, self.rss_start, rss_after,
            peak_after, graphics)
        self.done = True
        self.refresh(f"Benchmark finished | {graphics['mean_fps']:.1f} FPS | "
                     f"p95 {graphics['p95_frame_ms']:.2f} ms | RAM {mib(rss_after)}")
        self.help.setText("Results saved | Space: start/stop slow observation (not measured) | Esc: exit")

    def update(self, task):
        now = time.perf_counter()
        if self.done:
            if self.live and now-self.last_live >= .25:
                self.last_live = now
                for subject, arena in zip(self.subjects, self.arenas):
                    subject.tick()
                    arena.update()
                self.refresh("Live observation / outside benchmark")
            return task.cont
        if self.warmup > 0:
            self.warmup -= 1
            return task.cont
        if self.start is None:
            self.rss_start, _ = memory_bytes()
            self.start = self.last = time.perf_counter()
            self.cpu_start = time.process_time()
        else:
            self.frames.append(max(1e-9, now-self.last))
            self.last = now
            if self.steps == self.decisions:
                self.finish(now)
                return task.cont
        count = min(BATCH, self.decisions-self.steps)
        for _ in range(count):
            for subject in self.subjects:
                subject.tick()
        self.steps += count
        for arena in self.arenas:
            arena.update()
        if now-self.last_ui >= .25:
            self.last_ui = now
            elapsed = max(.001, now-self.start)
            fps = len(self.frames)/elapsed
            self.refresh(f"3D training | {self.steps:,}/{self.decisions:,} per bot | {fps:.0f} FPS")
        return task.cont


def run_graphical_benchmark(output, memory_before):
    viewer = LifeViewer(output, memory_before)
    try:
        viewer.run()
    finally:
        viewer.destroy()
    if not viewer.done:
        print("3D benchmark interrupted; no new complete 3D report was written.", flush=True)
