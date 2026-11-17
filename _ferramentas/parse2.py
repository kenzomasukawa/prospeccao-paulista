import json,sys
t=json.load(open(sys.argv[1],encoding='utf-8'))[0]['text']
j=json.loads(t[:t.rfind('}')+1])
print(j['credits_consumed'],j['request_id'])
for m in j['matches']:
    o=m.get('organization') or {}
    print(m['id'],'|',m['name'],'|',m['title'],'|',o.get('name'),'|',o.get('primary_domain'),'|',o.get('estimated_num_employees'),'|',o.get('city'))
