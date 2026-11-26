"""Derive transparent career counting totals from collected season CSVs."""
import argparse,csv,json
from collections import defaultdict
from pathlib import Path
from collect_kbo_records import write_csv

COUNTS={
 'hitter':['G','PA','AB','R','H','2B','3B','HR','TB','RBI','SAC','SF','SB','CS','BB','IBB','HBP','SO','GDP','E'],
 'pitcher':['G','W','L','SV','HLD','IP_outs','H','HR','BB','HBP','SO','R','ER','CG','SHO','QS','BSV','TBF','NP','2B','3B','SAC','SF','IBB','WP','BK'],
}
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();root=Path(a.root);summary={}
 for kind in COUNTS:
  path=root/f'{kind}_seasons.csv'
  if not path.exists():continue
  with path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
  groups=defaultdict(list);seen=set()
  for row in rows:
   if row['series_id']!='0':continue
   key=(row['season'],row['player_id'])
   if key in seen:raise RuntimeError('Ambiguous team stints: cannot sum without double-counting')
   seen.add(key);groups[row['player_id']].append(row)
  result=[]
  for pid,rs in sorted(groups.items()):
   rs.sort(key=lambda r:int(r['season']))
   r={'player_id':pid,'player_names':','.join(dict.fromkeys(x.get('선수명','') for x in rs)),'first_season':rs[0]['season'],'last_season':rs[-1]['season'],'season_count':len(rs),'teams':','.join(dict.fromkeys(x.get('팀명','') for x in rs)),'series_id':0,'aggregation':'derived_from_collected_season_counts'}
   incomplete=[]
   for stat in COUNTS[kind]:
    vals=[x.get('ip_outs' if stat=='IP_outs' else stat,'') for x in rs]
    if all(v.isdigit() for v in vals):r[stat]=sum(map(int,vals))
    else:r[stat]='';incomplete.append(stat)
   if kind=='hitter':
    for metric,num,den in [('AVG',r['H'],r['AB']),('SLG',r['TB'],r['AB'])]:
     r[metric]=round(num/den,6) if isinstance(num,int) and isinstance(den,int) and den else ''
    if all(isinstance(r[x],int) for x in ('H','BB','HBP','AB','SF')):
     denominator=r['AB']+r['BB']+r['HBP']+r['SF'];r['OBP']=round((r['H']+r['BB']+r['HBP'])/denominator,6) if denominator else ''
    else:r['OBP']=''
    r['OPS']=round(r['OBP']+r['SLG'],6) if isinstance(r['OBP'],float) and isinstance(r['SLG'],float) else ''
   else:
    ip=r['IP_outs'];r['ERA']=round(27*r['ER']/ip,6) if isinstance(ip,int) and ip and isinstance(r['ER'],int) else ''
    r['WHIP']=round(3*(r['H']+r['BB'])/ip,6) if isinstance(ip,int) and ip and all(isinstance(r[x],int) for x in ('H','BB')) else ''
   r['incomplete_count_columns']=','.join(incomplete);result.append(r)
  write_csv(root/f'{kind}_career_totals.csv',result);summary[kind]={'players':len(result),'season_rows':len(rows)}
 print(json.dumps(summary))
if __name__=='__main__':main()
