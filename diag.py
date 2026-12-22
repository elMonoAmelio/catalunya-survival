import json,urllib.request
def g(u):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=25))
    except Exception as e: return {'err':str(e)}
B='https://gtfsrt.renfe.com/'
tu,vp=g(B+'trip_updates.json'),g(B+'vehicle_positions.json')
print('@@TS',tu.get('header',{}).get('timestamp'))
for e in tu['entity']:
    u=e['tripUpdate']; t=u['trip']['tripId']
    if t.startswith('51') and u.get('stopTimeUpdate'):
        s=u['stopTimeUpdate'][0]; print('@@T',t,s['stopId'],(s.get('arrival') or s.get('departure') or {}).get('time'),u['trip']['scheduleRelationship'])
for e in vp['entity']:
    v=e['vehicle']; t=v['trip']['tripId']
    if t.startswith('51'): print('@@V',t,v.get('stopId'),v['currentStatus'],v['timestamp'])
for s in('79410','79009','71801','78805'):
    d=g('https://serveisgrs.rodalies.gencat.cat/api/departures?lang=es&fullResponse=true&stationId='+s)
    if d.get('trains'): print('@@K',json.dumps(d['trains'][0])[:1200])
    for x in d.get('trains') or []: print('@@G',s,x.get('commercialNumber') or x.get('technicalNumber'),x.get('delay'),x.get('departureDateHour'),x.get('departureDateHourSelectedStation'),(x.get('nextStation') or {}).get('id'))
