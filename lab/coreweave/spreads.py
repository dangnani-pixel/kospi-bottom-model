"""코어위브 회사채 3종: 체결 → 일별·주별 가격 → 만기수익률(30/360, 반년, 결제=거래일) → 국채(CMT 선형보간) 대비 스프레드."""
import json, re, numpy as np, pandas as pd
from scipy.optimize import brentq
S=__import__('os').environ.get('CW_DIR','.')
BONDS={"SAB4":("sab4",0.0925,"2030-06-01"),"SAC2":("sac2",0.09,"2031-02-01"),"SAG3":("sag3",0.0975,"2031-10-01")}
def d360(a,b):
    d1=min(a.day,30); d2=b.day if not (b.day==31 and d1==30) else 30
    return 360*(b.year-a.year)+30*(b.month-a.month)+(d2-d1)
def ytm(clean,cpn,mat,s):
    mat=pd.Timestamp(mat); dates=[mat]
    while dates[-1]>s: dates.append(dates[-1]-pd.DateOffset(months=6))
    prev=dates[-1]; fut=sorted(d for d in dates if d>s)
    ai=cpn*100/2*d360(prev,s)/180; dirty=clean+ai; w=d360(s,fut[0])/180
    cf=[cpn*100/2]*len(fut); cf[-1]+=100
    f=lambda y: sum(c/(1+y/2)**(w+k) for k,c in enumerate(cf))-dirty
    return brentq(f,-0.5,2.0)
ust=pd.concat([pd.read_csv(f"{S}/bonds/ust_2025.csv"),pd.read_csv(f"{S}/bonds6/ust_2026.csv")])
ust["Date"]=pd.to_datetime(ust.Date,format="%m/%d/%Y"); ust=ust.set_index("Date").sort_index()
TEN={"1 Mo":1/12,"2 Mo":2/12,"3 Mo":.25,"4 Mo":4/12,"6 Mo":.5,"1 Yr":1,"2 Yr":2,"3 Yr":3,"5 Yr":5,"7 Yr":7,"10 Yr":10,"20 Yr":20,"30 Yr":30}
def cmt(d,yrs):
    if d not in ust.index: return np.nan
    r=ust.loc[d,list(TEN)].astype(float).dropna(); x=np.array([TEN[c] for c in r.index]); return np.interp(yrs,x,r.values)/100
us_days=pd.read_csv(f"{S}/crwv/ndx.csv",index_col=0,parse_dates=True).index
rows_d,rows_w,chk=[],[],[]
for b,(f,cpn,mat) in BONDS.items():
    h=open(f"{S}/bonds/k_{f}.html",encoding="utf-8").read()
    t=pd.DataFrame(json.loads(re.search(r'class=bond-chart-data>(.*?)</script>',h,flags=re.S).group(1))["t"],columns=["ts","px","y","vol"])
    # JSON 시각 = 동부시간 벽시계 + 12시간(UTC 표기). 페이지 표의 체결 시각(예: 12/04 15:27 ET)과 대조해 확인
    t["dt"]=pd.to_datetime(t.ts,unit="ms")-pd.Timedelta(hours=12); t["d"]=t.dt.dt.normalize()
    t=t.sort_values("dt")
    full_from=pd.Timestamp("2026-09-08")
    # 일별: 개별 체결이 모두 있는 구간, 미국 거래일만, $10만 이상 체결의 중앙값
    td=t[(t.d>=full_from)&(t.d.isin(us_days))&(t.vol>=1e5)]
    day=td.groupby("d").px.median()
    # 주별: 매주(금요일 마감) 마지막 체결 — 전 구간 같은 규칙(Kilambi 축약 방식과 동일)
    wk=t.set_index("dt").px.resample("W-FRI").last().dropna()
    wkd=t.set_index("dt").d.resample("W-FRI").last().reindex(wk.index)
    mat_t=pd.Timestamp(mat)
    for d,p in day.items():
        y=ytm(p,cpn,mat,d); g=cmt(d,(mat_t-d).days/365.25); rows_d.append({"d":d,"bond":b,"px":p,"ytm":y,"spr":(y-g)*1e4 if g==g else np.nan,"n":int((td.d==d).sum())})
    for w,p in wk.items():
        d=wkd[w]; y=ytm(p,cpn,mat,d); g=cmt(d,(mat_t-d).days/365.25)
        if g!=g:  # 그날 국채 금리가 없으면(휴일 체결 등) 그 주 이전 영업일 금리 사용하지 않고 결측
            pass
        rows_w.append({"w":w,"d":d,"bond":b,"px":p,"ytm":y,"spr":(y-g)*1e4 if g==g else np.nan})
    # Kilambi 표시값과 대조: 12/3 마지막 체결
    last=t[t.d==pd.Timestamp("2026-12-03")].iloc[-1]
    chk.append((b,last.px,round(ytm(last.px,cpn,mat,pd.Timestamp("2026-12-03"))*100,2),round((ytm(last.px,cpn,mat,pd.Timestamp("2026-12-03"))-cmt(pd.Timestamp("2026-12-03"),(mat_t-pd.Timestamp("2026-12-03")).days/365.25))*1e4)))
D=pd.DataFrame(rows_d); W=pd.DataFrame(rows_w)
D.to_csv(f"{S}/cw/daily_spreads.csv",index=False); W.to_csv(f"{S}/cw/weekly_spreads.csv",index=False)
print("12/3 마지막 체결 기준 대조 (가격, 만기수익률%, 국채대비 bp):",chk)
print("일별 관측:",D.groupby("bond").agg(n=("spr","count"),first=("d","min"),last=("d","max"),med_trades=("n","median")).to_string())
print("주별 관측:",W.groupby("bond").agg(n=("spr","count"),first=("w","min"),last=("w","max")).to_string())
print(D.pivot(index="d",columns="bond",values="spr").round(0).iloc[[0,10,20,30,40,50,-3,-2,-1]])
