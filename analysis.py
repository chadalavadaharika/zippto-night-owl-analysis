"""Run: python analysis.py --data PATH_TO_EXTRACTED_DATA"""
import argparse,json,sqlite3,itertools
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
P=Path(__file__).resolve().parent
L=pd.Timestamp('2026-09-28')
def main(data):
    out=P/'results'; out.mkdir(exist_ok=True)
    raw=pd.read_csv(data/'orders.csv',keep_default_na=False)
    stores=pd.read_csv(data/'stores.csv')
    a=pd.read_csv(data/'experiment_assignment.csv')
    cost=json.loads((data/'cost_sheet.json').read_text())
    rider=pd.read_csv(data/'cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
    audit=[]
    def log(issue,rows,fix): audit.append(dict(issue=issue,rows=int(rows),fix=fix))
    log('Raw rows',len(raw),'Input')
    log('UTC raw rows',raw.created_at.str.endswith('Z').sum(),'Convert to IST')
    log('Duplicate IDs',raw.duplicated('order_id').sum(),'Keep first')
    d=raw.drop_duplicates('order_id').copy()
    log('After deduplication',len(d),'Unique IDs')
    test=d.is_test.astype(str).str.lower().eq('true')
    log('Test rows',test.sum(),'Exclude')
    d=d.loc[~test].copy()
    aliases={'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','mumbai':'Mumbai','bombay':'Mumbai','gurugram':'Gurugram','gurgaon':'Gurugram','hyderabad':'Hyderabad','hyd':'Hyderabad'}
    city=d.city.str.strip().str.lower().map(aliases)
    assert city.notna().all()
    log('City labels changed',d.city.ne(city).sum(),'Normalize aliases')
    d['city']=city
    utc=d.created_at.str.endswith('Z')
    d['placed_at']=pd.to_datetime(d.created_at.str.replace('Z','',regex=False),format='mixed')+pd.to_timedelta(utc.astype(int)*330,unit='m')
    ref=d.loc[d.status.eq('REFUNDED')].copy()
    log('Refund rows',len(ref),'Link negative rows to original ID')
    ref['original']=ref.order_id.str.replace(r'-R$','',regex=True)
    refunds=-ref.groupby('original').gmv.sum()
    log('Cancelled rows',d.status.eq('CANCELLED').sum(),'Exclude')
    d=d.loc[d.status.eq('DELIVERED')].copy()
    d['refund']=d.order_id.map(refunds).fillna(0)
    log('Unmatched refund IDs',len(set(refunds.index)-set(d.order_id)),'Check linkage')
    log('Delivered orders',len(d),'Final population')
    d['hour']=d.placed_at.dt.hour
    d['band']=np.where(d.hour<4,'night','day')
    d['date']=d.placed_at.dt.normalize()
    d['week']=d.date-pd.to_timedelta(d.date.dt.dayofweek,unit='D')
    d['since']=d.placed_at.ge(L).astype(int)
    d['net_gmv']=d.gmv-d.refund
    d['net_revenue']=cost['gross_margin_on_goods']*(d.gmv-d.discount-d.refund)+d.delivery_fee
    d['rider_cost']=d.hour.map(rider)
    d['packaging']=cost['packaging_cost_per_order']
    d['store_cost']=0.
    n=d.loc[d.since.eq(1)&d.band.eq('night')]
    enabled=stores.loc[stores.night_enabled.astype(str).str.lower().eq('true')]
    grid=pd.MultiIndex.from_product([enabled.store_id,pd.date_range(L,d.date.max())],names=['store_id','date']).to_frame(index=False)
    grid=grid.merge(enabled[['store_id','city']],on='store_id')
    counts=n.groupby(['store_id','date']).size().rename('n').reset_index()
    grid=grid.merge(counts,on=['store_id','date'],how='left').fillna({'n':0})
    nc=grid.set_index(['store_id','date']).n.reindex(pd.MultiIndex.from_frame(n[['store_id','date']])).to_numpy()
    assert (nc>0).all()
    fixed=cost['night_store_cost_per_store_per_night_inr']
    idle=grid.loc[grid.n.eq(0)].groupby('city').size()
    extra=(idle*fixed/n.groupby('city').size()).fillna(0)
    d.loc[n.index,'store_cost']=fixed/nc+n.city.map(extra).fillna(0).to_numpy()
    assert np.isclose(d.store_cost.sum(),len(grid)*fixed)
    d['margin']=d.net_revenue-d.rider_cost-d.packaging-d.store_cost
    d['ontime']=(pd.to_numeric(d.delivered_minutes)<=pd.to_numeric(d.promised_minutes)).astype(int)
    d=d.merge(a[['customer_id','experiment_group']],on='customer_id',how='left',validate='many_to_one')
    d.experiment_group=d.experiment_group.fillna('unassigned')
    local=P/'.local'; local.mkdir(exist_ok=True)
    con=sqlite3.connect(local/'analysis.sqlite')
    s=d.copy()
    for k in ['placed_at','date','week']: s[k]=s[k].astype(str)
    s.to_sql('orders',con,if_exists='replace',index=False)
    a.to_sql('assignments',con,if_exists='replace',index=False)
    pd.DataFrame(audit).to_sql('quality',con,if_exists='replace',index=False)
    qs=json.loads((P/'queries.json').read_text())
    ans=[dict(**q,answer=json.loads(pd.read_sql_query(q['sql'],con).to_json(orient='records'))) for q in qs]
    (out/'answers.json').write_text(json.dumps(ans,indent=2))
    (out/'quality.json').write_text(json.dumps(audit,indent=2))
    grid.to_csv(out/'store_nights.csv',index=False)
    post=d.loc[d.since.eq(1)].copy()
    economics=post.groupby(['city','hour','band']).agg(orders=('gmv','size'),gmv=('gmv','sum'),net_revenue=('net_revenue','sum'),rider_cost=('rider_cost','sum'),packaging=('packaging','sum'),store_cost=('store_cost','sum'),margin=('margin','sum')).reset_index()
    economics['margin_per_order']=economics.margin/economics.orders
    economics.to_csv(out/'unit_economics.csv',index=False)
    post.groupby(['city','band']).agg(orders=('gmv','size'),net_revenue=('net_revenue','sum'),rider_cost=('rider_cost','sum'),packaging=('packaging','sum'),store_cost=('store_cost','sum'),margin=('margin','sum')).assign(margin_per_order=lambda x:x.margin/x.orders).reset_index().to_csv(out/'city_band_economics.csv',index=False)
    # Descriptive comparison among customers with at least one delivered order.
    behavior=post.groupby('customer_id').agg(night_orders=('band',lambda s:int(s.eq('night').sum())),day_orders=('band',lambda s:int(s.eq('day').sum())))
    behavior['night_user']=behavior.night_orders.gt(0)
    behavior.groupby('night_user').agg(customers=('day_orders','size'),day_orders=('day_orders','sum'),day_orders_per_customer=('day_orders','mean')).reset_index().to_csv(out/'bonus_day_behavior.csv',index=False)
    demand=post.loc[post.band.eq('night')].groupby('week').size().sort_index()
    baseline=float(demand.tail(4).mean())
    future=pd.date_range(demand.index.max()+pd.Timedelta(days=7),periods=4,freq='7D')
    pd.DataFrame({'week':future,'forecast_night_orders':baseline,'method':'last_4_week_mean'}).to_csv(out/'bonus_forecast.csv',index=False)
    p=post.copy(); p['week']=p.week.astype(str); p['hour']=p.hour.astype(str)
    dims=['city','hour','band','week','experiment_group']; cubes=[]
    for mask in itertools.product([False,True],repeat=len(dims)):
        keys=[k for k,on in zip(dims,mask) if on] or ['_all']
        t=p.assign(_all='All')
        sums=t.groupby(keys).agg(orders=('gmv','size'),gmv=('gmv','sum'),net_gmv=('net_gmv','sum'),margin=('margin','sum'),ontime=('ontime','sum')).reset_index()
        u=t.groupby(keys+['customer_id']).size().rename('n').reset_index()
        u['repeat']=u.n.ge(2).astype(int)
        rep=u.groupby(keys).agg(customers=('n','size'),repeat_customers=('repeat','sum')).reset_index()
        sums=sums.merge(rep,on=keys)
        for k in dims:
            if k not in keys: sums[k]='All'
        cubes.append(sums[dims+['orders','gmv','net_gmv','margin','ontime','customers','repeat_customers']])
    pd.concat(cubes).to_csv(P/'dashboard_cube.csv.gz',index=False,compression='gzip')
    night=post.loc[post.band.eq('night')]
    def agg(t): return t.groupby('customer_id').agg(n=('order_id','size'),gmv=('gmv','sum'),margin=('margin','sum'))
    u=a[['customer_id','experiment_group']].merge(agg(night),on='customer_id',how='left').fillna({'n':0,'gmv':0,'margin':0})
    u['night_conversion']=u.n.gt(0).astype(int)
    u['any_order']=u.customer_id.isin(post.customer_id).astype(int)
    names=['any_order_conversion','night_conversion','night_orders_per_user','night_aov','night_margin_per_user','night_margin_per_order']
    cols=['any_order','night_conversion','n','gmv','margin']
    av=u.loc[u.experiment_group.eq('free_delivery'),cols].to_numpy(float)
    bv=u.loc[u.experiment_group.eq('control'),cols].to_numpy(float)
    def met(x):
        v=x.sum(axis=0); N=len(x)
        return np.array([v[0]/N,v[1]/N,v[2]/N,v[3]/v[2],v[4]/N,v[4]/v[2]])
    rng=np.random.default_rng(42)
    boot=np.array([met(av[rng.integers(len(av),size=len(av))])-met(bv[rng.integers(len(bv),size=len(bv))]) for _ in range(1000)])
    effects={}
    for i,k in enumerate(names):
        x,y=met(av)[i],met(bv)[i]
        effects[k]=dict(free=float(x),control=float(y),difference=float(x-y),ci95=np.quantile(boot[:,i],[.025,.975]).tolist(),bootstrap_p_approx=float(min(1,2*min((boot[:,i]<=0).mean(),(boot[:,i]>=0).mean()))))
    weekly=night.groupby(['week','experiment_group']).size().rename('night_orders').reset_index()
    weekly['assigned']=weekly.experiment_group.map(a.experiment_group.value_counts())
    weekly['orders_per_assigned']=weekly.night_orders/weekly.assigned
    weekly.to_csv(out/'weekly_experiment.csv',index=False)
    pre=d.loc[d.since.eq(0)].groupby('customer_id').size()
    bal=a.assign(pre_orders=a.customer_id.map(pre).fillna(0)).merge(pd.read_csv(data/'customers.csv')[['customer_id','city']],on='customer_id')
    ct=pd.crosstab(bal.city,bal.experiment_group)
    exp=dict(assigned=a.experiment_group.value_counts().to_dict(),srm_p=float(stats.chisquare(a.experiment_group.value_counts()).pvalue),city_balance_p=float(stats.chi2_contingency(ct).pvalue),pre_orders_mean=bal.groupby('experiment_group').pre_orders.mean().to_dict(),pre_orders_welch_p=float(stats.ttest_ind(bal.loc[bal.experiment_group.eq('free_delivery'),'pre_orders'],bal.loc[bal.experiment_group.eq('control'),'pre_orders'],equal_var=False).pvalue),effects=effects,bootstrap_replicates=1000)
    def wc(w): return a.customer_id.map(night.loc[night.week.eq(w)].groupby('customer_id').size()).fillna(0).to_numpy()
    last=night.week.max(); change=wc(last)-wc(L)
    x=change[a.experiment_group.eq('free_delivery').to_numpy()]; y=change[a.experiment_group.eq('control').to_numpy()]
    diff=x.mean()-y.mean(); se=np.sqrt(x.var(ddof=1)/len(x)+y.var(ddof=1)/len(y))
    exp['novelty']=dict(first_week=str(L.date()),last_week=str(last.date()),change_in_treatment_effect=float(diff),ci95=[float(diff-1.96*se),float(diff+1.96*se)],welch_p=float(stats.ttest_ind(x,y,equal_var=False).pvalue))
    (out/'experiment.json').write_text(json.dumps(exp,indent=2))
    con.close()
    print('Analysis complete')
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--data',type=Path,required=True)
    main(p.parse_args().data)
