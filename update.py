#!/usr/bin/env python3
"""Pulls the current season from ESPN, recomputes all current-season numbers and writes data.json.
Run:  python update.py            (uses ESPN; set ESPN_S2 and SWID env vars if the league is private)
      python update.py --local DIR (reads the three saved ESPN files from DIR, for testing)"""
import json,math,sys,os,collections,datetime,urllib.request,urllib.error
import numpy as np
LEAGUE=53513435;YEAR=2026
POS={1:'QB',2:'RB',3:'WR',4:'TE',5:'K',16:'DST'};RK={'QB':13,'RB':30,'WR':36,'TE':13,'K':12,'DST':12}
HERE=os.path.dirname(os.path.abspath(__file__))
H=json.load(open(os.path.join(HERE,'history.json')))
import hashlib
hh=lambda o:hashlib.sha256(o.encode()).hexdigest()[:12]
CAN=lambda o:H['alias'].get(hh(o),hh(o))
rng=np.random.default_rng(7)
Phi=lambda z:0.5*(1+math.erf(z/math.sqrt(2)))
# ---------------- load
def espn(params):
    url=f'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{YEAR}/segments/0/leagues/{LEAGUE}?{params}'
    h={'User-Agent':'Mozilla/5.0','Accept':'application/json'}
    if os.environ.get('ESPN_S2') and os.environ.get('SWID'): h['Cookie']=f"espn_s2={os.environ['ESPN_S2']}; SWID={os.environ['SWID']}"
    try: d=json.load(urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=120))
    except urllib.error.HTTPError as e: sys.exit(f'ESPN returned HTTP {e.code}. If your league is private, set the ESPN_S2 and SWID secrets.')
    return d[0] if isinstance(d,list) else d
if '--local' in sys.argv:
    p=sys.argv[sys.argv.index('--local')+1];f=lambda k:(lambda d:d[0] if isinstance(d,list) else d)(json.load(open(os.path.join(p,k+'_-_Tree_Adventure.json'))))
    R,M,D=f('Team_Roster_and_Settings'),f('Matchups_and_Scores'),f('Draft_and_Transactions')
else:
    R=espn('view=mTeam&view=mRoster&view=mSettings');M=espn('view=mMatchup&view=mMatchupScore');D=espn('view=mDraftDetail&view=mTransactions2')
assert R['seasonId']==YEAR
teams_raw=sorted(R['teams'],key=lambda t:t['id']);ids=[t['id'] for t in teams_raw];T=len(ids);ix={i:k for k,i in enumerate(ids)}
mem={m['id']:m for m in R['members']}
owners=H['owners']
def oidx(o):
    o=CAN(o)
    if o not in owners: owners.append(o)
    return owners.index(o)
own_of={t['id']:oidx(t['primaryOwner']) for t in teams_raw}
cur_of={o:i for i,o in own_of.items()} ;cur_of={v:k for k,v in own_of.items()}
tn={t['id']:t['name'] for t in teams_raw}
def label(o): return tn[cur_of[o]] if o in cur_of else H['former'].get(str(o),'?')
def first(m): return ((m.get('firstName') or m.get('displayName') or '').split() or [''])[0].capitalize()
fname={own_of[t['id']]:first(mem.get(t['primaryOwner'],{})) for t in teams_raw}
# ---------------- schedule
reg={};fut=[];wbg=[];live={}
for s in M['schedule']:
    w=s['matchupPeriodId'];tier=s['playoffTierType'];a=s['home']['teamId'];b=s.get('away',{}).get('teamId')
    if tier=='NONE':
        if s['winner']=='UNDECIDED':
            fut.append((w,a,b));h_,a_=s['home'],s['away']
            live[(w,a,b)]=tuple(float(x.get(k) or 0) for x,k in((h_,'totalPointsLive'),(a_,'totalPointsLive'),(h_,'totalProjectedPointsLive'),(a_,'totalProjectedPointsLive')))
        else: reg.setdefault(w,[]).append((a,s['home']['totalPoints'],b,s['away']['totalPoints']))
    elif tier=='WINNERS_BRACKET' and b and s['winner']!='UNDECIDED': wbg.append((w,a,s['home']['totalPoints'],b,s['away']['totalPoints']))
