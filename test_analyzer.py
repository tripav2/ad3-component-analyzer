"""Offline regression checks. No hardware is opened."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import matplotlib
matplotlib.use('Agg')
import numpy as np
import Analyzer as app

class AnalyzerTests(unittest.TestCase):
    def test_saved_measurements(self):
        expected = ['Resistor','Capacitor','Silicon diode','LED','LED','NPN transistor','No measurable','Short']
        with tempfile.TemporaryDirectory() as root, patch.object(Path,'home',return_value=Path(root)):
            for case, label in zip(app.CASES,expected):
                with self.subTest(case=case):
                    data = app.run(case)
                    self.assertTrue(data[0].startswith(label),data[0])
                    folder = app.save('Offline',data)
                    self.assertEqual(data[0],app.replay(folder)[0])
                    app.export(folder,data,'SIMULATED')
                    for ext in ('png','pdf'):
                        self.assertGreater((folder/('Report.'+ext)).stat().st_size,1000)

    def test_led_below_half_milliamp(self):
        rows = np.array(app.run('Empty')[1])
        v = rows[5:-1,0]
        for sign, pin in [(1,'E10'),(-1,'E12')]:
            i = sign*np.interp(sign*v,[-2.4,0,1.9,2,2.1,2.2,2.3,2.4],
                               [.012,0,.025,.033,.048,.106,.234,.411])
            rows[5:-1,5] = i
            rows[5:-1,4] = v-.33*i
            result = app.interpret(rows,None)
            self.assertTrue(result.startswith('LED') and result.endswith(pin))
            self.assertIn('0.411 mA',result)

    def test_single_spike(self):
        rows = np.array(app.run('Empty')[1])
        rows[5,5] = -.411
        self.assertFalse(app.interpret(rows,None).startswith('LED'))

    def test_capacitance(self):
        self.assertAlmostEqual(float(app.run('104 ceramic')[0].split()[2]),100,delta=2)

    def test_disconnect_on_failure(self):
        with patch.object(app,'AD3') as device:
            device.return_value.open.side_effect = RuntimeError('Disconnected')
            with self.assertRaises(RuntimeError):
                app.run(app.LIVE)
            device.return_value.shutdown.assert_called_once()

    def test_instrument_panel(self):
        from types import SimpleNamespace
        fig=app.Figure(figsize=(12,7))
        for case in app.CASES:
            data=app.run(case)
            cursor=app.panel(fig,data,'OFFLINE',0)
            ax=fig.axes[0]
            x,y=ax.transData.transform([0,0])
            cursor(SimpleNamespace(inaxes=ax,x=x,y=y))
            self.assertIn('X ',fig.texts[-1].get_text())
            if data[2] is not None:
                app.panel(fig,data,'OFFLINE',0,True)
                self.assertEqual(fig.axes[0].get_xlabel(),'Voltage (V)')
            self.assertEqual(len(fig.axes),1)
