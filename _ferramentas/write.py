import os
RASC=os.path.join(os.path.dirname(os.path.abspath(__file__)),"rascunho")
import json,csv,sys,unicodedata,re,os,glob,datetime
disp,resp,nicho,folder,pedidos,lotes,cred,saldo=sys.argv[1:9]
root="./"
def norm(s):
    s=unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+','-',s).strip('-')
data=json.load(open(os.path.join(RASC,disp+'.json'),encoding='utf-8'))
mf=root+'_global_empresas_bloqueadas.csv'
rows=list(csv.DictReader(open(mf,encoding='utf-8-sig'),delimiter=';'))
bld={r['Domínio'].lower() for r in rows if r['Status']=='Ativo'}
bln={norm(r['Empresa']) for r in rows if r['Status']=='Ativo'}
now=datetime.datetime.now(); d=now.strftime('%Y-%m-%d')
out=[];seen=set();dups=[]
for x in data:
    dom=(x['dominio'] or '').lower() or norm(x['empresa'])
    if dom in bld or norm(x['empresa']) in bln or dom in seen:
        dups.append(x['empresa']); continue
    seen.add(dom); x['dom']=dom; out.append(x)
if dups: print('DUPLICADOS descartados:',dups)
fn=f"{root}{folder}/{now.strftime('%Y-%m-%d_%H%M')}_{len(out)}leads.csv"
with open(fn,'w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f,delimiter=';',lineterminator='\r\n')
    w.writerow(['Empresa','Domínio','Cidade','Nicho','Responsável','Nome do contato','Cargo','Telefone','DNC','Data'])
    for x in out:
        w.writerow([x['empresa'],x['dom'],x['cidade'].replace('Ribeirao Preto','Ribeirão Preto').replace('Sao Carlos','São Carlos'),nicho,resp,x['nome'],x['cargo'],"'"+x['tel'],x['dnc'],d])
with open(mf,'a',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter=';',lineterminator='\r\n')
    for x in out: w.writerow([x['empresa'],x['dom'],x.get('org',''),nicho,resp,d,'Ativo'])  # Org ID depois de Domínio
with open(root+'_global_creditos_gastos.csv','a',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter=';',lineterminator='\r\n')
    w.writerow([d,resp,nicho,pedidos,len(out),lotes,cred,saldo])
print(fn,len(out))