W=sorted(reg);G=len(W);RW=max(list(reg)+[f[0] for f in fut]);last=W[-1]
sc={i:[] for i in ids};wins={i:0 for i in ids};pf={i:0.0 for i in ids};pa={i:0.0 for i in ids};ap={i:0 for i in ids}
for w in W:
    for a,sa,b,sb in reg[w]:
        sc[a].append(sa);sc[b].append(sb);pf[a]+=sa;pf[b]+=sb;pa[a]+=sb;pa[b]+=sa;wins[a if sa>sb else b]+=1
    v=[sc[i][-1] for i in ids]
    for i in ids: ap[i]+=sum(1 for z in v if z<sc[i][-1])
mu={i:float(np.mean(sc[i])) for i in ids};sd={i:max(float(np.std(sc[i],ddof=1)),18) for i in ids}
LW=min([f[0] for f in fut],default=None)
def gd(g):
    w,a,b=g
    if w==LW and g in live:
        la,lb,pa_,pb_=live[g]
        def one(l,p,i):
            p=p if p>0 else mu[i];rs=1.0 if l<=0 else max(0.0,1-l/max(p,l+1e-9));return l+rs*mu[i],max(sd[i]*math.sqrt(max(rs,0.04)),4.0)
        ma,sa=one(la,pa_,a);mb,sb=one(lb,pb_,b);return ma,sa,mb,sb,la,lb
    return mu[a],sd[a],mu[b],sd[b],0.0,0.0
# ---------------- standings sim
def sim_reg(N=20000):
    Wm=np.tile(np.array([wins[i] for i in ids],float),(N,1));Pm=np.tile(np.array([pf[i] for i in ids]),(N,1));OUT=np.zeros((N,len(fut)),bool)
    for j,g in enumerate(fut):
        ma,sa,mb,sb,_,_=gd(g);w,a,b=g;xa=rng.normal(ma,sa,N);xb=rng.normal(mb,sb,N);OUT[:,j]=xa>xb
        Wm[:,ix[a]]+=xa>xb;Wm[:,ix[b]]+=xb>xa;Pm[:,ix[a]]+=xa;Pm[:,ix[b]]+=xb
    return Wm,Pm,OUT
Wm,Pm,OUT=sim_reg();rank=(-(Wm*100000+Pm)).argsort(1).argsort(1)
dd={t['id']:t['draftDayProjectedRank'] for t in teams_raw}
# luck by schedule swap
def swap():
    scw={i:{} for i in ids};op={i:{} for i in ids}
    for w in W:
        for a,sa,b,sb in reg[w]: scw[a][w]=sa;scw[b][w]=sb;op[a][w]=b;op[b][w]=a
    PA={j:sum(scw[op[j][w]][w] for w in W) for j in ids}
    def wn(i,j): return sum(1 for w in W if scw[i][w]>(scw[j][w] if op[j][w]==i else scw[op[j][w]][w]))
    out={}
    for i in ids:
        o=[j for j in ids if j!=i];v=[wn(i,j) for j in o]
        out[i]=dict(avg=float(np.mean(v)),tough=wn(i,max(o,key=lambda j:PA[j])),easy=wn(i,min(o,key=lambda j:PA[j])))
    return out
SW=swap()
teams=[]
for i in ids:
    k=ix[i];r=rank[:,k]
    teams.append(dict(id=i,ab=teams_raw[k]['abbrev'],n=tn[i],o=fname[own_of[i]],w=wins[i],l=G-wins[i],pf=round(pf[i],1),pa=round(pa[i],1),apw=ap[i],apl=G*(T-1)-ap[i],
      luck=round(wins[i]-G*ap[i]/(G*(T-1)),1),ew=round(float(Wm[:,k].mean()),1),po=round(float((r<6).mean()*100),1),bye=round(float((r<2).mean()*100),1),
      mu=round(mu[i],1),sd=round(sd[i],1),sc=[round(x,1) for x in sc[i]],dd=dd[i]))
