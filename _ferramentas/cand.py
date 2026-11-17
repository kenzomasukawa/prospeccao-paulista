import os
RASC=os.path.join(os.path.dirname(os.path.abspath(__file__)),"rascunho")
import json,csv,unicodedata,re,sys,glob
def norm(s):
    s=unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+',' ',s).strip()
f=sys.argv[1]
j=json.loads(json.load(open(f,encoding='utf-8'))[0]['text'])
root="./"
bl=set(norm(r['Empresa']) for r in csv.DictReader(open(root+'_global_empresas_bloqueadas.csv',encoding='utf-8-sig'),delimiter=';') if r['Status']=='Ativo')
for fn in glob.glob(os.path.join(RASC,'*.json')):
    for d in json.load(open(fn,encoding='utf-8')): bl.add(norm(d['empresa']))
seen=set()
for p in j['people']:
    o=p['organization']['name']; n=norm(o)
    if n in bl or n in seen or not p['has_direct_phone'].startswith('Yes'): continue
    seen.add(n)
    print(p['id'],'|',p['first_name'],'|',p['title'],'|',o)
