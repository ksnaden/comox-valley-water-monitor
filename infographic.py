"""Cumberland Matters V4.3 PNG infographic, rendered from the dashboard snapshot."""
import argparse, math
from io import BytesIO
from threading import RLock
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from datetime import timedelta
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as md
from matplotlib.ticker import MaxNLocator,ScalarFormatter
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont, ImageOps
import data_sources as ds

ROOT=Path(__file__).resolve().parent
PHOTO=ROOT/"assets"/"comox-lake.webp"
_RENDER_LOCK=RLock()
W,H=1600,2510
NAVY='#0a3950'; INK='#102e41'; MUTED='#436275'; BLUE='#006ba7'; GRID='#bdd2dd'; PALE='#dff0f5'; AMBER='#995100'; BG='#edf3f6'; WHITE='#ffffff'; PURPLE='#74669e'
F={}
def font(n,b=False):
    if (n,b) not in F:F[n,b]=ImageFont.truetype(font_manager.findfont(font_manager.FontProperties(family='DejaVu Sans',weight='bold' if b else 'normal')),n)
    return F[n,b]
def stamp(t):return t.strftime('%b %d, %I:%M %p').replace(' 0',' ').replace(', 0',', ')
def clock(t):return t.strftime('%I:%M %p').lstrip('0')
def val(v,d=0):return '—' if v is None or pd.isna(v) else f'{v:,.{d}f}'
def rainfmt(v):
    return '—' if v is None or pd.isna(v) else '<1 mm' if 0<v<1 else f'{v:.0f} mm'
def condition(code):
    if code==0:return 'Sunny'
    if code in [1,2]:return 'Partly cloudy'
    if code==3:return 'Cloudy'
    if code in [45,48]:return 'Fog'
    if code in [51,53,55,56,57]:return 'Drizzle'
    if code in [61,63,65,66,67,80,81,82]:return 'Rain / showers'
    if code in [71,73,75,77,85,86]:return 'Snow / flurries'
    if code in [95,96,99]:return 'Thunderstorms'
    return 'Unavailable'

def chart_extent(df,start,end,refs=(),elevation=False):
    vals=df.loc[(df.time>=start)&(df.time<=end),'value'].dropna() if df is not None else pd.Series(dtype=float)
    if vals.empty:return (0,1),[0,.5,1],[]
    a,b=float(vals.min()),float(vals.max())
    # Local axes make trends visible without changing the actual values. Use a
    # minimum window to avoid magnifying sensor noise during flat conditions.
    width=max(b-a,.10 if elevation else max(2,abs((a+b)/2)*.20))
    lo=a-(width-(b-a))/2-.08*width; hi=b+(width-(b-a))/2+.08*width
    active=[r for r in refs if lo-max(.25 if elevation else .10*r[0],.12*width)<=r[0]<=hi+max(.25 if elevation else .10*r[0],.12*width)]
    if active:
        lo=min(lo,min(r[0] for r in active)-.05*width)
        hi=max(hi,max(r[0] for r in active)+.10*width)
    if not elevation:lo=max(0,lo)
    locator=MaxNLocator(nbins=4,steps=[1,2,2.5,5,10],min_n_ticks=3)
    ticks=locator.tick_values(lo,hi)
    if not elevation:ticks=ticks[ticks>=0]
    return (float(ticks[0]),float(ticks[-1])),ticks,[r for r in refs if ticks[0]<=r[0]<=ticks[-1]]