teams.sort(key=lambda t:(-t['w'],-t['pf']))
nxt=min([f[0] for f in fut if f[0]<=RW],default=last+1)
mu_next=[]
for g in fut:
    if g[0]==nxt:
        ma,sa,mb,sb,la,lb=gd(g);mu_next.append([g[1],g[2],round(Phi((ma-mb)/math.sqrt(sa**2+sb**2))*100),round(la,1),round(lb,1)])
res=[[a,round(sa,1),b,round(sb,1)] for a,sa,b,sb in reg[last]]
# ---------------- playoff scenarios
rkm=(-(Wm*100000+Pm)).argsort(1);N_=len(rkm);n_=len(fut);w0=np.array([wins[i] for i in ids]);exact=n_<=14
if exact:
    K=1<<n_;outc=((np.arange(K)[:,None]>>np.arange(n_))&1).astype(bool) if n_ else np.zeros((1,0),bool);Wk=np.tile(w0,(K,1))
    for j,(w,a,b) in enumerate(fut): Wk[:,ix[a]]+=outc[:,j];Wk[:,ix[b]]+=~outc[:,j]
    best=(Wk[:,None,:]>Wk[:,:,None]).sum(2)+1;worst=(Wk[:,None,:]>=Wk[:,:,None]).sum(2)
scen={}
for i in ids:
    k=ix[i];own=[j for j,(w,a,b) in enumerate(fut) if i in(a,b)];stt='alive'
    if exact:
        if (worst[:,k]<=2).all(): stt='bye'
        elif (worst[:,k]<=6).all(): stt='clinched'
        elif (best[:,k]>6).all(): stt='out'
    pos=(rkm==k).argmax(1);combos=[]
    if len(own)<=3:
        for pat in range(1<<len(own)):
            mS=np.ones(N_,bool);mE=np.ones(len(outc),bool) if exact else None
            for t_,j in enumerate(own):
                win=bool((pat>>t_)&1);need=win if i==fut[j][1] else not win;mS&=OUT[:,j]==need
                if exact: mE&=outc[:,j]==need
            prob=round(float((pos[mS]<6).mean()*100),1) if mS.sum()>=30 else None;tag=None
            if exact and mE.any():
                if (worst[mE,k]<=6).all(): tag='in'
                elif (best[mE,k]>6).all(): tag='out'
            combos.append([[[fut[j][0],'W' if (pat>>t_)&1 else 'L'] for t_,j in enumerate(own)],tag,prob])
    rv=np.concatenate([rkm[pos==5,6],rkm[pos==6,5]]);rival=None;gap=None
    if len(rv)>=0.02*N_:
        rid=ids[int(np.bincount(rv,minlength=T).argmax())];rival=rid;gap=round(pf[i]-pf[rid],1)
    seeds=[round(float((pos==s).mean()*100),1) for s in range(6)]
    scen[str(i)]=dict(st=stt,combos=combos,seeds=seeds,rv=rival,gap=gap)
SC=dict(fut=[[g[0],g[1],g[2]]+[round(x,1) for x in gd(g)] for g in fut],cw=LW,tc=scen)
# ---------------- players, draft value
pl={}
for t in teams_raw:
    for e in t['roster']['entries']:
        p=e['playerPoolEntry']['player'];r=e['playerPoolEntry'].get('ratings',{}).get('0',{})
        st=[x for x in p.get('stats',[]) if x['seasonId']==YEAR and x['statSplitTypeId']==0 and x['statSourceId']==0]
        pl[p['id']]=dict(n=p['fullName'],p=POS.get(p['defaultPositionId'],'?'),pts=round(st[0]['appliedTotal'],1) if st else 0.0,avg=round(st[0].get('appliedAverage',0),1) if st else 0.0,pr=r.get('positionalRanking'),t=t['id'])
def vorp(players,Tn):
    by={}
    for k,(p,v) in players.items(): by.setdefault(p,[]).append(v)
    rep={p:sorted(v,reverse=True)[min(len(v),max(1,round(RK.get(p,12)*Tn/12)))-1] for p,v in by.items()}
    return {k:round(v-rep[p],1) for k,(p,v) in players.items()}
