"""Generate one dated market note per Beijing publishing day."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

ARCHIVE = Path(__file__).with_name('daily-macro.json')
# Series, category, name, unit, interpretation and caveat.
TOPICS = [
    ('DGS10', '美债', '10 年期美债收益率', '%',
     '长期美债收益率是衡量长期融资成本的参考。其他条件相同时，折现率越高，未来同一笔现金流的现值越低，影响在期限较长时更明显。',
     '可以对照实际收益率与通胀补偿的变化，判断究竟是哪一部分推动了名义利率。'),
    ('DTWEXBGS', '外汇', '广义美元指数', '点',
     '这个指数用贸易权重衡量美元相对一篮子货币的强弱。美元走强时，美国企业的海外收入折算成美元后通常会缩水。',
     '具体到一家公司，还要看收入来自哪些地区、成本以什么货币支付，以及是否做了汇率对冲。'),
    ('T10Y2Y', '利差', '美债长短期利差', '%',
     '用 10 年期收益率减去 2 年期收益率，正值表示长端较高，负值表示曲线倒挂。利差扩大既可能来自长端上行，也可能来自短端下行。',
     '下一步可以分别看两个期限的变化。相同的利差变化，可能对应截然不同的融资环境。'),
    ('DCOILWTICO', '能源', 'WTI 原油现货价', '美元/桶',
     '这里跟踪美国库欣交割地的现货价格。原油是汽油的重要成本来源，油价变化会通过燃料和运输成本影响家庭开支。',
     '炼油利润、库存和税费也会影响零售价。不能把原油的涨跌幅直接套到汽油价格或整体 PCE 上。'),
    ('DFII10', '实际利率', '10 年期美债实际收益率', '%',
     '通胀保值国债的本金随物价调整，其收益率提供了观察长期实际利率的窗口。实际利率越高，持有不产生利息的资产所放弃的利息收入就越多。',
     '对照同期限普通国债的收益率，可以分辨实际利率和通胀补偿各自的影响。'),
    ('DGS2', '美债', '2 年期美债收益率', '%',
     '两年期国债覆盖未来多次美联储会议。市场对未来短期利率路径的判断发生变化时，两年期收益率往往随之调整。',
     '期限溢价也会变化。仅靠两年期收益率的涨跌，无法反推出下一次会议会调整多少基点。'),
    ('T10YIE', '通胀', '10 年期盈亏平衡通胀率', '%',
     '这一指标取同期限普通美债与通胀保值美债的收益率之差，反映市场要求的长期通胀补偿。',
     '风险溢价和流动性也会改变这个差值。它对应长期定价，不能直接拿来预测下个月的 PCE。'),
]


def observations(code, day):
    raw = subprocess.check_output(['curl', '-fsSL', '--max-time', '25', '--retry', '1',
                                   'https://fred.stlouisfed.org/graph/fredgraph.csv?id=' + code])
    reader = csv.DictReader(raw.decode('utf-8-sig').splitlines())
    values = {}
    for row in reader:
        stamp = datetime.fromisoformat(row[reader.fieldnames[0]]).date()
        if day - timedelta(days=65) <= stamp <= day and row[code] not in ('', '.'):
            value = Decimal(row[code])
            if value.is_finite():
                values[stamp] = value
    return sorted(values.items())


def note(topic, points, day):
    code, tag, name, unit, context, caveat = topic
    stamp, last = points[-1]
    prior = points[-6][1]
    window = [v for _, v in points[-20:]]
    low, high = min(window), max(window)
    def fmt(value):
        if code == 'T10Y2Y':
            return f'{value*100:.0f} 基点'
        return f'{value:.2f}{unit}'
    def change(base):
        delta = last - base
        if not delta:
            return '持平'
        amount = f'{abs(delta)*100:.0f} 个基点' if unit == '%' else fmt(abs(delta))
        return ('上升' if delta > 0 else '下降') + ' ' + amount
    position = '近 20 次读数保持不变。'
    if high > low:
        rank = (last-low)/(high-low)
        position = f'以最低值为起点、最高值为终点，最新值位于这段区间的 {rank:.0%} 处。'
    direction = (last-prior)*(last-points[-2][1])
    comparison = ('最近一次变动延续了这段时间的方向。' if direction > 0 else
                  '最近一次变动与这段时间的整体方向相反。' if direction < 0 else
                  '最近一次读数没有变化。' if last == points[-2][1] else '最新值回到了五个观测日前的水平。')
    return dict(slug='daily-'+day.isoformat(), date=day.isoformat(), topic=tag,
                period=day.isoformat(), metric=tag, value=f'${last:.2f}' if code == 'DCOILWTICO' else fmt(last), color=['','mint','gold'][day.toordinal()%3],
                title=f'{name}，近 5 个观测日{change(prior)}',
                summary=f'截至 {stamp:%m 月 %d 日}，最新值为 {fmt(last)}，较上次{change(points[-2][1])}。',
                rows=[['近 20 日最低',fmt(low)],['最新值',fmt(last)],['近 20 日最高',fmt(high)]],
                sections=[['最近一次变化与短期趋势一致吗？',
                           f'从 {points[-6][0]:%Y 年 %m 月 %d 日}到 {stamp:%Y 年 %m 月 %d 日}，{name}从 {fmt(prior)} 变为 {fmt(last)}。与前一次读数 {fmt(points[-2][1])} 相比，最新值{change(points[-2][1])}。{comparison}',
                           f'从 {points[-20][0]:%m 月 %d 日}起的 20 个有效观测日里，最低值为 {fmt(low)}，最高值为 {fmt(high)}。{position}'],
                          ['如何理解这项指标？',context,caveat]],
                source='https://fred.stlouisfed.org/series/'+code,
                attribution='圣路易斯联储 FRED · '+code, observed=stamp.isoformat())


def update(history, day, fetch=observations):
    if any(item['date'] == day.isoformat() for item in history):
        return history
    for offset in range(len(TOPICS)):
        topic = TOPICS[(day.toordinal()+offset) % len(TOPICS)]
        try:
            points = fetch(topic[0], day)
            if len(points) < 20 or (day-points[-1][0]).days > 12:
                continue
            item = note(topic, points, day)
            if any(a['source'] == item['source'] and a['observed'] >= item['observed'] for a in history):
                continue
            return [item, *history]
        except (subprocess.CalledProcessError, ValueError, InvalidOperation, KeyError, csv.Error):
            print('Skipped unavailable series', topic[0])
    print('::warning::No fresh macro series available, preserving archive')
    return history


if __name__ == '__main__':
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    day = (now - timedelta(hours=6, minutes=17)).date()
    history = json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else []
    updated = update(history, day)
    ARCHIVE.write_text(json.dumps(updated, ensure_ascii=False, indent=2)+'\n')
    print('Daily articles:', len(updated), 'latest:', updated[0]['date'] if updated else '-')
