"""Run daily as an unprivileged user; publish stdout only on success."""
import datetime
import json
import re
import subprocess
import time

funds = [
    ('沃伦·巴菲特','伯克希尔·哈撒韦','0001067983-berkshire-hathaway-inc'),
    ('段永平','H&H International','0001759760-h-h-international-investment-llc'),
    ('李录','喜马拉雅资本','0001709323-himalaya-capital-management-llc'),
]
def fetch(path):
    time.sleep(1)
    return subprocess.check_output(['curl','-fsSL','--max-time','25','--retry','1',
        '-A','ehDonate/1.0 (+https://github.com/kk9448/ehDonate)',
        'https://13f.info/'+path]).decode()

def portfolio(person, fund, slug):
    quarters = {}
    for row in fetch('manager/'+slug).split('</tr>'):
        dates = re.findall(r'data-order="(\d{4}-\d\d-\d\d)"',row)
        link = re.search(r'href="(/13f/(\d{18})-[a-z0-9-]+)"',row)
        if len(dates)!=2 or not link:
            continue
        if '13F-HR/A' in row and dates[0] not in quarters:
            raise ValueError('Amendment requires review '+slug)
        if '13F-HR' not in row or dates[0] in quarters:
            continue
        acc = link[2]
        data = json.loads(fetch('data/13f/'+acc))['data']
        positions = []
        for symbol,issuer,kind,cusip,value,percent,shares,principal,option in data:
            if principal or option or not shares:
                continue
            if not isinstance(value,int) or value<0 or not cusip:
                raise ValueError('Unexpected position')
            positions.append([symbol or cusip,issuer,cusip,value*1000,shares])
        if not positions or len({p[2] for p in positions})!=len(positions):
            raise ValueError('Check positions '+slug)
        sec = 'https://www.sec.gov/Archives/edgar/data/{}/{}/{}-{}-{}-index.html'.format(
            int(slug[:10]),acc,acc[:10],acc[10:12],acc[12:])
        quarters[dates[0]]=dict(end=dates[0],filed=dates[1],sec=sec,source='https://13f.info'+link[1],
            rows=sorted(positions,key=lambda p:-p[3]))
        if len(quarters)==2:
            break
    if len(quarters)!=2:
        raise ValueError(slug)
    latest,prior=sorted(quarters,reverse=True)
    gap=datetime.date(*map(int,latest.split('-')))-datetime.date(*map(int,prior.split('-')))
    if not 89<=gap.days<=92:
        raise ValueError('Missing quarter')
    return dict(person=person,fund=fund,now=quarters[latest],prev=quarters[prior])

if __name__=='__main__':
    cards=[portfolio(*f) for f in funds]
    print(json.dumps(dict(cards=cards,checked=datetime.datetime.utcnow().isoformat()+'Z')))