vp=vorp({k:(q['p'],q['pts']) for k,q in pl.items()},12)
for k,q in pl.items(): q['v']=vp[k]
picks=D['draftDetail']['picks'];rd={p['playerId']:p['roundId'] for p in picks}
byr=collections.defaultdict(list)
for p in picks:
    if p['playerId'] in pl: byr[p['roundId']].append(pl[p['playerId']]['v'])
ravg={r:float(np.mean(v)) for r,v in byr.items()}
dp=[[p['overallPickNumber'],p['roundId'],p['teamId'],pl[p['playerId']]['n'],pl[p['playerId']]['p'],pl[p['playerId']]['pts'],round(pl[p['playerId']]['v']-ravg[p['roundId']],1),int(p['keeper']),pl[p['playerId']]['t']] for p in picks if p['playerId'] in pl]
kp=[[p['teamId'],pl[p['playerId']]['n'],pl[p['playerId']]['p'],p['roundId'],pl[p['playerId']]['pts'],pl[p['playerId']]['pr'],round(pl[p['playerId']]['v']-ravg[p['roundId']],1)] for p in picks if p['keeper'] and p['playerId'] in pl]
board={}
for pid,q in pl.items():
    if q['p'] in('DST','K'): continue
    c=rd.get(pid,16);board.setdefault(q['t'],[]).append([q['n'],q['p'],c,q['pts'],q['pr'],round(q['v']-ravg.get(c,ravg.get(16,0)),1)])
for t in board: board[t]=sorted(board[t],key=lambda x:-x[5])[:4]
# ---------------- title odds / SOS
rounds=H['rounds']
def title_sim(N=20000):
    Wn=np.array([wins[i] for i in ids],float);Pn=np.array([pf[i] for i in ids]);Wm_=np.tile(Wn,(N,1));Pm_=np.tile(Pn,(N,1))
    for g in fut:
        ma,sa_,mb,sb_,_,_=gd(g);w,a,b=g;sa=rng.normal(ma,sa_,N);sb=rng.normal(mb,sb_,N);Wm_[:,ix[a]]+=sa>sb;Wm_[:,ix[b]]+=sb>sa;Pm_[:,ix[a]]+=sa;Pm_[:,ix[b]]+=sb
    st=(-(Wm_*100000+Pm_)).argsort(1)[:,:6];win={};mua=np.array([mu[i] for i in ids]);sda=np.array([sd[i] for i in ids])
    for r,games in enumerate(rounds):
        for g,(a_,b_) in enumerate(games):
            fn_=lambda s:st[:,s[1]-1] if s[0]=='seed' else win[(s[1],s[2])]
            A,B=fn_(a_),fn_(b_);win[(r,g)]=np.where(rng.normal(mua[A],sda[A])>rng.normal(mua[B],sda[B]),A,B)
    return np.bincount(win[(len(rounds)-1,0)],minlength=T)/N*100
tt=title_sim()
pct={i:wins[i]/G for i in ids};opp=collections.defaultdict(list);remo=collections.defaultdict(list)
for w in W:
    for a,_,b,_ in reg[w]: opp[a].append(pct[b]);opp[b].append(pct[a])
for w,a,b in fut: opp[a].append(pct[b]);opp[b].append(pct[a]);remo[a].append(pct[b]);remo[b].append(pct[a])
cx={str(i):dict(title=round(float(tt[ix[i]]),1),sos=round(float(np.mean(opp[i])),3),rem=round(float(np.mean(remo[i])),3) if remo[i] else None,tough=SW[i]['tough'],easy=SW[i]['easy'],avg=round(SW[i]['avg'],1)) for i in ids}
# ---------------- games list (history + this season), rivalries, records
lab=label
games=[g+[0] for g in []]
G_all=[[y,w,a,sa,b,sb,po] for y,w,a,sa,b,sb,po in H['games']]
for w in W:
    for a,sa,b,sb in reg[w]: G_all.append([YEAR,w,own_of[a],round(sa,1),own_of[b],round(sb,1),0])
for w,a,sa,b,sb in wbg: G_all.append([YEAR,w,own_of[a],round(sa,1),own_of[b],round(sb,1),1])
riv_g=collections.defaultdict(list)
for y,w,a,sa,b,sb,po in G_all:
    if a in cur_of and b in cur_of:
        ca,cb=cur_of[a],cur_of[b]
        if ca>cb: ca,cb,sa,sb=cb,ca,sb,sa
        riv_g[(ca,cb)].append([y,w,sa,sb])
