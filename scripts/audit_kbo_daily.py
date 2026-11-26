"""Independently reconcile saved appearance CSVs against merged season CSVs."""
import argparse,csv,json
from collections import Counter,defaultdict
from datetime import date
from fractions import Fraction
from pathlib import Path

def load(path):
 with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--reference');a=p.parse_args();root=Path(a.root)
 checks=[];issues=[];ids=set();counts={}
 for kind in ('hitter','pitcher'):
  seasons=[r for r in load(root/f'{kind}_seasons.csv') if r['season']=='2026' and r['series_id']=='0']
  expected={r['player_id']:r for r in seasons}
  if len(expected)!=len(seasons):raise RuntimeError('Ambiguous annual player IDs')
  daily=load(root/f'{kind}_games_2026.csv');groups=defaultdict(list);seen=set()
  for row in daily:
   if row['season']!='2026' or row['series_id']!='0' or date.fromisoformat(row['game_date']).year!=2026:issues.append({'kind':kind,'issue':'unexpected_year_or_series'})
   key=(row['player_id'],row['game_date'],row['same_date_sequence'])
   if key in seen:issues.append({'kind':kind,'issue':'duplicate_appearance_key','key':key})
   seen.add(key);groups[row['player_id']].append(row);ids.add(row['player_id'])
  if set(groups)!=set(expected):issues.append({'kind':kind,'issue':'player_inventory_mismatch'})
  metrics=('PA','AB','R','H','2B','3B','HR','RBI','SB','CS','BB','HBP','SO','GDP') if kind=='hitter' else ('TBF','H','HR','BB','HBP','SO','R','ER')
  for pid,rs in groups.items():
   e=expected[pid];mismatch={}
   if len(rs)!=int(e['G']):mismatch['G']=[len(rs),e['G']]
   for metric in metrics:
    actual=sum(int(r[metric]) if r[metric] not in ('','-') else 0 for r in rs)
    if actual!=int(e[metric]):mismatch[metric]=[actual,e[metric]]
   if kind=='pitcher':
    expected_outs=sum((Fraction(x) for x in e['IP'].split()),Fraction())*3
    if sum(int(r['innings_outs']) for r in rs)!=expected_outs:mismatch['IP']='outs mismatch'
   check={'kind':kind,'player_id':pid,'G':len(rs),'counting_metrics_checked':len(metrics),'passed':not mismatch}
   checks.append(check)
   if mismatch:issues.append({**check,'mismatches':mismatch})
  counts[kind]={'players':len(groups),'appearance_rows':len(daily)}
 reference_checks=0
 if a.reference:
  ref=Path(a.reference)/'hitter-career-62404-regular-post.parsed.json'
  source=json.loads(ref.read_text(encoding='utf-8'));headers=source['tables'][0]['rows'][0]
  expected={r[0]:dict(zip(headers,r)) for r in source['tables'][0]['rows'][1:] if r and len(r[0])==4 and r[0].isdigit()}
  actual={r['season']:r for r in load(root/'hitter_seasons.csv') if r['player_id']=='62404'}
  if set(expected)!=set(actual):issues.append({'issue':'independent_career_years_mismatch'})
  for year,row in expected.items():
   for metric in ('G','PA','AB','R','H','2B','3B','HR','TB','RBI','SB','CS','BB','HBP','SO','GDP','E'):
    reference_checks+=1
    if row[metric]!=actual[year][metric]:issues.append({'issue':'independent_career_value_mismatch','year':year,'metric':metric,'reference':row[metric],'annual':actual[year][metric]})
 report={'passed':not issues,'counts':counts,'unique_players_2026':len(ids),'role_player_checks':len(checks),'independent_career_value_checks':reference_checks,'issues':issues,'checks':checks,'notes':['Only 2026 regular-season appearance logs. Game IDs are unavailable in the source and not asserted.','Rate statistics are not summed. Pitching innings are checked as outs.']}
 (root/'daily-independent-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in report.items() if k not in ('checks','notes')}))
 if issues:raise SystemExit(1)
if __name__=='__main__':main()