def render(snapshot,photo,out):
    now=snapshot['now']; obs=snapshot['obs']; events=snapshot['tides']
    frames={k:ds.available_measurement(obs,k,now) for k in ['cmx','cru','cox','puc2','tso','crt']}
    latest=max((r.time for _,r in frames.values() if r is not None),default=None)
    start=pd.Timestamp(now)-pd.Timedelta(hours=72); end=pd.Timestamp(now)
    im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
    def text(x,y,v,n=24,c=INK,b=False,anchor='lt'):
        d.text((x,y),str(v),fill=c,font=font(n,b),anchor=anchor)
    def box(x,y,w,h,fill=WHITE,outline=None,rad=15):
        d.rounded_rectangle((x,y,x+w,y+h),rad,fill=fill,outline=outline,width=2 if outline else 1)
    def panel(x,y,w,h,label,observed=None,saved=False):
        box(x,y,w,h,WHITE,'#9bb9ca');box(x,y,w,47,NAVY,rad=15);d.rectangle((x,y+22,x+w,y+47),fill=NAVY)
        text(x+19,y+11,label,24,WHITE,True)
        if observed is not None:text(x+w-18,y+13,('Saved · ' if saved else 'Observed ')+stamp(observed),19,'#e4f4f7',False,'rt')
    def pill(x,y,w,msg,warning=False):
        box(x,y,w,39,'#ffefd5' if warning else PALE,rad=10)
        text(x+w/2,y+8,msg,21,AMBER if warning else BLUE,True,'mt')
    def arrow(x,y1,y2):
        d.line((x,y1,x,y2-6),fill=BLUE,width=3);d.polygon([(x-7,y2-8),(x+7,y2-8),(x,y2)],fill=BLUE)
    def draw_chart(x,y,w,h,data,interval,ylim,yticks,refs=(),tide=False,brief=False):
        fig,ax=plt.subplots(figsize=(w/100,h/100),dpi=100)
        fig.patch.set_facecolor(WHITE);ax.set_facecolor(WHITE)
        fig.subplots_adjust(left=.085 if w>850 else .11,right=.968,bottom=.20,top=.90 if refs else .95)
        if data is not None:
            z=data[(data.time>=start)&(data.time<=end)].copy()
            z=ds.add_plot_gaps(z,interval)
            xx=z.time.dt.tz_localize(None); yy=z.value
            ax.plot(xx,yy,color=BLUE,lw=2.4);ax.fill_between(xx,ylim[0],yy,color=BLUE,alpha=.12)
            finite=z.dropna(subset=['value'])
            if len(finite):
                row=finite.iloc[-1];ax.scatter(row.time.tz_localize(None),row.value,color=BLUE,s=25,zorder=5)
        if data is None or data.loc[data.time.between(start,end),'value'].dropna().empty:
            ax.text(.5,.5,'Observations unavailable',ha='center',va='center',color=MUTED,fontsize=18,transform=ax.transAxes)
        ax.set_xlim(start.tz_localize(None),end.tz_localize(None)); ax.set_ylim(*ylim);ax.set_yticks(yticks)
        ax.grid(axis='y',color=GRID,lw=.8);ax.set_axisbelow(True)
        for i,(level,label,col) in enumerate(refs):
            ax.axhline(level,color=col,ls='--',lw=1.4)
            anchor=[.02,.43,.74][i] if len(refs)>1 else .02
            ax.text(anchor,level,label,transform=ax.get_yaxis_transform(),ha='left',va='bottom',fontsize=12,color=col,bbox=dict(facecolor='white',alpha=.9,edgecolor='none',pad=1))
        if tide and events is not None:
            for row in events[(events.high)&(events.time>=start)&(events.time<=end)].itertuples():
                ax.axvline(row.time.tz_localize(None),color=PURPLE,ls='--',lw=1.4,alpha=.8)
        ax.xaxis.set_major_locator(md.HourLocator(byhour=[0]))
        ax.xaxis.set_major_formatter(md.DateFormatter('%b %d'))
        ax.tick_params(colors=MUTED,labelsize=15,length=3)
        ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        ax.spines[['top','right']].set_visible(False);ax.spines[['bottom','left']].set_color(GRID)
        fig.canvas.draw()
        im.paste(Image.frombuffer('RGBA',fig.canvas.get_width_height(),fig.canvas.get_buffer_rgba() if hasattr(fig.canvas,'get_buffer_rgba') else fig.canvas.buffer_rgba(),'raw','RGBA',0,1).convert('RGB'),(x,y))
        plt.close(fig)
    def change(k,unit):
        df,r=frames[k];interval=5
        result=ds.change_since(df,r,24,interval) if df is not None and r is not None else None
        if result is None:return '24-hour change unavailable'
        delta,exact=result;amount=abs(delta)*(100 if unit=='m' else 1);pretty=f'{amount:.1f}' if unit=='m' else f'{amount:.0f}'
        direction='Up' if delta>0 else 'Down' if delta<0 else 'No change'
        return f'{direction} {pretty} {"cm" if unit=="m" else "m³/s"} in {"24h" if exact else "about 24h"}' if delta else 'No change in 24h'
    def peak(k):
        df,r=frames[k]
        if df is None:return None
        v=df.loc[(df.time>=start)&(df.time<=end),'value'].dropna()
        return float(v.max()) if len(v) else None
    def metric(k,x,y,size=62,unit='m³/s',digits=1):
        _,r=frames[k];text(x,y,'—' if r is None else f'{r.value:,.{digits}f} {unit}',size,BLUE,True)
    # Header: original local photograph, no generated imagery.
    header=Image.new('RGB',(W,220),NAVY)
    if Path(photo).is_file():
        header=ImageOps.fit(Image.open(photo).convert('RGB'),(W,220),centering=(.5,.25))
        header=Image.blend(header,Image.new('RGB',header.size,'#092b40'),.55)
    im.paste(header,(0,0))
    text(30,21,'CUMBERLAND MATTERS',36,WHITE,True);d.line((31,65,480,65),fill='#f3cc42',width=5)
    text(31,76,'INDEPENDENT LOCAL WRITING BY KEVIN SNADEN',21,WHITE)
    text(30,118,'Comox Valley Water Conditions',55,WHITE,True)
    text(32,182,'72-hour river and reservoir trends  •  Rainfall  •  Tides  •  Weather',24,WHITE)
    box(1204,17,371,110,NAVY)
    text(1390,26,now.strftime('%b %d, %Y').upper(),27,WHITE,True,'mt')
    text(1390,60,'GENERATED '+clock(now)+' PT',18,WHITE,False,'mt')
    latest_label = ('LATEST READING '+(stamp(latest) if latest.date()!=now.date() else clock(latest))+' PT') if latest is not None else 'READINGS UNAVAILABLE'
    text(1390,86,latest_label,16 if latest is not None and latest.date()!=now.date() else 17,WHITE,False,'mt')
    # Rainfall: strict same checks as live application. No substituted estimates.
    rf,rr=frames['cmx'];panel(20,232,1560,198,'PRECIPITATION AT COMOX DAM',rr.time if rr is not None else None,bool(rf is not None and rf.attrs.get("cached")))
    daily=[];cards=[]
    if rf is not None:
        cards, checked=ds.rain_report(rf,rr)
        daily=[(day,result.value,a!=day or b!=day+pd.Timedelta(days=1),result.flagged)
               for day,a,b,result in checked]
    for i,l in enumerate(['24 HOURS','48 HOURS','7 DAYS']):
        x=39+i*167;box(x,288,155,91,PALE,rad=10);text(x+77,295,l,17,MUTED,True,'mt')
        result,asof=cards[i] if len(cards)>i else (None,None)
        v=None if result is None else result.value
        text(x+77,321,('~' if v is not None and result.flagged else '')+rainfmt(v),27 if v is not None else 37,BLUE if v is not None else MUTED,True,'mt')
        if v is None:text(x+77,358,'Unavailable',17,MUTED,False,'mt')
        elif asof<rr.time:text(x+77,358,stamp(asof),14,MUTED,False,'mt')
    text(39,389,'~ Approximate rainfall totals.' if any(c[0].flagged and c[0].value is not None for c in cards) or any(v is not None and flag for _,v,_,flag in daily) else ('' if cards else 'Gauge readings unavailable.'),17,MUTED)
    text(573,283,'Daily precipitation (mm)',21,INK,True)
    if daily:
        fig,ax=plt.subplots(figsize=(9.9,1.04),dpi=100);fig.patch.set_facecolor(WHITE);fig.subplots_adjust(left=.06,right=.98,bottom=.24,top=.80)
        for i,(t,v,partial,intr) in enumerate(daily):
            if v is None:ax.text(i,1,'×',ha='center',va='bottom',color=MUTED,fontsize=17)
            else:
                ax.bar(i,v,width=.58,color='#42a4bb' if partial else BLUE)
                label=ds.daily_rain_label(v,intr)
                if label:ax.text(i,v+1.3,label,ha='center',va='bottom',color=INK,fontsize=13,fontweight='bold')
        ax.set_xticks(range(len(daily)),[t.strftime('%b %d')+('*' if p else '') for t,v,p,intr in daily]);ax.set_ylim(0,max([25]+[v*1.25 for t,v,p,intr in daily if v is not None]));ax.grid(axis='y',color=GRID,lw=.7);ax.set_axisbelow(True);ax.tick_params(labelsize=12,colors=MUTED,length=0);ax.spines[['top','right','left']].set_visible(False);ax.spines['bottom'].set_color(GRID)
        fig.canvas.draw();im.paste(Image.frombuffer('RGBA',fig.canvas.get_width_height(),fig.canvas.buffer_rgba(),'raw','RGBA',0,1).convert('RGB'),(567,307));plt.close(fig)
    text(573,411,'*Partial day   × Unavailable   ~ Approximate',17,MUTED)
    # Upper watershed
    cf,cr=frames['cru'];panel(20,442,1560,205,'CRUICKSHANK RIVER  •  UPPER WATERSHED',cr.time if cr is not None else None,bool(cf is not None and cf.attrs.get("cached")))
    metric('cru',40,505,56);text(42,573,change('cru','flow'),23,BLUE,True)
    text(42,607,'One of several lake inflows.',19,MUTED)
    lim,ticks,refs=chart_extent(cf,start,end);draw_chart(540,493,1020,148,cf,5,lim,ticks,refs,brief=True)
    arrow(800,648,660)
    # Reservoir
    lf,lr=frames['cox'];panel(20,662,1560,257,'COMOX LAKE RESERVOIR',lr.time if lr is not None else None,bool(lf is not None and lf.attrs.get("cached")))
    metric('cox',40,722,60,'m',3)
    if lr is not None:
        gap=ds.FREE_SPILL_M-lr.value;pill(42,797,487,ds.level_difference(lr.value,ds.FREE_SPILL_M,'free spill'),gap<=0)
    pill(42,842,487,change('cox','m'))
    text(42,891,f'Free spill: {ds.FREE_SPILL_M:.3f} m · Not a flood threshold.',17,MUTED)
    lim,ticks,refs=chart_extent(lf,start,end,[(ds.FREE_SPILL_M,f'Free spill · {ds.FREE_SPILL_M:.3f} m',AMBER)],True)
    draw_chart(540,714,1020,199,lf,5,lim,ticks,refs)
    arrow(400,920,944);text(418,922,'Reservoir outflow',18,MUTED)
    # Tributaries — taller chart area, no repeated chart headings.
    for k,x,w,title in [('puc2',20,770,'PUNTLEDGE RIVER AT COURTENAY'),('tso',804,776,'TSOLUM RIVER NEAR COURTENAY')]:
        f,r=frames[k];panel(x,945,w,400,title)
        metric(k,x+22,1000,55)
        text(x+w-21,1007,(('Saved · ' if f is not None and f.attrs.get('cached') else 'Observed ')+stamp(r.time)) if r is not None else 'Reading unavailable',19,MUTED,False,'rt')
        if k=='tso' and r is not None:
            text(x+w-21,1033,('Below' if r.value<ds.TSOLUM_RETURN_FLOWS[0][0] else 'At / above')+f' 2-year flow ({ds.TSOLUM_RETURN_FLOWS[0][0]:.1f} m³/s)',17,AMBER if r.value>=ds.TSOLUM_RETURN_FLOWS[0][0] else MUTED,True,'rt')
        pk=peak(k);pill(x+22,1060,w-44,change(k,'flow')+(f'  ·  72h peak {pk:.0f} m³/s' if pk is not None else ''))
        reference=[(level,f"{label.replace('-year','-yr')}: {level:g}",color) for (level,label),color in zip(ds.TSOLUM_RETURN_FLOWS,('#597b99',AMBER,'#8c4156'))] if k=='tso' else []
        lim,ticks,refs=chart_extent(f,start,end,reference)
        draw_chart(x+14,1106,w-28,231,f,5,lim,ticks,refs,brief=True)
    # Confluence, matched timestamps only.
    d.line([(405,1346),(405,1355),(800,1355),(1192,1355),(1192,1346)],fill=BLUE,width=3);arrow(800,1355,1366)
    match=ds.matched_flow(obs,now)
    box(20,1367,1560,91,PALE,'#9bb9ca',13)
    text(800,1377,'ESTIMATED FLOW INTO COURTENAY RIVER',23,NAVY,True,'mt')
    text(800,1408,('—' if match is None else f'{match.value:.0f} m³/s'),40,BLUE,True,'mt')
    text(40,1407,'Lower Puntledge + Tsolum',19,INK,True)
    text(40,1431,'Browns River already included.',17,MUTED)
    if match is not None:
        text(1554,1407,'Both gauges at the same time',19,INK,True,'rt')
        text(1554,1431,stamp(match.time)+' PT',17,MUTED,False,'rt')
    arrow(800,1459,1473)
    # Bridge + tide markers
    bf,br=frames['crt'];panel(20,1474,1560,312,'COURTENAY RIVER  •  5TH STREET BRIDGE',br.time if br is not None else None,bool(bf is not None and bf.attrs.get("cached")))
    metric('crt',40,1534,60,'m',3)
    if br is not None:
        gap=ds.BRIDGE_TEN_YEAR_M-br.value;pill(42,1615,487,ds.level_difference(br.value,ds.BRIDGE_TEN_YEAR_M,'10-year level'),gap<=0)
    pill(42,1662,487,change('crt','m'))
    text(42,1708,'10-year level: 10% annual chance of',18,MUTED)
    text(42,1730,'being reached or exceeded.',18,MUTED)
    text(42,1752,'Flooding can occur at lower levels.',18,MUTED)
    lim,ticks,refs=chart_extent(bf,start,end,[(ds.BRIDGE_TEN_YEAR_M,f'{ds.BRIDGE_TEN_YEAR_M:.3f} m · 10-year level',AMBER)],True)
    draw_chart(540,1528,1020,235,bf,5,lim,ticks,refs,tide=True)
    text(555,1763,'Purple dashes: predicted high tides. River and tide gauges use different zeros.',17,PURPLE)
    # Tides
    panel(20,1798,1560,184,'COMOX HARBOUR  •  PREDICTED HIGH TIDES')
    highs=events[(events.high)&(events.time>=now)] if events is not None else pd.DataFrame()
    picks=[]
    if len(highs):
        first=highs.iloc[0];picks=[first]
        for day in sorted(set(highs.time.dt.date)-{first.time.date()})[:2]:
            subset=highs[highs.time.dt.date==day];picks.append(subset.loc[subset.value.idxmax()])
    for i in range(3):
        x=40+i*295
        t=picks[i] if len(picks)>i else None
        above=t is not None and t.value>ds.MHHW_M
        box(x,1853,279,99,'#ffefd5' if above else PALE,AMBER if above else BLUE if i==0 else None,rad=10)
        if t is not None:
            text(x+139,1858,t.time.strftime('%a %b %d'),21,INK,True,'mt')
            text(x+139,1883,clock(t.time),23,INK,False,'mt');text(x+139,1912,f'{t.value:.3f} m',30,AMBER if above else BLUE,True,'mt')
        else:text(x+139,1901,'Unavailable',21,MUTED,True,'mt')
    text(947,1856,f'Mean higher high water: {ds.MHHW_M:.2f} m',23,INK,True)
    text(947,1887,'Amber: above this reference.',20,MUTED);text(947,1917,'Heights above chart datum.',20,MUTED)
    text(40,1959,'High tides can slow drainage; actual tide levels may differ due to weather and storm surge.',19,MUTED)
    # Forecast three days, exact same preceding-hour aggregation as website.
    panel(20,1994,1560,337,'COURTENAY & UPPER WATERSHED  •  THREE-DAY WEATHER OUTLOOK')
    city=snapshot['city'];upper=snapshot['upper'];days=[now.date()+timedelta(days=i+(now.hour>=18)) for i in range(3)]
    def weather_day(item,day):
        if item is None:return (None,None,None,None,None)
        current,f=item;local=f[f.time.dt.date==day];pr=f[(f.time-pd.Timedelta(hours=1)).dt.date==day]
        total=pr.precipitation.sum() if len(pr)==24 and pr.precipitation.notna().all() else None
        temp=local.temperature_2m.dropna();codes=pd.concat([local.weather_code,pr.weather_code]).dropna()
        levels=local.freezing_level_height.dropna()
        return (total, (float(temp.max()),float(temp.min())) if len(temp) else None, int(codes.max()) if len(codes) else None, (float(levels.min()),float(levels.max())) if len(levels)==24 else None, len(pr))
    if city is not None:text(41,2055,f"Courtenay now: {city[0]['temperature_2m']:.0f}°C · {condition(city[0]['weather_code'])} · Wind {city[0]['wind_speed_10m']:.0f} km/h",21,INK,True)
    else:text(41,2055,'Current weather unavailable',21,MUTED)
    for i,day in enumerate(days):
        x=41+i*510;cc=weather_day(city,day);uu=weather_day(upper,day)
        box(x,2090,493,185,'#f3f8fa','#c4dbe4',12)
        text(x+20,2101,day.strftime('%A, %b %d'),25,INK,True)
        text(x+20,2138,condition(cc[2]),23,MUTED)
        text(x+474,2132,('—' if cc[1] is None else f'{cc[1][0]:.0f}° / {cc[1][1]:.0f}°'),31,BLUE,True,'rt')
        d.line((x+20,2172,x+473,2172),fill=GRID,width=1)
        text(x+20,2186,'Courtenay precipitation',20,MUTED);text(x+473,2179,rainfmt(cc[0]),29,BLUE,True,'rt')
        text(x+20,2234,'Upper watershed precip.',20,MUTED);text(x+473,2227,rainfmt(uu[0]),29,BLUE,True,'rt')
    text(41,2286,'Upper watershed forecast point: Lake Beautiful. Daily totals include snow as water.',18,MUTED)
    text(41,2309,'Open-Meteo forecast · '+('Model time '+stamp(city[0]['time'])+' PT. ' if city is not None else '')+'Today’s totals include earlier hours.',17,MUTED)
    # Sources, official links; no active alert copied.
    box(20,2343,1560,58,NAVY);text(800,2357,'Official emergency updates: comoxvalleyrd.ca/eoc',30,WHITE,True,'mt')
    text(30,2410,'Weather alerts: weather.gc.ca   •   Flood advisories: bcrfc.env.gov.bc.ca',22,INK,True)
    text(30,2438,'Sources: BC Hydro / Water Survey of Canada; CHS Comox 07965; BC River Forecast Centre; Open-Meteo.',18,MUTED)
    text(30,2461,'Independent monitoring, not an official warning. Readings provisional; all times Pacific. cumberlandmatters.com',18,MUTED)
    text(30,2484,'Saved readings are from the last successful update. Charts use local vertical scales.',18,MUTED)
    im.save(out,format='PNG',optimize=True)