riv={}
for (a,b),gs in riv_g.items():
    gs.sort(key=lambda g:(-g[0],-g[1]))
    riv[f'{a}-{b}']=dict(w=[sum(g[2]>g[3] for g in gs),sum(g[3]>g[2] for g in gs)],pf=[round(sum(g[2] for g in gs)/len(gs),1),round(sum(g[3] for g in gs)/len(gs),1)],g=gs[:6],n=len(gs))
GL=[[y,w,lab(a),sa,lab(b),sb,po] for y,w,a,sa,b,sb,po in G_all]
real=lambda x:x[3]>0 and x[5]>0
def top(f,rev,k=5,flt=real): return sorted([x for x in GL if flt(x)],key=f,reverse=rev)[:k]
pfl=[[y,o,v,g] for y,o,v,g in H['pf']]
if G>=RW and not fut: pfl+=[[YEAR,own_of[i],round(pf[i],1),G] for i in ids]
pfs=[[y,lab(o),v,g] for y,o,v,g in pfl]
complete=(G>=RW and not fut)
ppw=[[y,o,v,g,round(v/g,1),0] for y,o,v,g in pfs if g]
if G>=4 and not complete: ppw+=[[YEAR,tn[i],round(pf[i],1),G,round(pf[i]/G,1),1] for i in ids]
runs=[[y,lab(ch),n_,a,t,gs] for y,ch,n_,a,t,gs in H['runs']]
ps=sorted(H['ps']+[[YEAR,q['n'],q['p'],q['pts'],own_of[q['t']]] for q in pl.values() if q['pts']],key=lambda r:-r[3])[:10]
rb=dict(hi=top(lambda x:max(x[3],x[5]),True,6),lo=top(lambda x:min(x[3],x[5]),False,6),cb=top(lambda x:x[3]+x[5],True),cl=top(lambda x:x[3]+x[5],False),
 bl=top(lambda x:abs(x[3]-x[5]),True),cs=top(lambda x:abs(x[3]-x[5]),False),shi=sorted(pfs,key=lambda r:-r[2])[:5],slo=sorted(pfs,key=lambda r:r[2])[:5],
 ps=[[y,nm_,p_,pts,lab(o)] for y,nm_,p_,pts,o in ps],pwh=sorted(ppw,key=lambda r:-r[4])[:5],pwl=sorted(ppw,key=lambda r:r[4])[:5],runs=sorted(runs,key=lambda r:-r[3]))
# ownership + positions
own=collections.defaultdict(set)
for o,name,ys in H['own']: own[(o,name)].update(ys)
for q in pl.values(): own[(own_of[q['t']],q['n'])].add(YEAR)
for p in picks:
    nm_=pl.get(p['playerId'],{}).get('n') or H['pnames'].get(str(p['playerId']))
    if nm_: own[(own_of[p['teamId']],nm_)].add(YEAR)
cnt=sorted([[name,lab(o),len(ys),sorted(ys)] for (o,name),ys in own.items() if len(ys)>=2],key=lambda r:(-r[2],r[0]))[:40]
posp=collections.defaultdict(lambda:collections.defaultdict(float))
for o,d in H['posp'].items():
    for p,v in d.items(): posp[int(o)][p]+=v
for q in pl.values():
    if q['p']!='?': posp[own_of[q['t']]][q['p']]+=q['pts']
pm=sorted([[lab(o),round(sum(v.values())),{k:round(x) for k,x in v.items()}] for o,v in posp.items()],key=lambda r:-r[1])
# team names
nh=[]
order=[own_of[i] for i in ids]+sorted([o for o in range(len(owners)) if o not in cur_of],key=lambda o:(H['nh'].get(str(o)) or [[9999]])[0][0])
for o in order:
    hist=[list(x) for x in H['nh'].get(str(o),[]) if x[0]!=YEAR]
    if o in cur_of: hist.append([YEAR,tn[cur_of[o]]])
    runs_=[]
    for y,nm_ in hist:
        if runs_ and runs_[-1][2]==nm_ and runs_[-1][1]==y-1: runs_[-1][1]=y
        else: runs_.append([y,y,nm_])
    nh.append([lab(o),o in cur_of,[[a if a==b else f'{a}–{b}',nm_] for a,b,nm_ in runs_],fname.get(o) or H['first'].get(str(o),'')])
