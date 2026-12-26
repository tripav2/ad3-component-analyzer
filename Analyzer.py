import ctypes as C
from datetime import datetime
from pathlib import Path
import sys
import time

import numpy as np
import matplotlib
if getattr(sys,"frozen",False): matplotlib.use("TkAgg")
if "--test" in sys.argv:
    matplotlib.use("Agg")
matplotlib.rcParams["toolbar"]="None"
import matplotlib.pyplot as plt

D = C.c_double
U = C.c_uint
N = 1000

class AD3:
    """Minimal WaveForms SDK interface. Requires a local Digilent installation."""
    def __init__(self):
        dll = ("dwf.dll" if sys.platform == "win32" else
               "/Library/Frameworks/dwf.framework/dwf" if sys.platform == "darwin"
               else "libdwf.so")
        self.lib = C.CDLL(dll)
        self.handle = C.c_int()

    def api(self, name, *args):
        if not getattr(self.lib, "FDwf" + name)(*args):
            msg = C.create_string_buffer(512)
            self.lib.FDwfGetLastErrorMsg(msg)
            raise RuntimeError(name + " failed. " + msg.value.decode(errors="replace"))

    def cmd(self, name, *args):
        self.api(name, self.handle, *args)

    def open(self, mode):
        self.channels = [0, 1] if mode == "identify" else [0]
        count = C.c_int()
        self.api("Enum", 0, C.byref(count))
        if count.value != 1:
            raise RuntimeError("Connect only one AD3, close WaveForms and retry.")
        name = C.create_string_buffer(128)
        self.api("EnumDeviceName", 0, name)
        model = name.value.decode(errors="replace")
        if "discovery3" not in model.lower().replace(" ", ""):
            raise RuntimeError("Expected Analog Discovery 3. Detected " + model)
        self.api("DeviceOpen", 0, C.byref(self.handle))
        if not self.handle.value:
            raise RuntimeError("Device busy. Close WaveForms and other test programs.")
        self.cmd("DeviceAutoConfigureSet", 0)
        self.cmd("DigitalIOReset")
        self.select(None)
        for ch in self.channels:
            self.cmd("AnalogOutReset", ch)
            self.dc(ch)
        self.fast = mode in ("cap","identify")
        rate = 2000000 if self.fast else 50000
        self.raw_size = 4000 if mode in ("cap", "identify") else N
        self.cmd("AnalogInReset")
        for ch in (0, 1):
            self.cmd("AnalogInChannelEnableSet", ch, 1)
            self.cmd("AnalogInChannelRangeSet", ch, D(10))
        self.cmd("AnalogInFrequencySet", D(rate))
        self.cmd("AnalogInBufferSizeSet", self.raw_size)
        self.cmd("AnalogInAcquisitionModeSet", 0)  # acqmodeSingle
        self.cmd("AnalogInTriggerSourceSet", C.c_ubyte(0))  # immediate
        self.cmd("AnalogInConfigure", 1, 0)
        actual = C.c_int()
        hz = D()
        self.cmd("AnalogInBufferSizeGet", C.byref(actual))
        self.cmd("AnalogInFrequencyGet", C.byref(hz))
        if actual.value != self.raw_size or abs(hz.value-rate)>1:
            raise RuntimeError("Choose the standard AD3 buffer configuration and reconnect.")
        time.sleep(2)

    def select(self, ch):
        # Every enabled output is LOW. Release all pins before selecting just one.
        if ch is not None and ch not in range(8):
            raise ValueError("Bad DIO number")
        self.cmd("DigitalIOOutputSet", U(0))
        self.cmd("DigitalIOOutputEnableSet", U(0))
        self.cmd("DigitalIOConfigure")
        if ch is not None:
            self.cmd("DigitalIOOutputEnableSet", U(1 << ch))
            self.cmd("DigitalIOConfigure")


    def dc(self, ch):
        self.cmd("AnalogOutNodeEnableSet", ch, 0, 1)
        self.cmd("AnalogOutNodeFunctionSet", ch, 0, C.c_ubyte(0)) # funcDC
        self.cmd("AnalogOutNodeOffsetSet", ch, 0, D(0))
        self.cmd("AnalogOutConfigure", ch, 1)
        time.sleep(.07)

    def source(self, voltage, ch=0):
        if ch not in self.channels or not (0 if ch else -2.4) <= voltage <= (1.3 if ch else 2.4):
            raise ValueError("Generator outside configured limits.")
        self.cmd("AnalogOutNodeOffsetSet", ch, 0, D(voltage))
        self.cmd("AnalogOutConfigure", ch, 3)
        time.sleep(.05)

    def capture(self):
        self.cmd("AnalogInConfigure", 0, 1)
        state = C.c_ubyte()
        timeout = time.monotonic()+3
        while True:
            self.cmd("AnalogInStatus", 1, C.byref(state))
            if state.value == 2:
                break
            if time.monotonic() > timeout:
                raise TimeoutError("No scope capture. Check USB and WaveForms.")
            time.sleep(.002)
        data = np.empty((2,self.raw_size), dtype=float)
        for ch in (0,1):
            samples = (D*self.raw_size)()
            self.cmd("AnalogInStatusData", ch, samples, self.raw_size)
            data[ch,:] = samples
        if not np.isfinite(data).all():
            raise RuntimeError("Invalid scope samples.")
        return data


    def transient(self):
        # 800 Hz for 104, otherwise 20 Hz, 50% duty, 1 V peak with +1 V offset. Observe several edges.
        self.cmd("AnalogOutNodeFunctionSet",0,0,C.c_ubyte(2)) # funcSquare
        self.cmd("AnalogOutNodeFrequencySet",0,0,D(800 if self.fast else 20))
        self.cmd("AnalogOutNodeSymmetrySet",0,0,D(50))
        self.cmd("AnalogOutNodeAmplitudeSet",0,0,D(1))
        self.cmd("AnalogOutNodeOffsetSet",0,0,D(1))
        self.cmd("AnalogOutConfigure",0,1)
        time.sleep(.15)
        raw = self.capture()
        self.dc(0)
        return raw

    def shutdown(self):
        if not self.handle.value:
            return
        errors=[]
        try:
            # Return the base to zero before the collector. Release DIO pins.
            for ch in reversed(getattr(self,'channels',[0])):
                try:
                    self.dc(ch)
                except Exception as exc:
                    errors.append(str(exc))
                try:
                    self.cmd("AnalogOutConfigure",ch,0)
                except Exception as exc:
                    errors.append(str(exc))
            try:
                self.select(None)
            except Exception as exc:
                errors.append(str(exc))
        finally:
            self.lib.FDwfDeviceClose(self.handle)
        if errors:
            raise RuntimeError("Disconnect USB before touching wires. " + " / ".join(errors))
