"""WASD Keyboard Teleoperation for cadenza robots.

Run with:  mjpython teleop.py [--robot go1|g1] [--speed 1.2]

Controls
────────────────────────────────────────────────
  W / S       Walk forward / backward  (hold for continuous)
  A / D       Turn + walk in direction
  Q / E       Sidestep left / right
  T           Trot (fast gait)
  G           Stand up
  B           Sit down
  L           Lie down
  J           Jump
  H           Shake hand
  R           Rear up
  + / -       Increase / decrease speed (0.1 steps)
  SPACE       Emergency stop — robot sits immediately
  ESC         Quit
────────────────────────────────────────────────
"""
from __future__ import annotations

import argparse
import queue
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field

try:
    import mujoco as _mujoco
    import cadenza
    from pynput import keyboard as kb
    from rich.columns import Columns
    from rich.console import Console
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
except ImportError as exc:
    print(f"Missing dependency: {exc.name}\nRun: pip install cadenza-lab pynput rich")
    sys.exit(1)


# ── Persistent sim patch ─────────────────────────────────────────────────────

def _patch_go1_continuous() -> None:
    """Patch Go1.run to maintain a single persistent sim.

    Without this, every robot.run() call creates a fresh Sim("go1") and the
    robot resets to its spawn pose. With this patch the model/data object is
    shared across all calls, so position and velocity carry over — continuous
    motion instead of per-command restarts.
    """
    from cadenza.go1 import Go1
    from cadenza.sim import Sim, get_library

    _state: dict = {}

    class _NullViewer:
        """Headless viewer: steps physics without rendering."""
        cam = _mujoco.MjvCamera()
        def is_running(self) -> bool: return True
        def sync(self) -> None: pass

    _nv = _NullViewer()

    def _continuous_run(self, sequence, vla=False):
        if "sim" not in _state:
            _state["sim"] = Sim("go1", xml_path=self._xml_path)
            _state["lib"] = get_library("go1")
        sim, lib = _state["sim"], _state["lib"]
        steps = self._normalize_sequence(sequence)
        for item in steps:
            if isinstance(item, list):
                self._execute_concurrent(item, sim, lib, _nv)
            else:
                self._execute_single(item, sim, lib, _nv)

    Go1.run = _continuous_run


# ── Constants ────────────────────────────────────────────────────────────────

STEP_DIST  = 0.35   # metres per hold-step / turn-walk distance
MIN_SPEED  = 0.4
MAX_SPEED  = 2.5
SPEED_STEP = 0.1

KEY_LABELS: dict[str, tuple[str, str]] = {
    "w": ("W", "Walk fwd (hold)"),
    "s": ("S", "Walk bwd (hold)"),
    "a": ("A", "Turn L + walk"),
    "d": ("D", "Turn R + walk"),
    "q": ("Q", "Sidestep left"),
    "e": ("E", "Sidestep right"),
    "t": ("T", "Trot"),
    "g": ("G", "Stand up"),
    "b": ("B", "Sit down"),
    "l": ("L", "Lie down"),
    "j": ("J", "Jump"),
    "h": ("H", "Shake hand"),
    "r": ("R", "Rear up"),
    " ": ("SPC", "E-Stop"),
    "+": ("+", "Speed +0.1"),
    "-": ("-", "Speed −0.1"),
}


# ── Shared state ─────────────────────────────────────────────────────────────

@dataclass
class TeleopState:
    speed:          float          = 1.2
    current_action: str            = "—"
    history:        deque          = field(default_factory=lambda: deque(maxlen=10))
    estop:          bool           = False
    running:        bool           = True
    step_count:     int            = 0
    held_move:      set            = field(default_factory=set)
    held_lock:      threading.Lock = field(default_factory=threading.Lock)


# ── Action builder ───────────────────────────────────────────────────────────

def make_actions(robot, ch: str, state: TeleopState) -> list | None:
    s, d = state.speed, STEP_DIST
    match ch:
        case "w": return [robot.walk_forward(speed=s, distance_m=d)]
        case "s": return [robot.walk_backward(speed=s, distance_m=d)]
        case "a": return [robot.turn_left()]
        case "d": return [robot.turn_right()]
        case "q": return [robot.side_step_left()]
        case "e": return [robot.side_step_right()]
        case "t": return [robot.trot_forward(speed=s, distance_m=d)]
        case "g": return [robot.stand()]
        case "b": return [robot.sit()]
        case "l": return [robot.lie_down()]
        case "j": return [robot.jump(speed=s)]
        case "h": return [robot.shake_hand()]
        case "r": return [robot.rear_up()]
        case _:   return None


