import json,urllib.request,collections
U={'renfe':'https://gtfsrt.renfe.com/','puente1':'https://rodalies.erathegameoftime.com/','puente2':'https://rodalies.jhmuyo.workers.dev/'}
for k,b in U.items():
    for p in('trip_updates.json','vehicle_positions.json'):
        try:
            r=urllib.request.urlopen(urllib.request.Request(b+p,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=25); d=json.load(r)
        except Exception as e: print('##',k,p,'ERROR',e); continue
        E=[e for e in d.get('entity',[]) if '"51' in json.dumps(e)]
        print('##',k,p,'total',len(d.get('entity',[])),'rodalies',len(E),'cab',json.dumps(d.get('header')))
        if p[0]=='t':
            sh=collections.Counter()
            for e in E:
                u=e.get('tripUpdate') or {}; s=(u.get('stopTimeUpdate') or [{}])[0]
                sh[(tuple(sorted(u)),tuple(sorted(s)),tuple(sorted(s.get('arrival') or {})),tuple(sorted(s.get('departure') or {})),(u.get('trip') or {}).get('scheduleRelationship'),len(u.get('stopTimeUpdate') or []))]+=1
            for a,n in sh.most_common(12): print('  ',n,a)
        for e in E[:3]+[e for e in E if '25' in e.get('id','')][:3]: print('   EJ',json.dumps(e)[:700])
