"""Download public schedules and aggregate source records; no raw records committed."""
import json
import urllib.request
import urllib.parse
from pathlib import Path

PDF={
  22:("https://media.nhl.com/site/vasset/public/attachments/2022/07/16302/2022-23%20NHL%20Regular%20Season%20Schedule%20%28by%20Club%29.pdf",40),
  24:("https://media.nhl.com/site/vasset/public/attachments/2024/07/18238/2024-25%20NHL%20Regular%20Season%20Schedule%20%28By%20Club%29.pdf",37)
}
PERIODS=[('wujg-7c2s','2022-08-01','2022-10-01'),('wujg-7c2s','2022-10-01','2023-05-01'),
         ('wujg-7c2s','2024-08-01','2024-10-01'),('wujg-7c2s','2024-10-01','2025-01-01'),
         ('5wq4-mkjj','2025-01-01','2025-05-01')]
def espn_url(s):
    return f"https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/teams/nyr/schedule?season={2001+s}&seasontype=2"
def mta_url(period):
    id,start,end=period
    p={'$select':'transit_timestamp,station_complex_id,sum(ridership) as entries,count(*) as rows',
       '$where':f"station_complex_id in ('164','318') AND transit_timestamp >= '{start}T00:00:00' AND transit_timestamp < '{end}T00:00:00'",
       '$group':'transit_timestamp,station_complex_id','$order':'transit_timestamp,station_complex_id','$limit':50000}
    return f'https://data.ny.gov/resource/{id}.json?'+urllib.parse.urlencode(p)
def download(url):
    with urllib.request.urlopen(url, timeout=120) as r: return r.read()
def acquire(root=Path('.local')):
    root.mkdir(parents=True,exist_ok=True)
    for s,(u,_) in PDF.items():
        (root/f'nhl{s}.pdf').write_bytes(download(u))
        (root/f'espn{2001+s}.json').write_text(json.dumps(json.loads(download(espn_url(s)))))
    for period in PERIODS:
        _,start,_=period
        data=json.loads(download(mta_url(period)))
        if not data or len(data)>=50000: raise ValueError("Missing or truncated MTA period")
        (root/f'mta-{start}.json').write_text(json.dumps(data,sort_keys=True)+'\n')
if __name__=='__main__': acquire()