# ── Rich UI ──────────────────────────────────────────────────────────────────

def build_ui(state: TeleopState) -> Panel:
    keys = Table(show_header=False, box=None, padding=(0, 1))
    keys.add_column("Key", style="bold cyan", width=5)
    keys.add_column("Action", style="white")
    for ch, (label, desc) in KEY_LABELS.items():
        keys.add_row(label, desc)

    filled = int((state.speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED) * 12)
    bar = "█" * filled + "░" * (12 - filled)

    with state.held_lock:
        held = frozenset(state.held_move)
    held_str = (
        f"[bold green]{'  '.join(k.upper() for k in sorted(held))}[/bold green]"
        if held else "[dim]none[/dim]"
    )

    status = Table(show_header=False, box=None, padding=(0, 1))
    status.add_column("Field", style="bold", width=14)
    status.add_column("Value")
    status.add_row("Speed",     f"[green]{state.speed:.1f} m/s[/green]  [{bar}]")
    status.add_row("Held",      held_str)
    status.add_row("Executing", f"[bold yellow]{state.current_action}[/bold yellow]")
    estop_str = (
        "[bold red]● ACTIVE — press G to resume[/bold red]"
        if state.estop else "[dim]off[/dim]"
    )
    status.add_row("E-Stop",   estop_str)
    status.add_row("Commands", str(state.step_count))

    hist = Text()
    for i, cmd in enumerate(list(state.history)):
        alpha = max(255 - i * 22, 60)
        hist.append(f"  {cmd}\n", style=f"rgb({alpha},{alpha},{alpha})")
    status.add_row("History", hist)

    return Panel(
        Columns([keys, status], equal=False, expand=True),
        title="[bold blue] Cadenza Keyboard Teleop [/bold blue]",
        subtitle="[dim]W/S=hold  A/D=turn+walk  ESC=quit[/dim]",
        border_style="blue",
    )


# ── Worker thread ─────────────────────────────────────────────────────────────

def command_worker(robot, cmd_queue: queue.Queue, state: TeleopState) -> None:
    prev_was_moving = False
    while state.running:
        # Explicit queue has priority (tap actions, e-stop, A/D turn+walk)
        try:
            payload = cmd_queue.get_nowait()
            if payload is None:
                break
            label, actions = payload
            state.current_action = label
            try:
                robot.run(actions)
            except Exception as exc:
                state.current_action = f"ERR: {exc}"
                time.sleep(0.5)
            state.current_action = "—"
            prev_was_moving = False
            continue
        except queue.Empty:
            pass

        if state.estop or not state.running:
            time.sleep(0.02)
            continue

        # Continuous hold movement for W / S
        with state.held_lock:
            held = frozenset(state.held_move)

        s, d = state.speed, STEP_DIST
        if "w" in held:
            state.current_action = "Walk forward"
            try:
                robot.run([robot.walk_forward(speed=s, distance_m=d)])
            except Exception as exc:
                state.current_action = f"ERR: {exc}"
                time.sleep(0.2)
            state.current_action = "—"
            prev_was_moving = True
        elif "s" in held:
            state.current_action = "Walk backward"
            try:
                robot.run([robot.walk_backward(speed=s, distance_m=d)])
            except Exception as exc:
                state.current_action = f"ERR: {exc}"
                time.sleep(0.2)
            state.current_action = "—"
            prev_was_moving = True
        elif prev_was_moving:
            # Key released — finish step, then stand to settle
            state.current_action = "Stand (settle)"
            try:
                robot.run([robot.stand()])
            except Exception:
                pass
            state.current_action = "—"
            prev_was_moving = False
        else:
            time.sleep(0.02)


# ── Keyboard listener ─────────────────────────────────────────────────────────

