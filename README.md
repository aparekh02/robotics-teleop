# cadenza-teleop

![Python](https://img.shields.io/badge/python-3.10+-blue) ![License](https://img.shields.io/badge/license-Apache%202.0-green) ![cadenza-lab](https://img.shields.io/badge/cadenza--lab-latest-orange)

**cadenza-teleop** gives you **real-time WASD keyboard control** over a cadenza Go1 or G1 robot in under a minute of setup. Every keypress dispatches a cadenza action through a **background worker thread**, so the robot responds immediately without blocking the UI. A live terminal dashboard (powered by [Rich](https://github.com/Textualize/rich)) shows your current speed, what action is executing, e-stop status, and a rolling command history — making it easy to see exactly what the robot is doing at all times.

---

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
| `W` | Walk forward |
| `S` | Walk backward |
| `A` / `D` | Turn left / right |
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

- A **background worker thread** drains a 1-deep command queue and calls `robot.run()`, keeping input latency minimal without flooding the robot with queued commands.
- A **[Rich](https://github.com/Textualize/rich) live panel** shows current speed (with a visual fill bar), the executing action, e-stop status, and a rolling command history.
- Speed stays pinned at your last `+` / `-` value across the whole session.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
