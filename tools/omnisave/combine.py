import json, csv, re, sys, os
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D=os.environ.get('OMNISAVE_DATA',os.path.join(ROOT,'data','omnisave'))
PDIR=os.path.join(D,'platforms') if os.path.isdir(os.path.join(D,'platforms')) else D
TOPICS=[
 ('AI agents', r'\bagent|agentic|mcp\b|tool call|harness|multi-agent|langgraph|crewai|autogen'),
 ('LLMs & RAG', r'\bllm|\brag\b|retrieval|embedding|prompt|gpt|claude|gemini|transformer|attention|fine-tun|token|context window|context engineering|vector|openai|anthropic|genai|generative ai|\bai\b|machine learning|\bml\b|deep learning|neural'),
 ('Data engineering', r'data engineer|pipeline|spark|kafka|flink|airflow|dbt|snowflake|databricks|delta lake|iceberg|warehouse|lakehouse|etl|elt|streaming|cdc|data quality|great expectations|data platform|batch'),
 ('SQL & databases', r'\bsql\b|database|postgres|mysql|index|query|join|nosql|redis|mongodb'),
 ('System design', r'system design|architecture|distributed|scalab|microservice|latency|throughput|lld|hld|load balanc|cache|caching|bloom filter|design (a|an) '),
 ('Career & interviews', r'interview|resume|career|job|hiring|salary|offer|promotion|leetcode|dsa|faang|referral|layoff|visa|h-1b'),
 ('Coding & dev', r'python|java\b|javascript|typescript|golang|rust\b|code|coding|debug|developer|programming|git\b|api\b|async|docker|kubernetes|devops|backend|frontend|react'),
 ('Money & investing', r'invest|money|wealth|stock|mutual fund|salary|ctc|tax|finance|savings|crypto|trading|income'),
 ('Travel & places', r'travel|trip|places|visit|resort|beach|temple|trek|bucket list|island|waterfall|city|tourism|hill'),
 ('Movies, memes & fun', r'movie|film|series|meme|comedy|funny|cricket|song|music|tollywood|bollywood|ipl|telugu'),
 ('Health & fitness', r'fitness|workout|gym|diet|weight|yoga|sleep|running|exercise|nutrition'),
 ('Business & startups', r'startup|founder|business|product|market|growth|sales|invest|money|finance|economy|stock|ceo|strategy|leadership|management'),
 ('Writing & ideas', r'writing|write|essay|book|reading|learn|habit|life|productivity|mindset|psychology|philosophy|history|culture|politic'),
]
def topic(r):
    t=(r['title']+' '+r['gist']+' '+r.get('source','')).lower()
    for name,pat in TOPICS:
        if re.search(pat,t): return name
    return 'Other'
CUT={'LinkedIn':138,'Instagram':118}  # the sites cut a post's first line at about this length
URL=re.compile(r'\s*https?://\S+')
def tidy_title(r):
    """LinkedIn and Instagram titles are the post's first line: drop links and end on a whole word."""
    if r.get('platform') not in CUT: return r['title']
    t=URL.sub('',r['title']).strip()
    if len(r['title'])>=CUT[r['platform']] and ' ' in t:
        t=t[:t.rstrip().rfind(' ')].rstrip(' ,.;:-')+'…'
    if not t:
        g=URL.sub('',r.get('gist','')).strip()
        t=(g[:g[:100].rfind(' ')]+'…') if len(g)>100 and ' ' in g[:100] else (g or r['platform']+' post')
    return t
def main(out):
  recs=[]
  for p in ['linkedin','medium','substack','instagram','x','youtube']:
      f=os.path.join(PDIR,p+'.json')
      if not os.path.exists(f):
          if p!='youtube': print('missing',p)
          continue
      rs=json.load(open(f, encoding='utf-8')); print(p,len(rs)); recs+=rs
  for r in recs:
      for k in r:
          if isinstance(r[k],str): r[k]=r[k].replace('\ufffd','').strip()
      r['topic']=topic(r)
      r['title']=tidy_title(r)
  recs=[r for r in recs if r['title'] or r['url']]
  from collections import Counter
  print(Counter(r['topic'] for r in recs).most_common())
  json.dump(recs,open(os.path.join(D,'library.json'),'w',encoding='utf-8'),ensure_ascii=False)
  with open(os.path.join(D,'library.csv'),'w',newline='',encoding='utf-8') as fh:
      w=csv.DictWriter(fh,fieldnames=['platform','title','gist','author','source','url','published','saved','topic']); w.writeheader(); w.writerows(recs)
  # compact for the page: one array per record
  keys=['platform','title','gist','author','source','url','published','saved','topic']
  P={'LinkedIn':0,'Medium':1,'Substack':2,'Instagram':3,'X':4,'YouTube':5}
  os.makedirs(out,exist_ok=True)
  with open(os.path.join(out,'library.json'),'w',encoding='utf-8') as fh:
      fh.write('[\n'+',\n'.join(json.dumps([r[k] for k in keys],ensure_ascii=False) for r in recs)+'\n]')
  # the page's header shows the day of the latest sync; merge.py records it in meta.json
  meta=load_meta(D)
  with open(os.path.join(out,'meta.json'),'w',encoding='utf-8') as fh: json.dump(meta,fh)
  # the people you follow, for the page's People row (people.py)
  try:
      with open(os.path.join(D,'people.json'),encoding='utf-8') as fh: who=json.load(fh)
  except (OSError,ValueError): who=[]
  with open(os.path.join(out,'people.json'),'w',encoding='utf-8') as fh: json.dump(who,fh,ensure_ascii=False)
  print('total',len(recs),'collected',meta['collected'])

def load_meta(d):
  """The latest sync date from d/meta.json; today if no sync has been recorded yet."""
  try:
    m=json.load(open(os.path.join(d,'meta.json'), encoding='utf-8'))
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(m.get('collected',''))): return {'collected':m['collected']}
  except (OSError,ValueError,AttributeError): pass
  import datetime
  return {'collected':datetime.date.today().isoformat()}

if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else os.path.join(ROOT,'apps','omnisave-web'))
