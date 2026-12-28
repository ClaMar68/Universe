from math import hypot

import numpy as np
from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectButton import DirectButton
from direct.gui.DirectFrame import DirectFrame
from direct.gui.DirectSlider import DirectSlider
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import LineSegs, TextNode, TransparencyAttrib

from universe.navigation.manual import motion_speeds, target_solution
from universe.navigation.flight import approach_duration
from universe.navigation.travel import LIGHT_SPEED_M_S
from universe.navigation.speed_scale import MAX_WARP, drive_speed, physical_speed, slider_multiple, warp_slider_step

PANEL = (.035, .047, .057, 1)
BORDER = (.115, .145, .16, 1)
TEXT = (.86, .90, .91, 1)
DIM = (.58, .69, .73, 1)
ACCENT = (.49, .85, .76, 1)
AMBER = (.96, .72, .39, 1)


def shorten(value, n):
    return value if len(value) <= n else value[:n-3] + "..."


class Cockpit:
    def __init__(self, viewer, distance_label, velocity_label, speed_label, duration_label):
        self.viewer = viewer
        self.contrast = viewer.cockpit_contrast
        self.distance_label = distance_label
        self.velocity_label = velocity_label
        self.speed_label = speed_label
        self.duration_label = duration_label
        self.root = viewer.a2dBottomCenter.attachNewNode("cockpit-instruments")
        self.last_aspect = 0.
        self.buttons = {}
        self.track = None
        self.target_velocity = None
        self.solution = None
        self.motion = None
        self.slider_step = 1
        self.panel(-1.06, 1.025)
        self.panel(0., 1.025)
        self.panel(1.06, 1.025)
        self.label("NAVIGATION", -1.53, .759, .033, DIM)
        self.label("FLIGHT CONTROL", -.47, .759, .033, DIM)
        self.label("SENSORS", .59, .759, .033, DIM)
        self.label("UTC", -.47, .712, .024, DIM)
        self.clock = self.label("", -.33, .712, .026, TEXT, True)
        self.mode = self.label("", -.47, .657, .043, ACCENT, True)
        self.target = self.label("", -1.53, .696, .047, TEXT, True)
        self.nav_range = self.label("", -1.53, .627, .041, TEXT, True)
        self.nav_angles = self.label("", -1.53, .562, .031, ACCENT, True)
        self.nav_relative = self.label("", -1.53, .512, .031, TEXT, True)
        self.nav_clearance = self.label("", -1.53, .460, .029, DIM, True)
        self.nav_notice = self.label("", -1.53, .412, .028, AMBER, True)
        self.label("MODEL FRAME: ICRS / SSB", -1.53, .352, .028, DIM)
        self.state = self.label("", -1.53, .300, .028, ACCENT, True)
        self.speed = self.label("", -.47, .597, .032, TEXT, True)
        self.object_speed = self.label("", -.47, .549, .032, TEXT, True)
        self.relative_speed = self.label("", -.47, .501, .032, TEXT, True)
        self.command = self.label("", -.47, .449, .032, ACCENT, True)
        self.warp_slider = DirectSlider(parent=self.root, pos=(0., 0, .373),
            range=(0, MAX_WARP), value=1, scrollSize=1, pageSize=1,
            frameSize=(-.455, .455, -.026, .026),
            frameColor=(.095, .15, .17, .15 if self.contrast.available else 1), frameVisibleScale=(1,.4),
            thumb_frameSize=(-.013,.013,-.024,.024), thumb_frameColor=ACCENT,
            relief=DGG.FLAT, suppressKeys=0, sortOrder=5, command=self._warp_changed)
        self.warp_slider.setTransparency(TransparencyAttrib.MAlpha)
        self.contrast.lines(self.warp_slider.component("thumb"))
        marks = LineSegs("warp-ticks")
        marks.setColor(*DIM)
        for step in range(MAX_WARP + 1):
            x = -.442 + .884 * step / MAX_WARP
            length = .015 if step in (0, 1, 5, 10, 15, 20, 25, 30) else .009
            marks.moveTo(x, 0, .346)
            marks.drawTo(x, 0, .346 - length)
        ticks = self.root.attachNewNode(marks.create())
        ticks.setBin("fixed", 3)
        self.contrast.lines(ticks)
        for step, title in ((0,"IMP"),(5,"5"),(10,"10"),(15,"15"),(20,"20"),(25,"25"),(30,"30")):
            x = -.442 + .884 * step / MAX_WARP
            label = OnscreenText(text=title, parent=self.root, pos=(x, .303), scale=.026,
                fg=DIM, align=TextNode.ACenter, sort=3)
            self.contrast.text(label, DIM)
        self.button("Targets", -1.30, .179, .46, "shift-t", viewer._open_target_menu)
        self.button("Contacts", -.82, .179, .46, "shift-n", viewer._open_contacts)
        self.button("N  Nearest", -1.30, .107, .46, "n", viewer._select_nearest_minor)
        self.button("ENTER  Acquire", -.82, .107, .46, "enter", viewer._acquire_minor)
        self.button("Details / keys", -1.30, .039, .46, "shift-d", viewer._toggle_details)
        self.button("Window only", -.82, .039, .46, "shift-h", viewer._toggle_cockpit)
        self.button("MANUAL", -.323, .245, .303, "manual", viewer._manual_flight)
        self.button("G  AUTO", 0., .245, .303, "g", viewer._start_autopilot)
        self.button("STOP", .323, .245, .303, "space", viewer._stop_flight, danger=True)
        self.button("DRIFT", -.323, .176, .303, "shift-c", viewer._toggle_inertial)
        self.button("REL", 0., .176, .303, "shift-m", viewer._toggle_relative)
        self.button("Fine", .323, .176, .303, "shift-f", viewer._toggle_fine)
        self.button("Speed -", -.323, .107, .303, "page_down", viewer._change_speed, (False,))
        self.button("B  Set speed", 0., .107, .303, "b", viewer._open_speed_entry)
        self.button("Speed +", .323, .107, .303, "page_up", viewer._change_speed, (True,))
        self.button("C  Cruise", -.323, .039, .303, "c", viewer._toggle_cruise)
        for x, multiple in ((0., .1), (.323, .3)):
            self.button(f"Impulse {multiple*100:g}%", x, .039, .303,
                        f"speed-{multiple:g}", viewer._set_preset_speed, (multiple,))
        viewer.nav_map.reparentTo(self.root)
        viewer.nav_map.setPos(.898, 0, .482)
        viewer.nav_map.setScale(.89)
        self.button("R  Map", 1.406, .689, .322, "r", viewer._toggle_radar)
        self.button("Range", 1.406, .616, .322, "shift-r", viewer._cycle_radar_range)
        self.button("X  Sensor OFF", 1.406, .543, .322, "x", viewer._toggle_sensor)
        self.button("Z  Window", 1.406, .470, .322, "z", viewer._toggle_exposure)
        self.button("L  Labels", 1.406, .397, .322, "l", viewer._toggle_labels)
        self.button("Sunlit view", 1.406, .324, .322, "shift-g", viewer._start_minor_inspection)
        self.optics = self.label("", 1.245, .253, .026, DIM, True)
        self.button("Object info / Shift+I", 1.406, .181, .322, "shift-i", viewer._show_target_info)
        self.sr_clock = self.label("", .59, .104, .027, ACCENT, True)
        self.sr_rate = self.label("", .59, .054, .026, DIM, True)
        self.resize()

    def outline(self, x, y, width, bottom, top, color, sort):
        lines = LineSegs("instrument-outline")
        lines.setColor(*color)
        lines.moveTo(x-width/2, 0, y+bottom)
        lines.drawTo(x+width/2, 0, y+bottom)
        lines.drawTo(x+width/2, 0, y+top)
        lines.drawTo(x-width/2, 0, y+top)
        lines.drawTo(x-width/2, 0, y+bottom)
        node = self.root.attachNewNode(lines.create())
        node.setBin("fixed", sort)
        node.setDepthWrite(False)
        node.setDepthTest(False)
        self.contrast.lines(node)

    def panel(self, center, width):
        if self.contrast.available:
            self.outline(center, 0., width, .002, .802, (.58,.69,.73,.60), -1)
            return
        frame = DirectFrame(parent=self.root, pos=(center, 0, 0),
                            frameSize=(-width/2, width/2, .002, .802),
                            frameColor=BORDER, relief=DGG.FLAT)
        frame.setBin("fixed",-2)
        interior=DirectFrame(parent=frame, frameSize=(-width/2+.006, width/2-.006, .008, .796),
                    frameColor=PANEL, relief=DGG.FLAT)
        interior.setBin("fixed",-1)

    def label(self, text, x, y, size, color, change=False):
        label = OnscreenText(text=text, parent=self.root, pos=(x, y), scale=size,
                            fg=color, align=TextNode.ALeft, mayChange=change, sort=3)
        self.contrast.text(label, color)
        return label

    def button(self, text, x, y, width, action, callback, args=(), danger=False):
        if self.contrast.available:
            normal = (.55, .15, .12, .12) if danger else (.085, .12, .145, 0.)
            colors = (normal, (.23, .34, .39, .20), (.14, .22, .27, .12), (.05, .06, .07, .06))
        else:
            normal = (.23, .115, .105, 1) if danger else (.085, .12, .145, 1)
            colors = (normal, (.23, .34, .39, 1), (.14, .22, .27, 1), (.05, .06, .07, 1))
        widget = DirectButton(text=text, parent=self.root, pos=(x, 0, y),
            text_scale=.028, text_pos=(0, -.009), text_fg=TEXT,
            frameSize=(-width/2, width/2, -.028, .028),
            frameColor=colors,
            relief=DGG.FLAT, suppressKeys=0, sortOrder=4,
            command=self.viewer._invoke_control, extraArgs=[action, callback, args])
        widget.setTransparency(TransparencyAttrib.MAlpha)
        if self.contrast.available:
            self.outline(x, y, width, -.028, .028, (*((.96,.72,.39) if danger else (.58,.69,.73)),.65), 4)
            for name in widget.components():
                if name.startswith("text"):
                    self.contrast.text(widget.component(name), TEXT)
        self.buttons[action] = widget
        return widget

    def _warp_changed(self):
        step = max(0, min(MAX_WARP, int(self.warp_slider.getValue() + .5)))
        if step != self.slider_step:
            self.slider_step = step
            self.viewer._invoke_control("warp-slider", self.viewer._set_preset_speed,
                                        (slider_multiple(step),))
        if self.warp_slider.getValue() != step:
            self.warp_slider.setValue(step)

    def sync_warp_slider(self, multiple):
        step = warp_slider_step(multiple)
        self.slider_step = step
        if self.warp_slider.getValue() != step:
            self.warp_slider.setValue(step)

    def resize(self):
        aspect = self.viewer.getAspectRatio()
        if aspect != self.last_aspect:
            self.root.setScale(min(1., aspect / 1.6))
            self.last_aspect = aspect

    def update(self, sample, positions):
        self.resize()
        v = self.viewer
        self.clock.setText(sample.utc.strftime("%Y-%m-%d  %H:%M:%S"))
        self.buttons["x"]["text"] = "X  Sensor ON" if v.sensor_enabled else "X  Sensor OFF"
        self.buttons["z"]["text"] = ("Z  Window", "Z  Wide", "Z  Deep")[v.exposure_index]
        self.buttons["l"]["text"] = "L  Labels ON" if v.view.labels else "L  Labels OFF"
        self.optics.setText(f"{v.sensor_count:,} contacts" if v.sensor_enabled else "Sensor hidden")
        self.buttons["shift-f"]["text"] = "Fine ON" if v.fine_control else "Fine OFF"
        self.buttons["shift-m"]["text"] = "REL ON" if v.relative_assist else "REL OFF"
        flight = v.flight
        clock = v.sublight_clock
        self.sr_clock.setText("" if flight is None else f"SR clock (sublight): {self.duration_label(clock.proper_seconds)}")
        self.sr_rate.setText("" if flight is None else "FTL segment: no physical clock" if clock.rate is None else f"Clock rate: {clock.rate:.6f} | excluded {self.duration_label(clock.excluded_seconds)}")
        if flight is None:
            self.track = None
            self.target_velocity = None
            self.solution = None
            self.motion = None
            self.sync_warp_slider(v.flight_speed_c)
            self.mode.setText("ORBIT VIEW")
            self.target.setText(shorten(v.view.focus.title(), 30))
            self.nav_range.setText("Range  " + self.distance_label(v.view.distance_m))
            self.nav_angles.setText("Camera orbit / zoom")
            self.nav_relative.setText("")
            self.nav_clearance.setText("Select MANUAL to enter free flight")
            self.nav_notice.setText("")
            self.speed.setText("Ship  --")
            self.object_speed.setText("Target  --")
            self.relative_speed.setText("Relative  --")
            self.command.setText("Set  " + drive_speed(v.flight_speed_c))
            self.state.setText("Camera view, not ship movement")
            self.buttons["shift-c"]["text"] = "DRIFT"
            return
        target = v._target_position(positions)
        key = (v.flight_target, v.minor_target_index, v.stellar_target_index, v.extra_target_index)
        if self.track is None or self.track[0] != key or sample.unix_ns < self.track[1]:
            self.track = (key, sample.unix_ns, np.asarray(target))
            self.target_velocity = None
        elif sample.unix_ns - self.track[1] >= 100_000_000:
            delta = (sample.unix_ns - self.track[1]) / 1e9
            self.target_velocity = (np.asarray(target)-self.track[2])/delta
            self.track = (key, sample.unix_ns, np.asarray(target))
        known_velocity = v._target_velocity()
        if known_velocity is not None:
            self.target_velocity = known_velocity
        self.solution = target_solution(flight, target, self.target_velocity)
        self.motion = motion_speeds(flight.velocity_m_s, self.target_velocity)
        solution = self.solution
        if v.galaxy_overview:
            mode = "GALAXY MAP"
        elif flight.autopilot:
            mode = "AUTOPILOT"
        elif flight.arrived:
            mode = "TARGET HOLD"
        elif flight.cruise:
            mode = "CRUISE"
        elif flight.inertial:
            mode = "MANUAL / DRIFT"
        elif v.relative_assist:
            mode = "MANUAL / REL"
        else:
            mode = "MANUAL / ASSIST"
        self.mode.setText(mode)
        self.target.setText(shorten(v._target_name(), 29))
        self.nav_range.setText("Range  " + self.distance_label(solution.distance_m))
        self.nav_angles.setText(f"AZ {solution.bearing_deg:+.2f}°   EL {solution.elevation_deg:+.2f}°")
        if solution.closing_m_s is None:
            self.nav_relative.setText("Relative motion: acquiring")
        else:
            word = "Closing" if solution.closing_m_s >= 0. else "Opening"
            self.nav_relative.setText(f"{word}  {self.velocity_label(abs(solution.closing_m_s))}")
        if v.flight_target == "minor-object":
            radius = float(v.minor_population.radius[v.minor_target_index])
            self.nav_clearance.setText(f"Surface clearance  {self.distance_label(max(0.,solution.distance_m-radius))}")
        else:
            self.nav_clearance.setText("To approach limit  " + self.distance_label(flight.remaining_m(target, v._stop_radius())))
        if flight.autopilot and flight.speed.meters_per_second>0.:
            target=v._navigation_target(positions)
            radius=v._navigation_stop_radius()
            distance=hypot(*(np.asarray(target)-np.asarray(flight.position_m)))
            seconds=(approach_duration(distance,radius,flight.speed.meters_per_second)
                     if v._smooth_approach() else flight.remaining_m(target,radius)/flight.speed.meters_per_second)
            self.nav_notice.setText("ETA  "+self.duration_label(seconds))
        elif v.contact_notice.startswith("No small body"):
            self.nav_notice.setText(v.contact_notice)
        elif v.flight_target=="minor-object" and solution.closing_m_s is not None:
            self.nav_notice.setText("Lateral relative  "+self.velocity_label(solution.transverse_m_s))
        else:
            self.nav_notice.setText(shorten(v.contact_notice, 40))
        speed = self.motion.ship_m_s
        self.speed.setText("Ship  " + drive_speed(speed / LIGHT_SPEED_M_S))
        self.object_speed.setText("Target  " + ("Acquiring" if self.motion.target_m_s is None
                                  else physical_speed(self.motion.target_m_s)))
        self.relative_speed.setText("Relative  " + ("Acquiring" if self.motion.relative_m_s is None
                                    else physical_speed(self.motion.relative_m_s)))
        self.command.setText(("Rel set  " if v.relative_assist else "Set  ") +
                             drive_speed(flight.speed.light_speed_multiple))
        self.sync_warp_slider(flight.speed.light_speed_multiple)
        self.state.setText(f"Roll {flight.roll_deg:.1f}°  |  FTL model" if
                           speed >= LIGHT_SPEED_M_S or flight.speed.light_speed_multiple >= 1.
                           else f"Roll {flight.roll_deg:.1f}°  |  Ins/Del | W/S A/D Q/E")
        self.buttons["shift-c"]["text"] = "DRIFT ON" if flight.inertial else "DRIFT OFF"
