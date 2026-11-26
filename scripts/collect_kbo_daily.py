"""Collect whole-league player appearance logs for an explicit season."""
import argparse,csv,json,re
from collections import Counter
from datetime import date
from fractions import Fraction
from collect_kbo_records import Collector,BASE,form,tables,write_csv

def outs(s):
 value=sum((Fraction(x) for x in s.split()),Fraction())*3
 if value.denominator!=1:raise ValueError('Invalid innings')
 return int(value)
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',default='services/ai/artifacts/kbo-full/2026-11-26');p.add_argument('--year',type=int,default=2026);p.add_argument('--delay',type=float,default=.5)
 a=p.parse_args();c=Collector(a.root,a.delay);report={'year':a.year,'series':0,'completed':[],'mismatches':[],'failures':[]}
 for kind,category,detail in [('hitter','hitting_basic1','HitterDetail'),('pitcher','pitching_basic1','PitcherDetail')]:
  # Read the already validated ranking pages; primary CSV can be in progress.
  player_rows={}
  for path in sorted(c.raw.glob(f'{category}-{a.year}-s0-p*.html')):
   for h,rs in tables(path.read_text(encoding='utf-8')):
    for vals,pid in rs:
     if pid:player_rows[pid]=dict(zip(h,vals))
  if not player_rows:raise RuntimeError('Need completed season inventory first')
  allrows=[]
  for n,(pid,season) in enumerate(player_rows.items(),1):
   url=f'{BASE}/Record/Player/{detail}/Daily.aspx?playerId={pid}'
   path=c.raw/f'daily-{kind}-{pid}-{a.year}-s0.html'
   if path.exists():s=path.read_text(encoding='utf-8')
   else:
    s=c.fetch(url);d=form(s)
    for k in d:
     if k.endswith('$ddlYear'):d[k]=str(a.year)
     if k.endswith('$ddlSeries'):d[k]='0'
    s=c.fetch(url,d)
    actual=form(s)
    if not any(k.endswith('$ddlYear') and v==str(a.year) for k,v in actual.items()):raise RuntimeError('Daily year mismatch')
    if not any(k.endswith('$ddlSeries') and v=='0' for k,v in actual.items()):raise RuntimeError('Daily series mismatch')
    c.save(path,s,{'url':url,'method':'POST','year':a.year,'series':0,'player_id':pid,'record_type':kind})
   rows=[];sequence=Counter()
   for ti,(headers,rs) in enumerate(tables(s),1):
    for ri,(vals,_) in enumerate(rs,1):
     if not vals or not re.fullmatch(r'\d{2}\.\d{2}',vals[0]):continue
     if len(vals)!=len(headers):raise RuntimeError('Daily column mismatch')
     when=f'{a.year}-'+vals[0].replace('.','-');date.fromisoformat(when);sequence[when]+=1
     r={'season':a.year,'series_id':0,'record_type':kind+'_game','player_id':pid,'player_name':season.get('선수명',''),'season_team':season.get('팀명',''),'game_date':when,'same_date_sequence':sequence[when],'game_id':'','game_id_verified':False}
     r['source_display_date']=vals[0];r['source_month_label']=headers[0]
     r.update(dict(zip(headers[1:],vals[1:])))
     if kind=='pitcher':r['innings_outs']=outs(r['IP'])
     r.update(source_url=url,source_table=ti,source_row=ri);rows.append(r)
   expected=int(season['G']);checks={'player_id':pid,'kind':kind,'rows':len(rows),'expected_G':expected,'games_match':len(rows)==expected}
   # Counting stats reconcile independently against annual ranking totals.
   sums={}
   for k in ('PA','AB','R','H','2B','3B','HR','RBI','SB','CS','BB','HBP','SO','GDP') if kind=='hitter' else ('TBF','H','HR','BB','HBP','SO','R','ER'):
    if k in season and rows and k in rows[0]:
     total=sum(int(r[k]) if r[k] not in ('-','') else 0 for r in rows)
     if total!=int(season[k]):sums[k]={'games':total,'season':season[k]}
   if kind=='pitcher' and sum(r['innings_outs'] for r in rows)!=outs(season['IP']):sums['IP']='outs mismatch'
   if not checks['games_match'] or sums:report['mismatches'].append({**checks,'sums':sums})
   report['completed'].append(checks);allrows.extend(rows)
   if n%10==0 or n==len(player_rows):
    write_csv(c.root/f'{kind}_games_{a.year}.csv',allrows)
    (c.root/f'daily-quality-{a.year}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'kind':kind,'players':n,'total_players':len(player_rows),'rows':len(allrows),'mismatches':len(report['mismatches']),'requests':c.requests}),flush=True)
if __name__=='__main__':main()
