"""Resumable collection of public KBO first-team season tables.

Uses only the website's ordinary ASP.NET forms. Raw responses and CSV are
local artifacts, never repository fixtures. A successful page is cached.
"""
from __future__ import annotations
import argparse, csv, hashlib, html, http.cookiejar, json, re, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPCookieProcessor

PREFIX = 'ctl00$ctl00$ctl00$cphContents$cphContents$cphContents$'
BASE = 'https://www.koreabaseball.com'
CATEGORIES = {
 'hitting_basic1': '/Record/Player/HitterBasic/Basic1.aspx',
 'hitting_basic2': '/Record/Player/HitterBasic/Basic2.aspx',
 'hitting_legacy': '/Record/Player/HitterBasic/BasicOld.aspx',
 'pitching_basic1': '/Record/Player/PitcherBasic/Basic1.aspx',
 'pitching_basic2': '/Record/Player/PitcherBasic/Basic2.aspx',
 'pitching_legacy': '/Record/Player/PitcherBasic/BasicOld.aspx',
 'fielding': '/Record/Player/Defense/Basic.aspx',
 'running': '/Record/Player/Runner/Basic.aspx',
}
DEFAULT_CATEGORIES = ('hitting_basic1','hitting_legacy','pitching_basic1','pitching_basic2','fielding','running')
def attrs(s):
 return {k.lower():html.unescape(v) for k,q,v in re.findall(r'([\w:$-]+)\s*=\s*([\"\x27])(.*?)\2',s,re.S)}
def clean(s):
 return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]*>',' ',s))).strip()
def form(s):
 d={}
 for a in re.findall(r'<input\b([^>]*)>',s,re.I|re.S):
  a=attrs(a)
  if a.get('type','').lower()=='hidden' and 'name' in a:d[a['name']]=a.get('value','')
 for a,b in re.findall(r'<select\b([^>]*)>(.*?)</select>',s,re.S|re.I):
  a=attrs(a); options=re.findall(r'<option\b([^>]*)>',b,re.S|re.I)
  chosen=next((o for o in options if re.search(r'\bselected\b',o)),options[0] if options else '')
  d[a['name']]=attrs(chosen).get('value','')
 return d
def tables(s):
 out=[]
 for t in re.findall(r'<table\b.*?</table>',s,re.S|re.I):
  headers=[]; rows=[]
  for tr in re.findall(r'<tr\b.*?</tr>',t,re.S|re.I):
   th=re.findall(r'<th\b[^>]*>(.*?)</th>',tr,re.S|re.I)
   if th and len(th)>len(headers): headers=[clean(x) for x in th]
   td=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S|re.I)
   if td:
    ids=re.findall(r'playerId=(\d+)',tr,re.I)
    rows.append(([clean(x) for x in td],ids[0] if ids else ''))
  if headers:out.append((headers,rows))
 return out
def write_csv(path, rows):
 path.parent.mkdir(parents=True,exist_ok=True)
 keys=list(dict.fromkeys(k for r in rows for k in r))
 tmp=path.with_suffix('.csv.tmp')
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 tmp.replace(path)

