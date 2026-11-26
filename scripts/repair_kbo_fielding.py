"""Refetch affected fielding seasons using the site's observed POS_SC sort.

G ties spanning several positions of the same player can repeat across KBO
page boundaries. A successful replacement must recover the complete expected
row count with unique player/team/position keys and agree on all shared stats.
No duplicate is silently removed from a deficient collection.
"""
import argparse,csv,json,shutil
from collections import Counter,defaultdict
from pathlib import Path
from collect_kbo_records import Collector,write_csv

def key(r):return (r['player_id'],r['팀명'],r['POS'])
def stats(r):return {k:v for k,v in r.items() if k not in ('source_page','source_url','순위','season','series_id','record_type','player_id')}
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();root=Path(a.root)
 with (root/'fielding.csv').open(encoding='utf-8-sig',newline='') as f:original=list(csv.DictReader(f))
 groups=defaultdict(list)
 for r in original:groups[int(r['season'])].append(r)
 years=[y for y,rs in groups.items() if len({key(r) for r in rs})!=len(rs)]
 repair=root/'fielding-repair';c=Collector(repair,.7,sort_column='POS_SC');report=[];replacements={}
 for year in sorted(years,reverse=True):
  new,pages=c.season('fielding',year,0);old=groups[year]
  new=[{k:str(v) for k,v in r.items()} for r in new]
  if len(new)!=len(old) or len({key(r) for r in new})!=len(old):raise RuntimeError(f'Year {year}: alternate sort has incomplete or duplicate keys')
  indexed={key(r):r for r in new}
  for r in old:
   if key(r) not in indexed or stats(indexed[key(r)])!=stats(r):raise RuntimeError(f'Year {year}: source value conflict')
  missing=sorted(set(indexed)-{key(r) for r in old});replacements[year]=new
  report.append({'year':year,'source_sort':'POS_SC DESC','rows':len(new),'original_duplicates':len(old)-len({key(r) for r in old}),'recovered_keys':missing,'pages':pages})
  print(json.dumps(report[-1],ensure_ascii=True),flush=True)
 # Preserve all earlier captures as rejected diagnostics. Only publish once all
 # affected years passed. Idempotent: a subsequent run sees no duplicates.
 rejected=root/'rejected-fielding-pagination';rejected.mkdir(exist_ok=True)
 if years:
  shutil.copy2(root/'fielding.csv',rejected/'fielding-original-with-page-boundary-duplicates.csv')
  for year in years:
   for path in list((root/'raw').glob(f'fielding-{year}-s0-p*')):
    shutil.move(str(path),str(rejected/path.name))
   for path in (repair/'raw').glob(f'fielding-{year}-s0-p*'):
    shutil.copy2(path,root/'raw'/path.name)
  result=[]
  for year in sorted(groups,reverse=True):result.extend(replacements.get(year,groups[year]))
  write_csv(root/'fielding.csv',result)
  (root/'fielding-repair-report.json').write_text(json.dumps({'passed':True,'repairs':report},ensure_ascii=False,indent=2),encoding='utf-8')
  (rejected/'REJECTED.md').write_text('Original G-sorted fielding captures repeat rows across page boundaries. Replaced only after POS_SC-sorted complete unique-key coverage and shared stat equality were verified. Never include this folder in the accepted dataset.',encoding='utf-8')
if __name__=='__main__':main()