def charge(raw,r,fast=False):
    """Return a single rising interval and RC estimate, or None for no RC match."""
    supply=raw[0]+raw[1]
    edges=np.where((supply[:-1]<1)&(supply[1:]>=1))[0]+1
    i=next((int(j) for j in edges if j>=25 and j+1175<=supply.size),None)
    if i is None:
        raise RuntimeError("No full rising edge. Check the single-slot layout.")
    sl=slice(i-25,i+1175)
    t=(np.arange(-25,1175)+.5)/(2000000 if fast else 50000)
    x=supply[sl]; y=raw[1,sl]
    high=np.median(x[-125:])
    if abs(high-2)>.15 or abs(np.median(x[:20]))>.12:
        raise RuntimeError("Expected a 0 to 2 V W1 step. Check both channels.")
    low=np.median(y[:20])
    if fast:  # Use the measured capacitor plateau to cancel DC offsets.
        plateau=np.median(y[-100:])
        if abs(plateau-high)<.15:
            high=plateau
    target=low+(high-low)*(1-np.exp(-1))
    k=np.flatnonzero((y>=target)&(t>=0))
    tau=None
    if len(k) and abs(low)<.12 and abs(np.median(y[-100:])-high)<.15:
        j=k[0]
        if j>27 and y[j]>y[j-1]:
            cand=np.interp(target,y[j-1:j+1],t[j-1:j+1])
            expected=low+(high-low)*(1-np.exp(-np.maximum(0,t)/cand))
            rms=float(np.sqrt(np.mean((y[25:]-expected[25:])**2)))
            bounds=(.045,.165) if fast else (.7,13)
            if bounds[0] <= cand/r*1e6 <= bounds[1] and rms<.09:
                tau=cand
    return (t,x,y,tau)

