# AD3 Component Analyzer

A Python desktop instrument for identifying loose electronic components with a Digilent Analog Discovery 3, a breadboard and two fixed resistors. Insert one part and press **Identify**. The application drives the circuit, captures both scope channels and plots the measured response.

## Circuit schematic

![OrCAD Capture schematic of the Analog Discovery 3, 330 Ω current-sense resistor, 47 kΩ base resistor and three-terminal test socket](docs/schematic.png)

## Run on Windows

1. Extract the project. If the tester is already wired, keep the existing connections. For a new build, follow the [breadboard wiring table](#breadboard-wiring).
2. Use desktop Python with Tk, NumPy and Matplotlib, plus Digilent WaveForms with its runtime. If Socket 7 worked on this machine, the same setup should work. For a new Python setup, run `py -m pip install -r requirements.txt`.
3. Unplug USB before inserting a loose, fully discharged component. Leave all external supplies, V± and DIO disconnected. Never attach a battery, powered board or polarized capacitor.
4. Close WaveForms, connect the AD3, double-click **Start.cmd** and press **Identify**. Wait for the measurement to finish before disconnecting. Unplug USB before swapping parts.

**Files** opens the current run folder. **Open run** loads a previously saved sweep.csv from this app or Socket 6 or 7. Keep step.csv beside it for capacitor analysis. Reopened data is labeled SAVED and reinterpreted using the current algorithm.

Click the amber trace to inspect the nearest measured sample. On a step capture, **Show I–V** and **Show step** switch views. Cyan shows the source voltage during charging. The PDF and PNG reports keep a light background for printing.

## Breadboard wiring

Use the A–E side of the breadboard. Holes A through E in each numbered row share one connection. Leave both resistors installed when swapping components.

| Row | AD3 leads | Fixed resistor | Socket |
| --- | --- | --- | --- |
| 5 | W1 at A5, 1+ at B5 | R1 (330 Ω) from C5 to C10 | — |
| 6 | W2 at A6 | R2 (47 kΩ) from B6 to B11 | — |
| 10 | 1− at A10, 2+ at B10 | R1 ends at C10 | E10 |
| 11 | — | R2 ends at B11 | E11 |
| 12 | 2− at A12, GND at B12 | — | E12 |

## Shared test socket

| Part | Socket | Reported quantity |
| --- | --- | --- |
| Resistor | E10 and E12 | Resistance from a linear fit |
| 104 ceramic capacitor | E10 and E12 | Capacitance from the charging curve |
| Silicon signal diode or low forward voltage LED | E10 and E12, either orientation | Forward voltage, measurement current and polarity |
| 2N3904 NPN | E10 collector, E11 base, E12 emitter | Collector current at 1.25 V base drive through 47 kΩ |

For two leads, leave E11 empty. E12 is ground. Verify that a diode or LED can tolerate 2.4 V reverse bias. Check the package pinout before inserting a transistor.

## Measurement method

- W1 drives the component through 330 Ω. CH1 measures the voltage drop across that resistor. CH2 measures the voltage across the component. A zero reading compensates for offsets. Current is the corrected CH1 voltage divided by 330 Ω.
- W2 varies the drive through 47 kΩ to check for collector current controlled by the centre terminal. An NPN result uses three drive settings. The analyzer assumes a known pinout and does not measure gain.
- For two leads, the program sweeps W1 from −2.4 to +2.4 V in 49 steps. The slope of current versus voltage gives conductance. One-sided conduction suggests a junction. Forward voltage is interpolated at 0.5 mA when available. Below that, a sufficiently strong knee can be reported at the measured endpoint.
- For low DC current the AD3 applies a 0–2 V step. The software estimates the RC time constant from the middle of the charging curve and divides by 330 Ω. It rejects curves with large residuals.

## Files and limits

Each new run creates a timestamped folder under `%USERPROFILE%\\AD3-Measurements` containing result.txt, sweep.csv, Report.png, Report.pdf and, for step captures, step.csv. Sweep columns include generator setpoints, raw channel averages, corrected component voltage and signed current. The initial rows probe the base response.

This is a bench prototype. Identification uses electrical signatures and cannot recover a manufacturer part number. Resistor fit limits of 20 Ω to 50 kΩ and RC bounds of approximately 9–400 nF are software gates, not guaranteed accuracy ranges. The design targets common resistors and 100 nF ceramics. Lead resistance, contact quality, resistor tolerance, scope loading and noise affect estimates. High forward voltage LEDs can look open. A missing or ambiguous response is reported without forcing a part name.

## Validation

These bench tests used an earlier Analog Discovery 3 prototype with a 330 Ω sense resistor.

### Resistance and capacitance

| Part | Nominal | Measured | Deviation from nominal |
| --- | ---: | ---: | ---: |
| Resistor (I–V fit) | 1 kΩ | 972.3 Ω | −2.77% |
| Ceramic capacitor (104), run 1 | 100 nF | 100.3 nF | +0.30% |
| Ceramic capacitor (104), run 2 | 100 nF | 99.4 nF | −0.60% |

Deviation compares the reading with the marked value. Both component tolerance and measurement uncertainty can affect the result.

### Semiconductor and open-circuit checks

| Device | Test condition | Measured response |
| --- | --- | --- |
| Silicon diode | 2 mA forward current | 0.643 V forward drop |
| Green LED | 2 mA forward current | 2.420 V forward drop |
| 2N3904 NPN | W2 = 0.90 V | I<sub>C</sub> = 0.721 mA, V<sub>BE</sub> = 0.646 V |
| 2N3904 NPN | W2 = 1.25 V | I<sub>C</sub> = 1.793 mA, V<sub>BE</sub> = 0.669 V |
| 2N3904 NPN | W2 = 1.30 V | I<sub>C</sub> = 1.945 mA, V<sub>BE</sub> = 0.672 V |
| Empty socket | No component connected | Open or low conduction |

For the 2N3904 sweep, W1 stayed at 3.30 V while W2 drove the base through 47 kΩ.

Forward voltage depends on current. These tests used 2 mA for the diode and LED. The current software reports forward voltage at 0.5 mA when available.

## Development

Run `py -m unittest -v` for offline checks. The fixtures cover both LED polarities, a weak LED knee, capacitance, saved runs, report generation and cleanup on failure. They do not establish physical accuracy.

**Build-Windows.cmd** optionally builds a Windows executable using PyInstaller in a separate build environment. The resulting dist/AD3-Analyzer.exe still requires the WaveForms runtime. Source launch is available without building.

Built with the Digilent WaveForms SDK, NumPy and Matplotlib. The [Arduino component tester](https://hackaday.io/project/198574-making-of-a-arduino-based-component-tester) inspired the single-socket workflow. This project uses an AD3 and PC with its own Python measurement implementation.