# ---------------- pace, power, this week in history, playoff curve
allpf=[v for y,o,v,g in H['pf']]
pace=[]
for i in ids:
    pr=pf[i]/G*14;pace.append([tn[i],round(pf[i],1),G,round(pr,1),1+sum(v>pr for v in allpf),1+sum(v<pr for v in allpf)])
pace.sort(key=lambda r:-r[3])
def power(upto):
    rows={}
    for i in ids:
        s_=sorted([(w,sa if a==i else sb,(sa>sb) if a==i else (sb>sa)) for w in W if w<=upto for a,sa,b,sb in reg[w] if i in(a,b)])
        l3=s_[-3:];la=np.mean([x[1] for x in l3]);sa_=np.mean([x[1] for x in s_]);rows[i]=(0.6*la+0.4*sa_,la,sa_,sum(x[2] for x in l3),len(l3))
    order=sorted(ids,key=lambda i:-rows[i][0]);return rows,{i:k+1 for k,i in enumerate(order)}
cr,rk=power(last);_,prev=power(last-1) if G>1 else (None,rk)
pw=sorted([[i,rk[i],prev[i]-rk[i],round(cr[i][1],1),round(cr[i][2],1),f"{cr[i][3]}-{cr[i][4]-cr[i][3]}",round(cr[i][1]-cr[i][2],1)] for i in ids],key=lambda r:r[1])
HG=[g for g in H['games'] if g[1]==nxt and not g[6]]
if HG:
    L_=[[y,w,lab(a),sa,lab(b),sb] for y,w,a,sa,b,sb,po in HG];mg=lambda g:abs(g[3]-g[5])
    wih=dict(wk=nxt,items=[['Biggest blowout',max(L_,key=mg)],['Closest game',min(L_,key=mg)],['Best performance',max(L_,key=lambda g:max(g[3],g[5]))],['Worst performance',min(L_,key=lambda g:min(g[3],g[5]))]])
else: wih=dict(wk=nxt,items=[])
curve={i:[] for i in ids}
for x in W:
    s2=collections.defaultdict(list);Wn=np.zeros(T);P=np.zeros(T)
    for w in W:
        if w>x: continue
        for a,sa,b,sb in reg[w]: s2[a].append(sa);s2[b].append(sb);P[ix[a]]+=sa;P[ix[b]]+=sb;Wn[ix[a] if sa>sb else ix[b]]+=1
    allv=np.array([v for i in ids for v in s2[i]]);lg=allv.mean();sdv=max(float(allv.std()),20)
    mu2=np.array([(sum(s2[i])+3*lg)/(len(s2[i])+3) for i in ids]);N=4000;Wx=np.tile(Wn,(N,1));Px=np.tile(P,(N,1))
    for w,a,sa_,b,sb_ in [(w,a,sa,b,sb) for w in W if w>x for a,sa,b,sb in reg[w]]:
        sa=rng.normal(mu2[ix[a]],sdv,N);sb=rng.normal(mu2[ix[b]],sdv,N);Wx[:,ix[a]]+=sa>sb;Wx[:,ix[b]]+=sb>sa;Px[:,ix[a]]+=sa;Px[:,ix[b]]+=sb
    for w,a,b in fut:
        sa=rng.normal(mu2[ix[a]],sdv,N);sb=rng.normal(mu2[ix[b]],sdv,N);Wx[:,ix[a]]+=sa>sb;Wx[:,ix[b]]+=sb>sa;Px[:,ix[a]]+=sa;Px[:,ix[b]]+=sb
    rk2=(-(Wx*100000+Px)).argsort(1).argsort(1)
    for i in ids: curve[i].append(round(float((rk2[:,ix[i]]<6).mean()*100),1))
