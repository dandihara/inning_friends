"""Independent cache/CSV coverage audit, with verified Windows newline repair."""
import argparse,csv,hashlib,json,re
from collections import Counter,defaultdict
from pathlib import Path
from collect_kbo_records import CATEGORIES,form,tables,write_csv

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();root=Path(a.root)
 issues=[];tasks=[];sources=[];restored=0;rawgroups=defaultdict(list);exported_groups=set()
 for meta in sorted((root/'raw').glob('*.json')):
  m=json.loads(meta.read_text(encoding='utf-8'));path=meta.with_suffix('.html')
  if not path.exists():continue
  b=path.read_bytes();digest=hashlib.sha256(b).hexdigest()
  if digest!=m['sha256']:
   # Original writer used text mode on Windows. Restore only when the exact
   # captured response-text checksum proves the transformation reversible.
   fixed=b.replace(b'\r\r\n',b'\r\n')
   if hashlib.sha256(fixed).hexdigest()==m['sha256']:
    path.write_bytes(fixed);b=fixed;digest=m['sha256'];restored+=1
   else:issues.append({'file':path.name,'issue':'checksum_mismatch'})
  sources.append({'file':'raw/'+path.name,'sha256':digest,'bytes':len(b),'url':m['url'],'retrieved_at':m.get('retrieved_at','')})
  match=re.fullmatch(r'(.+)-(\d{4})-s(\d+)-p(\d+)\.html',path.name)
  if match:rawgroups[(match[1],int(match[2]),int(match[3]))].append(path)
 for category in CATEGORIES:
  path=root/f'{category}.csv'
  if not path.exists():continue
  with path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
  grouped=defaultdict(list)
  for row in rows:grouped[(int(row['season']),int(row['series_id']))].append(row)
  for (year,series),rs in sorted(grouped.items()):
   exported_groups.add((category,year,series))
   pages=sorted({int(r['source_page']) for r in rs});rawrows=[]
   if pages!=list(range(1,max(pages)+1)):issues.append({'category':category,'year':year,'issue':'noncontiguous_pages'})
   last=None
   for page in pages:
    raw=root/'raw'/f'{category}-{year}-s{series}-p{page:03d}.html'
    if not raw.exists():issues.append({'file':raw.name,'issue':'raw_missing'});continue
    s=raw.read_text(encoding='utf-8');last=s
    for h,rr in tables(s):
     if '선수명' in h:
      for values,pid in rr:
       if pid:rawrows.append((pid,dict(zip(h,values))))
    d=form(s)
    for k,v in d.items():
     if '$ddlSeason$' in k and v!=str(year):issues.append({'file':raw.name,'issue':'year_mismatch'})
     if '$ddlSeries$' in k and v!=str(series):issues.append({'file':raw.name,'issue':'series_mismatch'})
   if len(rawrows)!=len(rs):issues.append({'category':category,'year':year,'issue':'csv_raw_count_mismatch'})
   for source_row,(pid,values) in zip(rs,rawrows):
    if source_row['player_id']!=pid or any(source_row.get(k)!=v for k,v in values.items()):issues.append({'category':category,'year':year,'issue':'csv_raw_value_mismatch','player_id':pid})
   keys=[(r['player_id'],r.get('팀명',''),r.get('POS','') if category=='fielding' else '') for r in rs]
   dup=sum(v-1 for v in Counter(keys).values() if v>1)
   if dup:issues.append({'category':category,'year':year,'issue':'duplicate_natural_key','count':dup})
   final_links=re.findall(r'<a\b([^>]*)>(.*?)</a>',last or '',re.S|re.I)
   if any('ucPager_btnNext' in aa for aa,bb in final_links):issues.append({'category':category,'year':year,'issue':'last_page_has_next'})
   tasks.append({'category':category,'year':year,'series':series,'rows':len(rs),'pages':len(pages),'distinct_players':len({r['player_id'] for r in rs})})
 for key,paths in sorted(rawgroups.items()):
  if key in exported_groups:continue
  count=sum(sum(bool(pid) for vals,pid in rr) for path in paths for h,rr in tables(path.read_text(encoding='utf-8')) if '선수명' in h)
  if count:issues.append({'category':key[0],'year':key[1],'series':key[2],'issue':'raw_rows_not_exported','rows':count})
  elif len(paths)==1:tasks.append({'category':key[0],'year':key[1],'series':key[2],'rows':0,'pages':1,'distinct_players':0})
  else:issues.append({'category':key[0],'year':key[1],'series':key[2],'issue':'unexpected_empty_pagination'})
 series_values=sorted({t['series'] for t in tasks})
 request_errors_path=root/'request-errors.json'
 failed_requests=json.loads(request_errors_path.read_text(encoding='utf-8')) if request_errors_path.exists() else []
 report={'source':'KBO official first-team public records','scope':'Collected season record categories; appearance logs, if any, are separate','requested_years':[1982,2026],'series':','.join(map(str,series_values)),'complete_tasks':tasks,'source_files':sources,'issues':issues,'passed':not issues,'verified_newline_restorations':restored,'limitations':['Regular-season data are separate from postseason.','Fielding and running source selectors begin in 2001.','Modern Basic1/2 requests for postseason return regular-season rows; only verified BasicOld postseason rows are accepted.','Hitting Basic2 historical request for 2025 returned site error; BasicOld supplies historical counting statistics.','Individual Daily pages do not expose verified game IDs. Historical daily logs before 2026 are not included.']}
 report['failed_requests']=failed_requests
 (root/'collection-manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 write_csv(root/'source_files.csv',sources)
 print(json.dumps({'tasks':len(tasks),'source_files':len(sources),'issues':len(issues),'restored':restored,'counts':dict(Counter({c:sum(t['rows'] for t in tasks if t['category']==c) for c in CATEGORIES}))}))
 if issues:raise SystemExit(1)
if __name__=='__main__':main()