def make_listener(robot, cmd_queue: queue.Queue, state: TeleopState) -> kb.Listener:
    def _drain():
        while not cmd_queue.empty():
            try:
                cmd_queue.get_nowait()
            except queue.Empty:
                break

    def on_press(key):
        if not state.running:
            return False

        if isinstance(key, kb.KeyCode):
            ch = key.char or ""
        elif key == kb.Key.space:
            ch = " "
        else:
            return
        ch = ch.lower()

        # E-Stop
        if ch == " ":
            state.estop = True
            with state.held_lock:
                state.held_move.clear()
            _drain()
            cmd_queue.put_nowait(("E-STOP", [robot.sit()]))
            state.history.appendleft("[bold red]E-STOP[/bold red]")
            return

        if state.estop:
            if ch == "g":
                state.estop = False
                state.history.appendleft("E-Stop cleared")
                cmd_queue.put_nowait(("Stand", [robot.stand()]))
            return

        # Speed controls
        if ch == "+":
            state.speed = min(MAX_SPEED, round(state.speed + SPEED_STEP, 1))
            state.history.appendleft(f"Speed → {state.speed} m/s")
            return
        if ch == "-":
            state.speed = max(MIN_SPEED, round(state.speed - SPEED_STEP, 1))
            state.history.appendleft(f"Speed → {state.speed} m/s")
            return

        # W/S — add to held set; worker polls and executes continuously
        if ch in ("w", "s"):
            with state.held_lock:
                state.held_move.add(ch)
            state.history.appendleft(KEY_LABELS[ch][1])
            state.step_count += 1
            return

        # A/D — turn in direction then walk forward
        s, d = state.speed, STEP_DIST * 0.7
        if ch == "a":
            actions = [robot.turn_left(), robot.walk_forward(speed=s, distance_m=d)]
            label = "Turn L + walk"
            state.history.appendleft(label)
            state.step_count += 1
            if not cmd_queue.full():
                cmd_queue.put_nowait((label, actions))
            return
        if ch == "d":
            actions = [robot.turn_right(), robot.walk_forward(speed=s, distance_m=d)]
            label = "Turn R + walk"
            state.history.appendleft(label)
            state.step_count += 1
            if not cmd_queue.full():
                cmd_queue.put_nowait((label, actions))
            return

        # All other tap actions
        actions = make_actions(robot, ch, state)
        if actions is None:
            return
        label = KEY_LABELS.get(ch, (ch, ch))[1]
        state.history.appendleft(label)
        state.step_count += 1
        if not cmd_queue.full():
            cmd_queue.put_nowait((label, actions))

    def on_release(key):
        # Remove W/S from held set so worker stops looping and issues a stand
        if isinstance(key, kb.KeyCode):
            ch = (key.char or "").lower()
            if ch in ("w", "s"):
                with state.held_lock:
                    state.held_move.discard(ch)
                return
        if key == kb.Key.esc:
            state.running = False
            with state.held_lock:
                state.held_move.clear()
            cmd_queue.put(None)
            return False

    return kb.Listener(on_press=on_press, on_release=on_release)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Cadenza keyboard teleop")
    parser.add_argument("--robot", choices=["go1", "g1"], default="go1")
    parser.add_argument("--speed", type=float, default=1.2, help="Initial speed (m/s)")
    args = parser.parse_args()

    if args.robot == "go1":
        _patch_go1_continuous()
    robot = cadenza.go1() if args.robot == "go1" else cadenza.g1()
    state = TeleopState(speed=args.speed)

    cmd_queue: queue.Queue = queue.Queue(maxsize=1)

    worker = threading.Thread(
        target=command_worker, args=(robot, cmd_queue, state), daemon=True
    )
    worker.start()

    listener = make_listener(robot, cmd_queue, state)
    listener.start()

    console = Console()
    with Live(build_ui(state), console=console, refresh_per_second=15, screen=True) as live:
        try:
            while state.running:
                live.update(build_ui(state))
                time.sleep(0.05)
        except KeyboardInterrupt:
            state.running = False

    listener.stop()
    with state.held_lock:
        state.held_move.clear()
    cmd_queue.put(None)
    worker.join(timeout=2)
    console.print(f"\n[green]Session ended.[/green] Commands sent: {state.step_count}")


if __name__ == "__main__":
    main()