class Collector:
 def __init__(self, root, delay=0.7, sort_column=None):
  self.root=Path(root);self.raw=self.root/'raw';self.raw.mkdir(parents=True,exist_ok=True)
  self.delay=delay; self.last=0;self.sort_column=sort_column
  self.opener=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
  self.requests=0;self.live_form=None
 def fetch(self,url,fields=None):
  time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
  data=urlencode(fields).encode() if fields is not None else None
  try:
   with self.opener.open(Request(url,data=data,headers={'User-Agent':'Inningmate-Records-Collection/1.0','Content-Type':'application/x-www-form-urlencoded'}),timeout=45) as r:
    b=r.read()
  finally:self.last=time.monotonic();self.requests+=1
  s=b.decode('utf-8-sig')
  if 'class="errorbox"' in s or '__VIEWSTATE' not in s:raise RuntimeError('KBO returned an error/unsupported page; response not accepted')
  return s
 def save(self,p,s,metadata):
  p.write_bytes(s.encode('utf-8'))
  metadata.update(sha256=hashlib.sha256(s.encode()).hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat())
  p.with_suffix('.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
 def page(self,category,year,series,page,previous=None):
  if series!=0 and category in ('hitting_basic1','hitting_basic2','pitching_basic1','pitching_basic2'):
   raise RuntimeError('Modern Basic1/2 returns regular-season rows for postseason: use verified legacy pages')
  p=self.raw/f'{category}-{year}-s{series}-p{page:03d}.html'
  if p.exists():return p.read_text(encoding='utf-8')
  url=BASE+CATEGORIES[category]
  sort_column=self.sort_column or ('POS_SC' if category=='fielding' else 'GAME_CN')
  s=previous if self.live_form==(url,previous) else self.fetch(url)
  d=form(s)
  for k in d:
   if '$ddlSeason$' in k:d[k]=str(year)
   if '$ddlSeries$' in k:d[k]=str(series)
   if k.endswith('$hfPage'):d[k]=str(page)
   if k.endswith('$hfOrderByCol'):d[k]=sort_column
   if k.endswith('$hfOrderBy'):d[k]='DESC'
  # Appearance sorting includes unqualified players; fielding uses POS_SC to
  # avoid unstable page boundaries between several positions of one player.
  d['__EVENTTARGET']=PREFIX+'lbtnOrderBy';d['__EVENTARGUMENT']=''
  s=self.fetch(url,d)
  self.live_form=(url,s)
  actual=form(s)
  if any(v!=str(year) for k,v in actual.items() if '$ddlSeason$' in k):raise RuntimeError('Year mismatch')
  if any(v!=str(series) for k,v in actual.items() if '$ddlSeries$' in k):raise RuntimeError('Series mismatch')
  current=next((v for k,v in actual.items() if k.endswith('$hfPage')),None)
  if current!=str(page):raise RuntimeError(f'Page mismatch: requested {page}, received {current}')
  if not tables(s):raise RuntimeError('No record table')
  self.save(p,s,{'url':url,'method':'POST','year':year,'series':series,'page':page,'sort':sort_column+' DESC'})
  return s
 def season(self,category,year,series):
  rows=[];s=None;seen=set();page=1
  while True:
   s=self.page(category,year,series,page,s)
   ts=tables(s); headers,rs=next(((h,r) for h,r in ts if '선수명' in h),ts[0])
   valid=[(v,pid) for v,pid in rs if pid]
   if not valid:break
   signature=tuple((pid,tuple(v)) for v,pid in valid)
   if signature in seen:raise RuntimeError('Repeated page; refusing to claim complete')
   seen.add(signature)
   for vals,pid in valid:
    if len(vals)!=len(headers):raise RuntimeError('Column count mismatch')
    row={'season':year,'series_id':series,'record_type':category,'player_id':pid}
    row.update(dict(zip(headers,vals)))
    if series not in (0,1) and 'G' in row and int(row['G'])>20:
     raise RuntimeError('Implausible postseason G; rejecting potentially regular-season response')
    row.update(source_url=BASE+CATEGORIES[category],source_page=page)
    rows.append(row)
   # Read the website's disabled/hidden pager state rather than assuming 30.
   next_number=page+1
   links=re.findall(r'<a\b([^>]*)>(.*?)</a>',s,re.S|re.I)
   available=[int(clean(b)) for a,b in links if 'ucPager_btnNo' in a and clean(b).isdigit() and 'display:none' not in a.replace(' ','')]
   # Final page can be a full 30 rows: visible numeric links resolve it.
   has_next=any('ucPager_btnNext' in a for a,b in links)
   if available and max(available)<=page and not has_next:break
   if len(valid)<30:break
   page+=1
   if page>200:raise RuntimeError('Unexpected pagination >200')
  keys=Counter((r['player_id'],r.get('팀명',''),r.get('POS','') if category=='fielding' else '') for r in rows)
  if any(n>1 for n in keys.values()):raise RuntimeError('Duplicate natural keys across source pages; collection not complete')
  return rows,page

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',default='services/ai/artifacts/kbo-full/2026-11-26');p.add_argument('--years',default='1982:2026');p.add_argument('--categories',default=','.join(DEFAULT_CATEGORIES));p.add_argument('--series',default='0');p.add_argument('--delay',type=float,default=.7)
 a=p.parse_args();lo,hi=map(int,a.years.split(':'));c=Collector(a.root,a.delay)
 manifest={'source':'KBO official public record forms','requested_years':[lo,hi],'series':a.series,'complete_tasks':[],'failures':[]}
 # Each category is checkpointed after every season; reruns reuse saved pages.
 for category in a.categories.split(','):
  allrows=[]
  for year in range(hi,lo-1,-1):
   if category in ('fielding','running') and year<2001:continue
   for series in map(int,a.series.split(',')):
    try:
     rows,pages=c.season(category,year,series);allrows.extend(rows)
     manifest['complete_tasks'].append({'category':category,'year':year,'series':series,'rows':len(rows),'pages':pages})
     write_csv(c.root/f'{category}.csv',allrows)
     print(json.dumps({'category':category,'year':year,'series':series,'rows':len(rows),'pages':pages,'cumulative_rows':len(allrows),'requests':c.requests}),flush=True)
    except (HTTPError,RuntimeError,TimeoutError,OSError) as e:
     manifest['failures'].append({'category':category,'year':year,'series':series,'error':str(e)})
     print(json.dumps(manifest['failures'][-1]),flush=True)
     # Do not continue network requests after a challenge, failure, or denial.
     (c.root/'collection-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');raise
    (c.root/'collection-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
