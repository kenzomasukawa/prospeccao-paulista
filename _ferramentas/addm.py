import os
RASC=os.path.join(os.path.dirname(os.path.abspath(__file__)),"rascunho")
import json,sys,os
# usage: addm.py dispatch  (reads rows from stdin: id|empresa|dominio|cidade|nome|cargo|tel|emp)
sys.stdin.reconfigure(encoding="utf-8")
disp=sys.argv[1]
fn=os.path.join(RASC,disp+'.json')
data=json.load(open(fn,encoding='utf-8')) if os.path.exists(fn) else []
have={d['id'] for d in data}
for line in sys.stdin:
    line=line.strip()
    if not line: continue
    i,e,d,c,n,cg,t,emp=line.split('|')[:8]
    dnc=line.split('|')[8] if len(line.split('|'))>8 else 'Não'
    if i in have: continue
    data.append(dict(id=i,empresa=e,dominio=d,cidade=c,nome=n,cargo=cg,tel=t,dnc=dnc,emp=int(emp)))
json.dump(data,open(fn,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(len(data))
