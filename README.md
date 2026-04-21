# cadenza-teleop

![Python](https://img.shields.io/badge/python-3.10+-blue) ![License](https://img.shields.io/badge/license-Apache%202.0-green) ![cadenza-lab](https://img.shields.io/badge/cadenza--lab-latest-orange)

**cadenza-teleop** gives you **real-time WASD keyboard control** over a cadenza Go1 or G1 robot in under a minute of setup. **Hold `W`/`S`** for continuous forward/backward movement — the robot keeps walking until you release, then lands the current step and stands to settle. **`A`/`D`** turn the robot in the target direction then walk forward in one smooth motion. Every keypress dispatches through a **background worker thread**, so input never blocks the UI. A live [Rich](https://github.com/Textualize/rich) dashboard shows speed, held keys, the executing action, e-stop status, and a rolling command history.

---

**Go1 quadruped** — terminal panel on the left shows each keypress and the executing cadenza action alongside the sim:

![demo](demo.gif)

## Install

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install cadenza-lab pynput rich
```

## Run

```bash
mjpython teleop.py                         # Go1, 1.2 m/s default
mjpython teleop.py --robot g1              # G1 humanoid
mjpython teleop.py --speed 2.0             # custom starting speed
```

---

## Controls

| Key | Action |
|---|---|
| `W` | Walk forward **(hold for continuous)** |
| `S` | Walk backward **(hold for continuous)** |
| `A` / `D` | Turn in direction + walk forward |
| `Q` / `E` | Sidestep left / right |
| `T` | Trot |
| `G` | Stand up |
| `B` | Sit down |
| `L` | Lie down |
| `J` | Jump |
| `H` | Shake hand |
| `R` | Rear up |
| `+` / `-` | Speed +0.1 / −0.1 m/s |
| `SPACE` | **Emergency stop** |
| `ESC` | Quit |

> **E-Stop** (`SPACE`) instantly drains the command queue and sits the robot. Press `G` to resume.

---

## How it works

- **Hold `W`/`S`**: the background worker continuously issues `walk_forward`/`walk_backward` steps while the key is held. On release, it completes the in-progress step and issues `stand()` to settle the robot before going idle.
- **`A`/`D`**: queues `turn_left()` + `walk_forward()` as a single sequence, so the robot pivots and strides in one motion.
- A **background worker thread** drains a 1-deep command queue and calls `robot.run()`, keeping input latency minimal without flooding the robot with queued commands.
- A **[Rich](https://github.com/Textualize/rich) live panel** shows current speed, held keys, the executing action, e-stop status, and a rolling command history.
- Speed stays pinned at your last `+` / `-` value across the whole session.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
