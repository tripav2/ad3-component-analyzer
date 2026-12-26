# AD3 Component Analyzer

I kept mixing up loose components in my parts bin, so I built a tester for them. Plug a part into the breadboard socket, hit Identify, and it tells you what it is and measures it. It works with resistors, ceramic capacitors, diodes, LEDs, and 2N3904 transistors.

It runs on a Digilent Analog Discovery 3 and two fixed resistors (330 Ω and 47 kΩ). The AD3 sweeps voltage through the part, reads the current, and the Python app figures out what the part is from the shape of the curve.

## Demo

Four bench tests from Dec 26, 2026:

| Part | Result | Video |
| --- | --- | --- |
| Ceramic capacitor | 98.7 nF | [demo-capacitor.mp4](demos/demo-capacitor.mp4) |
| Resistor | 334.5 Ω | [demo-resistor.mp4](demos/demo-resistor.mp4) |
| Silicon diode | Vf 0.57 V | [demo-diode.mp4](demos/demo-diode.mp4) |
| Green LED | Vf 2.27 V | [demo-led.mp4](demos/demo-led.mp4) |

![Capacitor identified at 98.7 nF](demos/demo-capacitor.jpg)
![Resistor identified at 334.5 ohms](demos/demo-resistor.jpg)
![Silicon diode identified, forward voltage 0.57 V](demos/demo-diode.jpg)
![Green LED identified, forward voltage 2.27 V](demos/demo-led.jpg)

The capacitor was a 104 (100 nF), so 98.7 nF is about 1.3% off. Good enough to sort parts with.

## Circuit

![Schematic](docs/schematic.png)

## How to run it

You need Windows, Python, and Digilent WaveForms installed.

1. Download the repo (green Code button, Download ZIP) and extract it.
2. Wire up the breadboard using the table below.
3. Install the Python packages once: `py -m pip install -r requirements.txt`
4. Close WaveForms, plug in the AD3, double-click **Start.cmd**.
5. Put a part in the socket and press **Identify**.

Safety stuff: unplug the USB before swapping parts. Only test loose, discharged components. No batteries, no powered boards, no polarized capacitors. A diode or LED in the socket will see up to 2.4 V in reverse, so make sure it can handle that.

Every run gets saved to `%USERPROFILE%\AD3-Measurements` with the raw data (CSV) and a report (PNG/PDF). The **Files** button opens the latest run folder, and **Open run** lets you reload an old measurement.

## Breadboard wiring

Use the A-E side of the breadboard. The two resistors stay in permanently, you only swap the part being tested.

| Row | AD3 leads | Fixed resistor | Socket |
| --- | --- | --- | --- |
| 5 | W1 at A5, 1+ at B5 | R1 (330 Ω) from C5 to C10 | - |
| 6 | W2 at A6 | R2 (47 kΩ) from B6 to B11 | - |
| 10 | 1- at A10, 2+ at B10 | R1 ends at C10 | E10 |
| 11 | - | R2 ends at B11 | E11 |
| 12 | 2- at A12, GND at B12 | - | E12 |

Where parts go:

- Resistor, capacitor, diode, LED: E10 and E12 (diodes and LEDs work either way around, it reports the polarity). Leave E11 empty.
- 2N3904: collector E10, base E11, emitter E12. Check your pinout first, it assumes this order.

## How it works

W1 sweeps from -2.4 V to +2.4 V through the 330 Ω resistor. CH1 measures the drop across that resistor (that gives the current), CH2 measures the voltage across the part. Then:

- Straight line I-V = resistor. Slope gives the resistance.
- Current only flows one way = diode or LED. Forward voltage is read at 0.5 mA.
- Barely any DC current = probably a capacitor, so it applies a 0-2 V step and gets capacitance from the charging curve (RC time constant / 330 Ω).
- If driving the middle pin through the 47 kΩ resistor controls a bigger current, it's a transistor. It reports collector current at 1.25 V base drive. It doesn't measure gain.

## Limits

This is a bench prototype for sorting parts, not a lab instrument. It can't tell you a part number. Resistors roughly 20 Ω to 50 kΩ and capacitors around 9-400 nF are the ranges it was built for. Lead resistance, dirty contacts, and noise all affect the numbers a bit. LEDs with a high forward voltage can look like an open circuit. If it can't tell what something is, it says so instead of guessing.

## Tests

`py -m unittest -v` runs the offline tests (classification logic, saved runs, report generation). They use fake data, so they check the code, not the measurement accuracy.

There's also a **Build-Windows.cmd** if you want a standalone .exe via PyInstaller. It still needs the WaveForms runtime installed. Running from source is easier.

Built with the Digilent WaveForms SDK, NumPy, and Matplotlib. Inspired by [this Arduino component tester](https://hackaday.io/project/198574-making-of-a-arduino-based-component-tester), but this version runs on an AD3 with its own measurement code.