R = 330.
CASES = ['1k resistor','104 ceramic','Si diode','Red LED','Reversed red LED','2N3904','Empty','Short']
LIVE = 'Live AD3'
class Demo:
    def __init__(self,part):
        self.part = part
    def read_pair(self,v,b):
        x=v
        if self.part==CASES[0]: x=v*1000/(1000+R)
        if self.part==CASES[5]: x=v-R*min(v/R,150*max(0,b-.65)/47000)
        if self.part==CASES[7]: x=0.
        if self.part in CASES[2:5]:
            sign=-1 if self.part==CASES[4] else 1
            vf=.62 if self.part==CASES[2] else 1.77
            x=v-sign*max(0,sign*v-vf)*R/(R+35)
        return np.array([v-x+.004,x-.003])
    def transient(self):
        t=(np.arange(4000)-100)/2e6
        x=2.*(t>=0)
        y=x*(1-np.exp(-np.maximum(0,t)/(R*1e-7))) if self.part==CASES[1] else x
        return np.array([x-y,y])

def identify(dev):
    rows=[]
    def point(v,b=0.):
        if isinstance(dev,Demo): pair=dev.read_pair(v,b)
        else:
            dev.source(b,1)
            dev.source(v)
            pair=dev.capture().mean(axis=1)
        if abs(sum(pair)-v)>.12 or max(abs(pair))>2.55:
            raise ValueError('Check scope connections and W1.')
        if v==b==0 and max(abs(pair))>.08: raise ValueError('Check zero voltage and wiring.')
        drop,x=pair-offset
        rows.append([v,b,*pair,x,1000*drop/R])
        return 1000*drop/R
    offset=np.zeros(2)
    point(0)
    offset=np.array(rows.pop()[2:4])
    point(0)
    dark=point(2.4)
    mid=point(2.4,.9)
    on=point(2.4,1.25)
    if abs(on-dark)>.15 or abs(mid-dark)>.15:
        return interpret(rows,None),rows,None
    point(0)
    sweep=[]
    for v in np.linspace(-2.4,2.4,49):
        point(float(v))
        sweep.append(rows[-1])
    point(0)
    step=None
    if max(abs(row[5]) for row in sweep)<.10:
        t,u,y,_=charge(dev.transient(),R,True)
        step=np.column_stack([t*1e6,u,y])
    return interpret(rows,step),rows,step

def interpret(rows,step):
    a=np.asarray(rows)
    if len(a)==4:
        off,mid,on=a[1:,5]
        return 'NPN transistor' if abs(off)<.10 and on>.25 and -.05<mid<on+.05 else 'Unidentified'
    x,i=a[5:-1,4:6].T
    if step is not None:
        t,u,y=step.T
        lo=np.median(y[t< -2])
        hi=np.median(y[-100:])
        if abs(lo)<.12 and abs(hi-2)<.15:
            z=(y-lo)/(hi-lo)
            mask=(t>0)&(z>.12)&(z<.85)
            if mask.sum()>=8:
                tau=np.median(-t[mask]/np.log1p(-z[mask]))
                error=np.sqrt(np.mean((z-(1-np.exp(-np.maximum(t,0)/tau)))**2))
                if 3<=tau<=132 and error<.04:
                    return f'Capacitor   ·   {tau*1000/R:.1f} nF'
    if max(abs(x))<.06 and max(abs(i))>5: return 'Short or low R'
    if i[0]<-.04 and i[-1]>.04:
        slope,bias=np.polyfit(x,i,1)
        if slope>0 and abs(bias)<.03 and np.std(i-slope*x)<.035*np.std(i):
            r=1000/slope
            if 20<=r<=50000:
                return 'Resistor   ·   '+(f'{r:.1f} Ω' if r<1000 else f'{r/1000:.2f} kΩ')
    for s in (1,-1):
        amps=s*i[::s]
        volts=s*x[::s]
        # Require a quiet reverse branch and a sustained forward knee.
        if np.max(abs(amps[volts<0]),initial=0)>.08 or np.min(np.diff(amps))<-.08:
            continue
        peak=amps[-1]
        if peak<.18 or amps[-2]<.09 or peak-amps[-4]<.10:
            continue
        if peak>=.5:
            vf=np.interp(.5,np.maximum.accumulate(amps),volts)
            current='0.5'
        else:
            # Report the measured endpoint. Never extrapolate to 0.5 mA.
            vf=volts[-1]
            current=f'{peak:.3f}'
        kind='Silicon diode' if .36<=vf<=.95 else 'LED' if 1.4<=vf<=2.36 else None
        if kind:
            return f'{kind}   ·   {vf:.2f} V at {current} mA   ·   Anode E{10 if s==1 else 12}'
    return 'No measurable load' if max(abs(i))<.10 else 'Unidentified'