# ---------------- trades
def trades():
    out=[];tx=D.get('transactions') or []
    for t in tx:
        if t.get('type')!='TRADE_ACCEPT' or t.get('status')!='EXECUTED': continue
        rec=collections.defaultdict(list)
        for it in t.get('items',[]):
            if it.get('type')=='TRADE' and it.get('toTeamId') is not None: rec[it['toTeamId']].append(it['playerId'])
        if len(rec)!=2: continue
        (x,xr),(y,yr)=list(rec.items());wk=t.get('scoringPeriodId') or last
        dt=datetime.datetime.fromtimestamp(t['processDate']/1000,datetime.timezone(datetime.timedelta(hours=-5))).strftime('%a %b %-d') if t.get('processDate') else ''
        out.append((dt,wk,x,xr,y,yr))
    return out
def side(names_or_ids,wk):
    f=(G-wk+1)/G if G else 0;rows=[];tot=0
    for k in names_or_ids:
        q=pl.get(k) if isinstance(k,int) else next((q for q in pl.values() if q['n']==k),None)
        nm_=q['n'] if q else (k if isinstance(k,str) else f'Player {k}')
        rows.append([nm_,q['p'] if q else '?',q['pts'] if q else None,q['avg'] if q else None]);tot+=(q['pts'] if q else 0)*f
    return rows,round(tot,1)
tr=[]
for dt,wk,x,xr,y,yr in trades():
    a,ea=side(xr,wk);b,eb=side(yr,wk);tr.append(dict(d=dt,wk=wk,x=tn[x],y=tn[y],xr=a,yr=b,ex=ea,ey=eb))
if not tr:
    mp=os.path.join(HERE,'trades_manual.json')
    if os.path.exists(mp):
        for m_ in json.load(open(mp)):
            a,ea=side(m_['xr'],m_['wk']);b,eb=side(m_['yr'],m_['wk']);tr.append(dict(d=m_['d'],wk=m_['wk'],x=m_['x'],y=m_['y'],xr=a,yr=b,ex=ea,ey=eb))
tc=[[tn[t['id']],H['trade_counts_2025'].get(tn[t['id']],0),t['transactionCounter'].get('trades',0)] for t in teams_raw]
# 2025 counts keyed by current name
at=[]
for lab_,s_,w_,l_,pf_,t_,f_,b_,p_,o_ in H['at']:
    if o_ in cur_of:
        i=cur_of[o_];s_+=1;w_+=wins[i];l_+=G-wins[i];pf_+=pf[i];p_+=1 if scen[str(i)]['st'] in('clinched','bye') else 0
    at.append([lab(o_),s_,w_,l_,round(pf_),t_,f_,b_,p_])
at.sort(key=lambda r:(-r[5],-r[6],-r[7],-r[2]))
# ---------------- write
data=dict(teams=teams,gp=G,nxt=nxt,mu=mu_next,res=res,lw=last,ravg={k:round(v,1) for k,v in ravg.items()},dp=dp,kp=kp,bd={str(k):v for k,v in board.items()},
 dropped=len(picks)-len(dp),names={str(i):[tn[i],teams_raw[ix[i]]['abbrev']] for i in ids},cx=cx,riv=riv,rb=rb,own=cnt,pm=pm,tr=dict(t=tr,c=tc),nh=nh,
 pace=dict(r=pace,n=len(allpf)),pw=pw,wih=wih,pc=dict(w=W,s={str(i):curve[i] for i in ids}),dl=R['settings'].get('tradeSettings',{}).get('deadlineDate',0),
 sc=SC,at=at,upd=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),**H['static'])
out=os.path.join(HERE,'data.json') if '--out' not in sys.argv else sys.argv[sys.argv.index('--out')+1]
if os.path.exists(out):
    try:
        old=json.load(open(out));o2=dict(old);o2.pop('upd',None);n2=json.loads(json.dumps(data,ensure_ascii=False));n2.pop('upd',None)
        if json.dumps(o2,sort_keys=True,ensure_ascii=False)==json.dumps(n2,sort_keys=True,ensure_ascii=False): print('No changes since last run; leaving data.json as is.');sys.exit(0)
    except (ValueError,OSError): pass
json.dump(data,open(out,'w'),ensure_ascii=False,separators=(',',':'))
print('wrote',out,os.path.getsize(out),'bytes; weeks played',G,'next week',nxt)