def render_png(snapshot, photo=PHOTO):
    """Thread-safe, in-memory PNG generation from already fetched observations."""
    with _RENDER_LOCK:
        out=BytesIO()
        render(snapshot,photo,out)
        return out.getvalue()


def fetch_snapshot():
    """Optional standalone generator; no network calls are made by render_png."""
    now=datetime.now(ds.PT)
    today=now.replace(hour=0,minute=0,second=0,microsecond=0)
    def optional(func,*args):
        try:return func(*args)
        except (ValueError, KeyError, TypeError, OSError):return None
    def tides():
        station=ds.tide_station()
        past=optional(ds.tide_series,station,"wlp-hilo",today-timedelta(days=5),today)
        future=optional(ds.tide_series,station,"wlp-hilo",today-timedelta(days=1),today+timedelta(days=4))
        frames=[f for f in (past,future) if f is not None]
        return ds.classify_tides(pd.concat(frames)) if frames else None
    with ThreadPoolExecutor(max_workers=4) as pool:
        obs=pool.submit(ds.watershed_observations,now,("cmx","cox","cru","puc2","tso","crt"))
        tide=pool.submit(optional,tides)
        city=pool.submit(optional,ds.forecast,"Courtenay")
        upper=pool.submit(optional,ds.forecast,"Lake Beautiful")
        return {"now":now,"obs":obs.result(),"tides":tide.result(),"city":city.result(),"upper":upper.result()}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,default=Path('water_infographic.png'))
    args=p.parse_args()
    args.output.write_bytes(render_png(fetch_snapshot()))
    print(args.output)
