from math import cos, sin, pi, radians, hypot
from pathlib import Path
import time

from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AmbientLight, CardMaker, DirectionalLight, Geom, GeomNode,
    GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter,
    LineSegs, TextNode, loadPrcFileData,
)
from .learning import SIZE
from .humans import HumanMesh
from .life_benchmark import (
    BenchmarkPair, DECISIONS_PER_BOT, untrained_reference, finish_benchmark,
    frame_statistics, memory_bytes, mib,
)

CELL = 2.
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


def human_geom(mesh, points):
    points = points.copy()
    points[:, 2] -= points[:, 2].min()
    normals = mesh.normals(points)
    data = GeomVertexData("human", GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(len(points))
    v = GeomVertexWriter(data, "vertex")
    n = GeomVertexWriter(data, "normal")
    c = GeomVertexWriter(data, "color")
    for pos, norm, color in zip(points, normals, mesh.colors):
        v.addData3f(*map(float, pos))
        n.addData3f(*map(float, norm))
        c.addData4f(*map(float, color))
    triangles = GeomTriangles(Geom.UHStatic)
    for face in mesh.triangles:
        triangles.addVertices(*map(int, face))
    triangles.closePrimitive()
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode("human")
    node.addGeom(geom)
    return node


class PersonVisual:
    def __init__(self, parent, name):
        self.mesh = HumanMesh.load(name.lower())
        self.actor = parent.attachNewNode(name)
        self.poses = [self.actor.attachNewNode(human_geom(self.mesh, self.mesh.pose()))]
        self.poses.extend(self.actor.attachNewNode(human_geom(
            self.mesh, self.mesh.pose(2*pi*i/8, walking=True))) for i in range(8))
        for node in self.poses[1:]:
            node.hide()
        self.frame = 0
        self.origin = self.destination = None
        self.since = 0.
        self.walking = False

    def place(self, body, now, changed_world=False, animate=False):
        x, y = body.position
        pos = (x*CELL, y*CELL, 0)
        if changed_world or self.destination is None:
            self.origin = self.destination = pos
            self.walking = False
            self.actor.setPos(*pos)
        elif pos != self.destination:
            current = self.actor.getPos()
            self.origin, self.destination = tuple(current), pos
            self.walking = True
            self.since = now
            self.actor.lookAt(*pos)
            if not animate:
                self.actor.setPos(*pos)
        elif not animate:
            self.walking = False
        if animate and self.walking:
            t = min(1., (now-self.since)/.25)
            self.actor.setPos(*(a+(b-a)*t for a, b in zip(self.origin, self.destination)))
            if t >= 1.:
                self.walking = False
        if not body.alive:
            self.walking = False
            self.actor.setP(90)
            self.actor.setZ(.20)
        else:
            self.actor.setP(0)
        frame = 1+int(now*14)%8 if self.walking else 0
        if frame != self.frame:
            self.poses[self.frame].hide()
            self.poses[frame].show()
            self.frame = frame


class Arena:
    def __init__(self, viewer, pair):
        self.viewer = viewer
        self.pair = pair
        self.root = viewer.render.attachNewNode("shared-habitat")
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
        self.people = [PersonVisual(self.root, s.bot.name) for s in pair.subjects]
        self.previous_env = None
        self.update(time.perf_counter())

    def ball(self, parent, pos, scale, color):
        node = parent.attachNewNode("resource")
        node.attachNewNode(self.viewer.sphere)
        node.setPos(*pos)
        node.setScale(*scale)
        node.setColor(*color)
        node.setTwoSided(True)
        return node

    def update(self, now, animate=False):
        env = self.pair.env
        changed = env is not self.previous_env
        if changed:
            for cell, node in self.water.items():
                node.show() if cell in env.water else node.hide()
            self.previous_env = env
        for cell, node in self.food.items():
            stock = env.food.get(cell, 0)
            if stock:
                scale = .42*(stock/7)**.35
                node.setScale(scale, scale, .24*(stock/7)**.35)
                node.show()
            else:
                node.hide()
        for person, body in zip(self.people, env.bodies):
            person.place(body, now, changed, animate)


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
        self.camera.setPos(8, -15, 17)
        self.camera.lookAt(8, 8, 0)
        light = AmbientLight("ambient")
        light.setColor((.55, .55, .55, 1))
        self.render.setLight(self.render.attachNewNode(light))
        sun = DirectionalLight("sun")
        sun.setColor((.76, .74, .67, 1))
        node = self.render.attachNewNode(sun)
        node.setHpr(-35, -55, 0)
        self.render.setLight(node)
        self.sphere = sphere_mesh()
        self.pair = BenchmarkPair()
        self.subjects = self.pair.subjects
        self.baseline = untrained_reference()
        self.arena = Arena(self, self.pair)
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
        self.follow = None
        self.view_distance = 2.8
        self.orbit = 0.
        self.accept("1", self.select_person, [0])
        self.accept("2", self.select_person, [1])
        self.accept("home", self.select_person, [None])
        self.accept("wheel_up", self.zoom, [.8])
        self.accept("wheel_down", self.zoom, [1.25])
        self.accept("arrow_left", self.rotate, [-.25])
        self.accept("arrow_right", self.rotate, [.25])
        self.taskMgr.add(self.update, "life-benchmark", sort=0)
        self.refresh("Warm-up / shared habitat and human meshes")

    def refresh(self, status):
        self.status.setText(status+f" | shared food {sum(self.pair.env.food.values())} portions")
        for subject, e, text in zip(self.subjects, self.pair.env.bodies, self.person_text):
            b = subject.bot
            text.setText(f"{b.name} | {b.decisions:,} decisions\n"
                         f"Hunger {e.hunger:.0%} | thirst {e.thirst:.0%} | fatigue {e.fatigue:.0%}\n"
                         f"Health {e.health:.0%} | learned states {len(b.q):,}")

    def toggle_live(self):
        if self.done:
            self.live = not self.live
            self.last_live = time.perf_counter()
            self.help.setText("1 Adam | 2 Eva | Home overview | Wheel zoom | Arrows orbit | Space live | Esc")

    def select_person(self, index):
        if not self.done:
            return
        self.follow = index
        self.view_distance = 2.8
        self.orbit = 0.
        if index is None:
            self.camera.setPos(8, -15, 17)
            self.camera.lookAt(8, 8, 0)
        else:
            self.update_camera()

    def zoom(self, factor):
        if self.done and self.follow is not None:
            self.view_distance = min(12., max(.65, self.view_distance*factor))

    def rotate(self, delta):
        if self.done and self.follow is not None:
            self.orbit += delta

    def update_camera(self):
        if self.follow is None:
            return
        actor = self.arena.people[self.follow].actor
        x, y, z = actor.getPos()
        angle = radians(-actor.getH())+self.orbit
        distance = self.view_distance
        height = 1.52 if distance < 1.3 else 1.03
        self.camera.setPos(x+sin(angle)*distance, y+cos(angle)*distance, z+height+.18)
        self.camera.lookAt(x, y, z+height)

    def finish(self, now):
        cpu = time.process_time()-self.cpu_start
        rss_after, peak_after = memory_bytes()
        graphics = frame_statistics(self.frames)
        gsg = self.win.getGsg()
        for field, method in (("renderer", "getDriverRenderer"), ("vendor", "getDriverVendor")):
            getter = getattr(gsg, method, None)
            graphics[field] = str(getter()) if getter is not None else None
        graphics.update(width=self.win.getXSize(), height=self.win.getYSize(),
                        world_ticks_per_frame=BATCH, sync_video_requested=False,
                        human_triangles=[p.mesh.triangle_count for p in self.arena.people],
                        human_vertices=[len(p.mesh.vertices) for p in self.arena.people],
                        cached_pose_meshes_per_person=9)
        self.report = finish_benchmark(
            self.output, self.pair, self.decisions, self.baseline,
            now-self.start, cpu, *self.memory_before, self.rss_start, rss_after,
            peak_after, graphics)
        self.done = True
        self.refresh(f"Benchmark finished | {graphics['mean_fps']:.1f} FPS | "
                     f"p95 {graphics['p95_frame_ms']:.2f} ms | RAM {mib(rss_after)}")
        self.help.setText("Results saved | 1 Adam | 2 Eva | Home overview | Wheel zoom | Arrows orbit | Space live | Esc")

    def update(self, task):
        now = time.perf_counter()
        if self.done:
            if self.live and now-self.last_live >= .25:
                self.last_live = now
                self.pair.tick()
                self.refresh("Live observation / outside benchmark")
            if self.live:
                self.arena.update(now, animate=True)
            self.update_camera()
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
            self.pair.tick()
        self.steps += count
        self.arena.update(now)
        if now-self.last_ui >= .25:
            self.last_ui = now
            elapsed = max(.001, now-self.start)
            fps = len(self.frames)/elapsed
            self.refresh(f"3D training | {self.steps:,}/{self.decisions:,} shared ticks | {fps:.0f} FPS")
        return task.cont


def run_graphical_benchmark(output, memory_before):
    viewer = LifeViewer(output, memory_before)
    try:
        viewer.run()
    finally:
        viewer.destroy()
    if not viewer.done:
        print("3D benchmark interrupted; no new complete 3D report was written.", flush=True)
