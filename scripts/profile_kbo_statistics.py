"""Describe observed metric coverage without treating old all-zero fields as proven data."""
import argparse,csv,json,re
from collections import defaultdict
from pathlib import Path
from fractions import Fraction
from collect_kbo_records import write_csv

def numeric(s):
 try:return sum((Fraction(x) for x in s.split()),Fraction()) if s and s not in ('-','') else None
 except (ValueError,ZeroDivisionError):return None
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();root=Path(a.root);output=[]
 for kind in ('hitter','pitcher'):
  path=root/f'{kind}_seasons.csv'
  with path.open(encoding='utf-8-sig',newline='') as f:
   reader=csv.DictReader(f);rows=list(reader);columns=reader.fieldnames
  years=defaultdict(list)
  for r in rows:years[(r['season'],r['series_id'])].append(r)
  for (year,series),rs in sorted(years.items()):
   for column in columns:
    if not re.fullmatch(r'[A-Z][A-Z0-9%/() ._-]*|ip_outs',column):continue
    if column in ('POS',):continue
    values=[numeric(r.get(column,'')) for r in rs];nums=[v for v in values if v is not None]
    if not nums:status='missing'
    elif all(v==0 for v in nums):status='all_zero_needs_source_interpretation'
    else:status='observed_nonzero'
    output.append({'record_type':kind,'season':year,'series_id':series,'metric':column,'rows':len(rs),'numeric_rows':len(nums),'missing_rows':len(rs)-len(nums),'zero_rows':sum(v==0 for v in nums),'nonzero_rows':sum(v!=0 for v in nums),'status':status})
 write_csv(root/'metric_coverage.csv',output)
 print(json.dumps({'metric_coverage_rows':len(output)}))
if __name__=='__main__':main()