def run(part):
    if part!=LIVE: return identify(Demo(part))
    dev=AD3()
    try:
        dev.open('identify')
        return identify(dev)
    finally:
        dev.shutdown()

def save(part,data):
    label,rows,step=data
    folder=Path.home()/'AD3-Measurements'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    folder.mkdir(parents=True)
    (folder/'result.txt').write_text(part+'\n'+label+'\n',encoding='utf-8')
    np.savetxt(folder/'sweep.csv',rows,delimiter=',',comments='',header='W1_V,W2_V,raw_CH1_V,raw_CH2_V,part_V,current_mA')
    if step is not None: np.savetxt(folder/'step.csv',step,delimiter=',',comments='',header='us,W1_V,part_V')
    return folder

def replay(folder):
    def load(name):
        return np.loadtxt(folder/name,delimiter=',',skiprows=1)
    rows=load('sweep.csv')
    step=load('step.csv') if (folder/'step.csv').exists() else None
    if rows.shape not in [(55,6),(4,6)]: raise ValueError('Unexpected capture format')
    return interpret(rows,step),rows,step

from concurrent.futures import ThreadPoolExecutor
from matplotlib.widgets import Button
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

INK, TEAL, MUTED = '#112e42','#007969','#496579'
ROOT = Path.home()/'AD3-Measurements'

def dashboard(fig, data, source, controls=0):
    for ax in list(fig.axes)[controls:]:
        ax.remove()
    fig.texts.clear()
    fig.patches.clear()
    fig.set_facecolor('#f1f6f7')
    def text(x,y,msg,size=10,color=INK,bold=False):
        fig.text(x,y,msg,fontsize=size,color=color,weight='bold' if bold else 'normal')
    def block(x,y,w,h,color):
        fig.patches.append(Rectangle((x,y),w,h,transform=fig.transFigure,color=color,zorder=-2))
    block(0,.86,1,.14,INK)
    text(.046,.924,'Component Analyzer',18,'white',True)
    text(.047,.883,'ANALOG DISCOVERY 3     /     '+source,9,'#9ce8d6',True)
    text(.045,.046,'Unplug USB before changing parts. Use only loose, discharged components.',10,MUTED)
    if data is None:
        text(.06,.716,'One socket. One component.',23,INK,True)
        for j,(title,detail) in enumerate([
            ('Two leads','E10 and E12     •     Leave E11 empty'),
            ('NPN transistor','E10 collector     /     E11 base     /     E12 emitter'),
            ('Measure','Close WaveForms, connect the AD3 and click Identify.')]):
            y=.55-.162*j
            block(.05,y-.04,.9,.124,'white')
            text(.075,y,str(j+1).zfill(2),13,TEAL,True)
            text(.13,y,title,13,INK,True)
            text(.35,y,detail,11,MUTED)
        return
    label,rows,step=data
    a=np.array(rows)
    kind,*info=[s.strip() for s in label.split('·')]
    npn=len(a)==4
    if npn:
        value=f'{a[-1,5]:.3f} mA'
        detail='Base drive  1.25 V'
        caption='Collector current'
    else:
        x,i=a[5:-1,4:6].T
        peak=f'{max(abs(i)):.3f} mA'
        value=info[0] if info else peak
        caption={'Resistor':'Resistance','Capacitor':'Capacitance','LED':'Forward voltage','Silicon diode':'Forward voltage'}.get(kind,'Peak current')
        detail='Peak current   '+peak if info else f'{min(x):.2f} to {max(x):.2f} V'
        if len(info)>1:
            detail=info[1]+'   /   Cathode '+('E12' if info[1].endswith('10') else 'E10')
    for j,(key,val) in enumerate([('Component',kind),(caption,value),('Connections' if len(info)>1 else 'Sweep',detail)]):
        left=.04+j*.31
        block(left,.66,.30,.156,'white')
        text(left+.017,.763,key.upper(),9,MUTED,True)
        text(left+.017,.698,val,min(18,290/max(len(val),1)),TEAL if j==1 else INK,True)
    block(.04,.145,.92,.483,'white')
    def graph(pos,x,y,title,xl,yl):
        ax=fig.add_axes(pos)
        ax.plot(x,y,'.-' if len(x)<100 else '-',lw=2,color=TEAL,label='Component')
        ax.set(xlabel=xl,ylabel=yl)
        ax.set_title(title,loc='left',pad=10,color=INK,weight='bold',fontsize=11)
        ax.grid(color='#e4edef')
        ax.tick_params(colors=MUTED,labelsize=9)
        for edge in ax.spines.values(): edge.set_color('#d4e2e7')
        return ax
    wide=[.125,.247,.79,.293]
    if npn:
        graph(wide,a[1:,1],a[1:,5],'Transistor response','W2 drive (V)','Collector current (mA)')
    else:
        graph(wide if step is None else [.12,.247,.33,.293],x,i,'Current vs voltage','Component voltage (V)','Current (mA)')
        if step is not None:
            t,u,y=step.T
            ax=graph([.59,.247,.33,.293],t,y,'Charging response','Time (µs)','Voltage (V)')
            ax.plot(t,u,'--',color='#bd6419',label='Source')
            ax.legend(loc='lower right',fontsize=8)
    hint='Two leads use E10 and E12. The centre hole is reserved for the transistor base.'
    if kind=='No measurable load': hint='No charging curve detected. Check that the second lead goes to E12 (ground).'
    elif kind=='Unidentified': hint='The response falls outside the supported ranges.'
    elif npn: hint='E10 collector    /    E11 base    /    E12 emitter'
    elif len(info)>1: hint='The graph uses signed readings. Negative conduction indicates the anode is at E12.'
    text(.045,.093,hint,10,INK,True)

