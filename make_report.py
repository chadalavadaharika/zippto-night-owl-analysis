"""Create searchable report and CFO memo from analysis results."""
from pathlib import Path
import json,sqlite3,textwrap
import pandas as pd
P=Path(__file__).resolve().parent
R=P/'results'
def ascii_text(s):
    return str(s).replace('₹','INR ').replace('–','-').replace('’',"'").encode('ascii','replace').decode()
def esc(s): return ascii_text(s).replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
class PDF:
    def __init__(self,title): self.title=title; self.pages=[]; self.ops=[]; self.y=785
    def page(self):
        if self.ops: self.pages.append(self.ops)
        self.ops=[]; self.y=785
    def line(self,s,size=10,font='F1'):
        if self.y<55: self.page()
        self.ops.append(f'BT /{font} {size} Tf 0.12 0.2 0.25 rg 1 0 0 1 44 {self.y} Tm ({esc(s)}) Tj ET')
        self.y-=14
    def heading(self,s):
        if self.y<100: self.page()
        self.line(s,15,'F2'); self.y-=8
    def para(self,s,mono=False):
        for l in textwrap.wrap(ascii_text(s),96 if mono else 86,break_long_words=True,break_on_hyphens=False):
            self.line(l,8 if mono else 10,'F3' if mono else 'F1')
        self.y-=7
    def save(self,path):
        pages=self.pages+([self.ops] if self.ops else [])
        objs=[b'<< /Type /Catalog /Pages 2 0 R >>',b'',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>']
        ids=[]
        for i,ops in enumerate(pages):
            n=len(objs)+1; ids.append(n)
            foot=f'BT /F1 8 Tf 1 0 0 1 44 25 Tm ({esc(self.title)} | {i+1}) Tj ET'
            stream='\n'.join(ops+[foot]).encode()
            objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 6 0 R >> >> /Contents {n+1} 0 R >>'.encode())
            objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream')
        objs[1]=f'<< /Type /Pages /Count {len(ids)} /Kids [{" ".join(str(i)+" 0 R" for i in ids)}] >>'.encode()
        buf=bytearray(b'%PDF-1.4\n'); offsets=[0]
        for i,o in enumerate(objs,1):
            offsets.append(len(buf)); buf.extend(f'{i} 0 obj\n'.encode()+o+b'\nendobj\n')
        start=len(buf); buf.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
        for off in offsets[1:]: buf.extend(f'{off:010d} 00000 n \n'.encode())
        buf.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF'.encode())
        path.write_bytes(buf)
ans=json.loads((R/'answers.json').read_text())
quality=json.loads((R/'quality.json').read_text())
exp=json.loads((R/'experiment.json').read_text())
c=sqlite3.connect(P/'.local/analysis.sqlite')
def sql(q): return pd.read_sql_query(q,c)
econ=sql("SELECT band,COUNT(*) n,SUM(net_revenue) revenue,SUM(rider_cost) rider,SUM(packaging) packaging,SUM(store_cost) store,SUM(margin) margin FROM orders WHERE since=1 GROUP BY band").set_index('band')
city=sql("SELECT city,AVG(margin) margin FROM orders WHERE since=1 AND band='night' GROUP BY city ORDER BY margin")
n=econ.loc['night']; d=econ.loc['day']; e=exp['effects']
memo=[
'Decision: Pause broad free night delivery. Test targeted fees, minimum baskets and store schedules in a limited pilot.',
f"1. Night contribution is INR {n.margin/n.n:.2f} per order versus INR {d.margin/d.n:.2f} by day. Total night contribution is INR {n.margin:,.0f}.",
f"2. Free delivery lifts night frequency by {ans[11]['answer'][0]['lift_pct']:.1f}%, while reducing margin per assigned user by INR {-e['night_margin_per_user']['difference']:.2f}.",
f"3. {city.iloc[0].city} is weakest at INR {city.iloc[0].margin:.2f} per night order. Weekly frequency lift fades toward zero by week 8.",
'Risks: Fixed costs may be avoidable only at store level. Daytime substitution and longer-term retention could change the decision. Test total-user margin and retention in a longer holdout.'
]
m=PDF('CFO memo'); m.heading('CFO memo | Zippto Night Owl')
for p in memo: m.para(p)
m.save(P/'CFO-memo.pdf')
pdf=PDF('Zippto Night Owl'); pdf.heading('Zippto Night Owl | Decision report')
for p in memo: pdf.para(p)
pdf.page(); pdf.heading('Data quality')
for q in quality: pdf.para(f"{q['issue']}: {q['rows']:,}. {q['fix']}.")
pdf.page(); pdf.heading('Unit economics')
for p in [
'Night is 00:00 to 04:00 exclusive IST. Launch is 28 September 2026. Refunds are attributed to original orders.',
'Net revenue = 22% x (GMV - discount - refund) + delivery fee. Contribution subtracts hourly rider cost, packaging and night store cost.',
'Each enabled store costs INR 2,300 per night. Allocate occupied store-night cost to its orders and idle costs across the city night orders.',
f"Night: {int(n.n):,} orders. Net revenue INR {n.revenue:,.0f}; rider INR {n.rider:,.0f}; packaging INR {n.packaging:,.0f}; store INR {n.store:,.0f}; margin INR {n.margin:,.0f}.",
'City night margin per order: '+', '.join(f'{r.city} INR {r.margin:.2f}' for r in city.itertuples()),
'Hourly city detail is in results/unit_economics.csv.'
]: pdf.para(p)
pdf.page(); pdf.heading('Experiment | Intention to treat')
pdf.para(f"Assigned: {exp['assigned']}. Sample-ratio p={exp['srm_p']:.3f}; city balance p={exp['city_balance_p']:.3f}; pre-period orders p={exp['pre_orders_welch_p']:.3f}.")
pdf.para('Include all assigned users, including zero-order users. Confidence intervals use 1,000 user bootstrap resamples within each arm. Ratio metrics use arm totals.')
for k,v in e.items():
    pdf.para(f"{k}: free {v['free']:.3f}, control {v['control']:.3f}, difference {v['difference']:.3f}, 95% CI {v['ci95'][0]:.3f} to {v['ci95'][1]:.3f}, approximate bootstrap p {v['bootstrap_p_approx']:.3f}.")
nov=exp['novelty']
pdf.para(f"Week 8 minus week 1 treatment effect: {nov['change_in_treatment_effect']:.4f} orders/user, 95% CI {nov['ci95'][0]:.4f} to {nov['ci95'][1]:.4f}. Exploratory Welch p={nov['welch_p']:.3g}.")
pdf.page(); pdf.heading('Answer table | Questions, results and SQL')
def celltext(s,x,y,size,font='F1'):
    pdf.ops.append(f'BT /{font} {size} Tf 0.12 0.2 0.25 rg 1 0 0 1 {x} {y} Tm ({esc(s)}) Tj ET')
def table_header():
    pdf.ops.append(f'0.87 0.93 0.93 rg 44 {pdf.y-17} 507 20 re f')
    for label,x in [('Q',48),('Answer',74),('SQL query',241)]:
        celltext(label,x,pdf.y-10,9,'F2')
    pdf.y-=20
table_header()
for a in ans:
    answer=a['question']+'\n'+json.dumps(a['answer'],ensure_ascii=False)
    left=[]
    for paragraph in answer.splitlines():
        left.extend(textwrap.wrap(ascii_text(paragraph),26,break_long_words=True))
    right=textwrap.wrap(ascii_text(a['sql']),68,break_long_words=True,break_on_hyphens=False)
    height=12+10*max(len(left),len(right))
    if pdf.y-height<55:
        pdf.page(); pdf.heading('Answer table | Continued'); table_header()
    top=pdf.y
    pdf.ops.append(f'0.65 0.72 0.74 RG 0.5 w 44 {top-height} 507 {height} re S')
    for x in [70,237]: pdf.ops.append(f'{x} {top-height} m {x} {top} l S')
    celltext(str(a['number']),48,top-12,8,'F2')
    for i,line in enumerate(left): celltext(line,74,top-12-10*i,8)
    for i,line in enumerate(right): celltext(line,241,top-12-10*i,7.5,'F3')
    pdf.y-=height
pdf.page(); pdf.heading('AI judgment and limitations')
for p in [
'AI helped draft cleaning, SQL and dashboard code. Checks include row reconciliation, refund linkage, fixed cost reconciliation and assignment balance.',
'An early implementation assumed delivered_minutes was numeric. Mixed strings caused a comparison error. Explicit numeric conversion corrected it.',
'Refunds reverse goods margin at 22%. Delivery fee reversals and refund handling costs are not specified. Margin intervals condition on fixed-cost allocation and omit shared-store interference.',
'Randomisation checks cannot prove absence of bias. Eight weeks may not capture longer-term retention. Repeat rates have unequal observation time.'
]: pdf.para(p)
pdf.page(); pdf.heading('Bonus | Daytime behaviour and forecast')
behavior=pd.read_csv(R/'bonus_day_behavior.csv').set_index('night_user')
forecast=pd.read_csv(R/'bonus_forecast.csv')
pdf.para(f"Among customers with any delivered order since launch, night users averaged {behavior.loc[True,'day_orders_per_customer']:.2f} day orders per customer, versus {behavior.loc[False,'day_orders_per_customer']:.2f} for day-only users.")
pdf.para('This comparison is descriptive. Customers choose whether to order at night and may differ in overall activity. It does not establish that night delivery caused more day orders.')
pdf.para('Four-week night demand forecast uses the mean of the last four observed weeks as a flat baseline. It ignores seasonality, promotions and policy changes. No calibrated prediction interval is available.')
for r in forecast.itertuples():
    pdf.para(f"Week starting {r.week}: {r.forecast_night_orders:,.0f} night orders.")
pdf.para('City and hour contribution per order are in results/unit_economics.csv. City and time-band totals are in results/city_band_economics.csv.')
pdf.save(P/'report.pdf')
c.close()
