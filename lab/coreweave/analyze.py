import json, numpy as np, pandas as pd, statsmodels.api as sm, warnings
warnings.filterwarnings("ignore")
S=__import__('os').environ.get('CW_DIR','.')
P=lambda *a: print(*a)
# ---------- 미국 쪽 ----------
L=lambda n: pd.read_csv(f"{S}/crwv/{n}.csv",index_col=0,parse_dates=True).iloc[:,0]
U=pd.DataFrame({k:L(k) for k in ["crwv","ndx","sox"]})
def nq(t):
    j=json.load(open(f"{S}/bonds4/nq_{t}.json")); r=pd.DataFrame(j["data"]["tradesTable"]["rows"])
    return pd.Series(r.close.str.replace(",","").astype(float).values,index=pd.to_datetime(r.date,format="%m/%d/%Y")).sort_index()
def tr(t):
    p=nq(t); dv=pd.Series({pd.Timestamp(e["ex_date"]):e["distribution_per_share"] for e in json.load(open(f"{S}/bonds6/atl_div_{t}.json"))["events"]})
    r=(p+dv.reindex(p.index).fillna(0))/p.shift(1)-1
    return r[r.index>=pd.Timestamp("2025-12-22")]       # 분배금 자료가 있는 구간만
hy=(np.log1p(tr("HYG"))-np.log1p(tr("IEI"))).rename("hy")   # 하이일드 대용: HYG−IEI 총수익률 차(음수=신용 악화)
ru=np.log(U).diff()
ru["hy"]=hy
D=pd.read_csv(f"{S}/cw/daily_spreads.csv",parse_dates=["d"]); W=pd.read_csv(f"{S}/cw/weekly_spreads.csv",parse_dates=["w","d"])
# 일별 스프레드 변화: 같은 채권의 '직전 미국 거래일' 관측이 있을 때만(건너뛰기 없음, 보간 없음)
usd=U.index
def chg(df,key,cal):
    out=[]
    for b,g in df.dropna(subset=["spr"]).groupby("bond"):
        s=g.set_index(key).spr; pos=pd.Series(np.arange(len(cal)),index=cal)
        i=pos.reindex(s.index); ok=i.diff()==1
        out.append(s.diff()[ok].rename(b))
    return pd.concat(out,axis=1)
dD=chg(D,"d",usd)                                     # 채권별 일별 변화(bp)
wcal=pd.DatetimeIndex(sorted(W.w.unique()))
wcal=pd.date_range(W.w.min(),W.w.max(),freq="W-FRI")
dW=chg(W,"w",wcal)
cs=dD.mean(axis=1,skipna=True).rename("ds"); csn=dD.notna().sum(axis=1)    # 날짜당 한 번: 가능한 채권 평균
cw=dW.mean(axis=1,skipna=True).rename("ds")
P("== 자료 ==")
P(f"일별 합성 스프레드 변화: {cs.index.min().date()}~{cs.index.max().date()}, {len(cs)}일 (채권 수 분포 {csn.value_counts().to_dict()})")
P(f"주별 합성 스프레드 변화: {cw.index.min().date()}~{cw.index.max().date()}, {len(cw)}주")
P("채권 간 일별 변화 상관:\n",dD.corr().round(2).to_string())
P("일별 변화 표준편차(bp):",dD.std().round(1).to_dict(),"| 최대 절대값 날짜:",cs.abs().nlargest(5).round(0).to_dict())
# ---------- 2. 선행·후행 ----------
X=pd.concat([cs,ru.reindex(cs.index)],axis=1)
P("\n== 2. 일별 선행·후행: corr(스프레드 변화_t, 수익률_t+k) — k<0 이면 주식이 먼저, k>0 이면 채권이 먼저 ==")
R=ru.copy()
for u in ["crwv","ndx","sox","hy"]:
    line=[]
    for k in range(-3,4):
        z=pd.concat([cs,R[u].shift(-k).reindex(cs.index)],axis=1).dropna(); line.append(f"k={k:+d}:{z.iloc[:,0].corr(z.iloc[:,1]):+.2f}")
    P(f"  {u:5s}"," ".join(line), f"n≈{len(z)}")
def ols(y,Xc,h=None):
    d=pd.concat([y,Xc],axis=1).dropna(); m=sm.OLS(d.iloc[:,0],sm.add_constant(d.iloc[:,1:]))
    return m.fit(cov_type="HAC",cov_kwds={"maxlags":h}) if h else m.fit(cov_type="HC1")
# 그랜저형: 어제 주식 → 오늘 채권 / 어제 채권 → 오늘 주식
for u in ["crwv","sox","ndx"]:
    a=ols(cs,pd.concat([cs.shift(1).rename("ds_l1"),R[u].shift(1).reindex(cs.index).rename(f"{u}_l1"),R[u].reindex(cs.index).rename(u)],axis=1))
    b=ols(R[u].reindex(cs.index),pd.concat([R[u].shift(1).reindex(cs.index).rename(f"{u}_l1"),cs.shift(1).rename("ds_l1")],axis=1))
    P(f"  [{u}] 어제 {u}→오늘 스프레드 t={a.tvalues[f'{u}_l1']:+.2f} (같은날 {u} t={a.tvalues[u]:+.2f}) | 어제 스프레드→오늘 {u} t={b.tvalues['ds_l1']:+.2f}  n={int(a.nobs)}")