def export(folder,data,stamp):
    report=Figure(figsize=(11,6.6))
    dashboard(report,data,stamp)
    for ext in ['png','pdf']:
        report.savefig(folder/('Report.'+ext),dpi=160)

def gui():
    from tkinter import filedialog,messagebox
    import os
    fig=plt.figure(figsize=(11,6.6))
    fig.canvas.manager.set_window_title('AD3 Component Analyzer  |  1.0')
    buttons=[]
    pool=ThreadPoolExecutor(max_workers=1)
    job=None
    folder=ROOT
    timer=fig.canvas.new_timer(interval=150)
    def show(data,status):
        dashboard(fig,data,status,len(buttons))
        fig.canvas.draw_idle()
    def finish():
        nonlocal job,folder
        if not job.done(): return
        timer.stop()
        try:
            data=job.result()
        except Exception as e:
            show(None,'STOPPED')
            messagebox.showerror('Check AD3 and WaveForms',str(e))
        else:
            stamp=datetime.now().strftime('%Y-%m-%d   %H:%M:%S')
            show(data,'LIVE   /   '+stamp)
            try:
                folder=save(LIVE,data)
                export(folder,data,stamp)
            except Exception as e:
                messagebox.showerror('Could not save all files',str(e))
        finally:
            job=None
            buttons[0].label.set_text('Identify')
            fig.canvas.draw_idle()
    def start(event):
        nonlocal job
        if job is not None:return
        buttons[0].label.set_text('Reading…')
        show(None,'MEASURING    /    DO NOT MOVE THE PART')
        job=pool.submit(run,LIVE)
        timer.start()
    def history(event):
        nonlocal folder
        if job is not None:return
        path=filedialog.askopenfilename(title='Select a saved sweep.csv',initialdir=ROOT if ROOT.exists() else Path.home(),filetypes=[('Sweep','sweep.csv')])
        if path:
            try:
                selected=Path(path).parent
                show(replay(selected),'SAVED   /   '+selected.name[:15])
                folder=selected
            except Exception as e: messagebox.showerror('Could not load sweep',str(e))
    def files(event):
        if job is not None:return
        try:
            folder.mkdir(exist_ok=True,parents=True)
            os.startfile(folder)
        except Exception as e:messagebox.showerror('Results folder',str(e))
    for x,w,label,fn in [(.794,.162,'Identify',start),(.643,.135,'Open run',history),(.51,.118,'Files',files)]:
        btn=Button(fig.add_axes([x,.892,w,.079]),label,color='#75e2c6' if not buttons else '#dcebf0',hovercolor='#a9f1dd')
        btn.label.set_weight('bold')
        btn.on_clicked(fn)
        buttons.append(btn)
    timer.add_callback(finish)
    show(None,'READY')
    plt.show()
    pool.shutdown(wait=True)

if __name__=='__main__':
    gui()