P("주별 (전 구간, 2025-05~):")
UW=np.log(U.resample("W-FRI").last()).diff()
for u in ["crwv","ndx","sox"]:
    line=[]
    for k in range(-2,3):
        z=pd.concat([cw,UW[u].shift(-k)],axis=1).dropna(); line.append(f"k={k:+d}:{z.iloc[:,0].corr(z.iloc[:,1]):+.2f}")
    P(f"  {u:5s}"," ".join(line), f"n≈{len(z)}")
for u in ["crwv","sox"]:
    b=ols(UW[u].reindex(cw.index),pd.concat([UW[u].shift(1).reindex(cw.index).rename("l1"),cw.shift(1).rename("ds_l1"),UW["ndx"].shift(1).reindex(cw.index).rename("ndx_l1")],axis=1))
    a=ols(cw,pd.concat([cw.shift(1).rename("ds_l1"),UW[u].shift(1).reindex(cw.index).rename("u_l1")],axis=1))
    P(f"  [{u}] 지난주 스프레드→이번주 {u} t={b.tvalues['ds_l1']:+.2f} | 지난주 {u}→이번주 스프레드 t={a.tvalues['u_l1']:+.2f}  n={int(b.nobs)}")
# ---------- 한국 쪽 ----------
O={k:pd.read_csv(f"{S}/crwv/ohlc/{k}.csv",index_col=0,parse_dates=True) for k in ["kospi","sec","hynix"]}
def kr_frame(k):
    df=O[k]; g=np.log(df.open/df.close.shift(1)); it=np.log(df.close/df.open); c=np.log(df.close)
    rows=[]
    idx=df.index
    for i in range(1,len(idx)):
        d=idx[i]; pk=idx[i-1]; nights=usd[(usd>=pk)&(usd<d)]
        if len(nights)==0: continue
        rec={"d":d,"gap":g[d],"intra":it[d]}
        for u in ["crwv","ndx","sox","hy"]:
            v=ru[u].reindex(nights); rec[u]=v.sum() if v.notna().all() else np.nan
        v=cs.reindex(nights); rec["ds"]=v.sum() if v.notna().all() else np.nan
        for h in [1,5,10,20]:   # 반응 당일 이후: 당일 종가 → h거래일 뒤 종가
            rec[f"f{h}"]=c.iloc[i+h]-c.iloc[i] if i+h<len(idx) else np.nan
        # 급락 위험: 이후 10거래일 안 최저 종가 대비 하락폭, −3% 이하 하루 발생 여부
        fut=c.iloc[i+1:i+11]
        rec["mdd10"]=(fut.min()-c.iloc[i]) if len(fut)==10 else np.nan
        dr=np.diff(c.iloc[i:i+11].values)
        rec["crash10"]=float((dr<=np.log(0.97)).any()) if len(fut)==10 else np.nan
        rows.append(rec)
    return pd.DataFrame(rows).set_index("d")
def oos(d,y,base,add,start=None):
    d=d[[y]+base+add].dropna(); n=len(d); start=start or n//2
    e0=[];e1=[]
    for i in range(start,n):
        tr_,te=d.iloc[:i],d.iloc[i:i+1]
        for cols,e in [(base,e0),(base+add,e1)]:
            m=sm.OLS(tr_[y],sm.add_constant(tr_[cols],has_constant="add")).fit()
            e.append(float(te[y].iloc[0]-m.predict(sm.add_constant(te[cols],has_constant="add")).iloc[0]))
    e0,e1=np.array(e0),np.array(e1); return 1-(e1**2).sum()/(e0**2).sum(), len(e0)
P("\n== 3·5. 한국 시초가 갭·장중 수익: 기준(반도체+나스닥+코어위브 주가) 대비 회사채 스프레드 추가 ==")
P("   표시: 스프레드 계수(10bp당 %) [t], 전체 R² 증가, 순차 표본 외 MSE 개선률(+면 개선) / 하이일드 대용치 추가 후 스프레드 t")
K={k:kr_frame(k) for k in O}
base=["sox","ndx","crwv"]
for k,df in K.items():
    for y in ["gap","intra"]:
        d=df[[y]+base+["ds","hy"]].dropna()
        a=ols(d[y],d[base]); b=ols(d[y],d[base+["ds"]]); c=ols(d[y],d[base+["hy","ds"]])
        imp,n_o=oos(d,y,base,["ds"])
        P(f"  {k:6s} {('갭' if y=='gap' else '장중'):3s} n={len(d)}  계수 {b.params['ds']*10*100:+.2f}% [t={b.tvalues['ds']:+.2f}]  R² {a.rsquared:.3f}→{b.rsquared:.3f}  표본외 {imp:+.1%} (예측 {n_o}개) | +HY 후 t={c.tvalues['ds']:+.2f} (HY t={c.tvalues['hy']:+.2f})")
P("\n== 4·5. 이후 수익률·급락 위험 (반응 당일 종가 이후, 겹치는 구간은 Newey-West) ==")
P("   설명변수: 당일 밤까지 5일 누적 스프레드 변화(합성)와 1일 변화, 통제: 같은 밤 반도체·나스닥·코어위브·HY")
for k,df in K.items():
    df=df.copy(); df["ds5"]=df.ds.rolling(5).sum()
    for y,h in [("f1",1),("f5",5),("f10",10),("f20",20),("mdd10",10),("crash10",10)]:
        out=[]
        for v in ["ds","ds5"]:
            d=df[[y,v]+base+["hy"]].dropna()
            m=ols(d[y],d[[v]+base+["hy"]],h=max(1,h))
            m0=ols(d[y],d[[v]],h=max(1,h))
            out.append(f"{v}: 단순 t={m0.tvalues[v]:+.2f} r={d[y].corr(d[v]):+.2f} / 통제 t={m.tvalues[v]:+.2f}")
        P(f"  {k:6s} {y:7s} n={len(d)} 독립구간≈{len(d)//h}  "+" | ".join(out))
# ---------- 주별 (장기) ----------
P("\n== 4. 주별 장기 구간: 이번 주 스프레드 변화 → 한국 다음 1·2·4주 (첫 반응일 종가 이후) ==")
for k in ["kospi","sec","hynix"]:
    c=np.log(O[k].close)
    rows=[]
    for w in cw.index:
        nxt=c.index[c.index>w]
        if len(nxt)<1: continue
        i0=c.index.get_loc(nxt[0])
        rec={"w":w,"ds":cw[w],"react":c.iloc[i0]-c[c.index<=w].iloc[-1]}
        for h,nm in [(5,"f1w"),(10,"f2w"),(20,"f4w")]: rec[nm]=c.iloc[i0+h]-c.iloc[i0] if i0+h<len(c) else np.nan
        for u in ["crwv","ndx","sox"]: rec[u]=UW[u].get(w,np.nan)
        rows.append(rec)
    d0=pd.DataFrame(rows).set_index("w")
    out=[]
    for y,h in [("react",1),("f1w",1),("f2w",2),("f4w",4)]:
        d=d0[[y,"ds"]+base].dropna(); m=ols(d[y],d[["ds"]+base],h=h); m0=ols(d[y],d[["ds"]],h=h)
        out.append(f"{y}: r={d[y].corr(d.ds):+.2f} 단순t={m0.tvalues['ds']:+.2f} 통제t={m.tvalues['ds']:+.2f}")
    P(f"  {k:6s} n={len(d)} | "+" | ".join(out))
# ---------- 6. 이상치 민감도 ----------
P("\n== 6. 이상치 민감도 (한국 갭·장중, 기준+스프레드 모형의 스프레드 t) ==")
for k,df in K.items():
    for y in ["gap","intra"]:
        d=df[[y]+base+["ds"]].dropna(); res=[]
        t_all=ols(d[y],d[base+["ds"]]).tvalues["ds"]
        top=d.ds.abs().nlargest(3).index; t_drop=ols(d.drop(top)[y],d.drop(top)[base+["ds"]]).tvalues["ds"]
        dw=d.copy(); lo,hi=dw.ds.quantile([.05,.95]); dw["ds"]=dw.ds.clip(lo,hi); t_w=ols(dw[y],dw[base+["ds"]]).tvalues["ds"]
        ts=[ols(d.drop(i)[y],d.drop(i)[base+["ds"]]).tvalues["ds"] for i in d.index]
        sp=pd.Series(sm.OLS(d[y],sm.add_constant(d[base])).fit().resid).corr(d.ds,method="spearman")
        P(f"  {k:6s} {('갭' if y=='gap' else '장중'):3s} 전체 t={t_all:+.2f} | 상위3일 제외 {t_drop:+.2f} | 5%·95% 절단 {t_w:+.2f} | 하나씩 빼기 범위 {min(ts):+.2f}~{max(ts):+.2f} | 잔차 순위상관 {sp:+.2f}")
P("\n== 채권별 따로 (합성 대신, 코스피 갭·장중 스프레드 t) ==")
for b in dD.columns:
    s=dD[b]
    for y in ["gap","intra"]:
        df=K["kospi"].copy()
        vals=[]
        for d in df.index:
            pk=O["kospi"].index[O["kospi"].index<d][-1]; nights=usd[(usd>=pk)&(usd<d)]; v=s.reindex(nights); vals.append(v.sum() if len(nights) and v.notna().all() else np.nan)
        df["dsb"]=vals; d=df[[y]+base+["dsb"]].dropna(); m=ols(d[y],d[base+["dsb"]])
        P(f"  {b} {('갭' if y=='gap' else '장중')} n={len(d)} t={m.tvalues['dsb']:+.2f}")
