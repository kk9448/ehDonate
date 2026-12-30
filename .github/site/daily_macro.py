"""Generate one dated market note per Beijing publishing day."""
import csv
from datetime import date, datetime, timedelta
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
        return f'{value:.2f}%' if unit == '%' else f'{value:.2f} {unit}'
    def amount(value):
        return f'{value*100:.0f} 个基点' if unit == '%' else fmt(value)
    def change(base, current=last):
        delta = current - base
        if not delta:
            return '持平'
        return ('上升' if delta > 0 else '下降') + ' ' + amount(abs(delta))
    position = '近 20 次读数保持不变。'
    if high > low:
        rank = (last-low)/(high-low)
        position = f'以最低值为起点、最高值为终点，最新值位于这段区间的 {rank:.1%} 处。'
    direction = (last-prior)*(last-points[-2][1])
    comparison = ('最近一次变动延续了这段时间的方向。' if direction > 0 else
                  '最近一次变动与这段时间的整体方向相反。' if direction < 0 else
                  '最近一次读数没有变化。' if last == points[-2][1] else '最新值回到了五个观测日前的水平。')
    recent = points[-6:]
    moves = [(d, v - prev) for (_, prev), (d, v) in zip(recent, recent[1:])]
    up = sum(delta > 0 for _, delta in moves)
    down = sum(delta < 0 for _, delta in moves)
    largest = max(abs(delta) for _, delta in moves)
    path = f'这五次变动中，{up} 次上升，{down} 次下降，{5-up-down} 次持平。'
    if largest:
        dates = '、'.join(f'{d.month} 月 {d.day} 日' for d, delta in moves if abs(delta) == largest)
        path += f'单次变动幅度最大的是 {dates}，幅度为 {amount(largest)}。'
    mean5 = sum(window[-5:]) / 5
    mean20 = sum(window) / 20
    def average(value):
        return f'{value*100:.1f} 基点' if code == 'T10Y2Y' else (f'{value:.3f}%' if unit == '%' else f'{value:.3f} {unit}')
    trend = f'最近 5 次读数的平均值为 {average(mean5)}，近 20 次的平均值为 {average(mean20)}。'
    if (last-mean20)*(mean5-mean20) < 0:
        side = '高于' if last > mean20 else '低于'
        trend += f'最新值已经{side}近 20 次的均值，但最近 5 次的平均值仍在另一侧。'
    if code in ('DCOILWTICO', 'DTWEXBGS') and prior > 0 and last != prior:
        path += f'按起点读数计算，这段时间的累计变动为 {(last-prior)/prior:+.2%}。'
    if code == 'DCOILWTICO' and last > prior and recent[2][1] > prior:
        path += f'前两次变动合计上涨 {fmt(recent[2][1]-prior)}，相当于全段净涨幅的 {(recent[2][1]-prior)/(last-prior):.1%}。'

    if code == 'T10Y2Y':
        detail = ('10 年期美债收益率高于 2 年期' if last > 0 else
                  '10 年期美债收益率低于 2 年期' if last < 0 else '两个期限的收益率相同')
        detail += f'，两者相差 {abs(last)*100:.0f} 个基点。' if last else '。'
        detail += '例如，若长端收益率不变，短端下降 5 个基点，利差就会扩大 5 个基点。反过来，短端不变、长端上升 5 个基点，也会得到同样的结果。'
    elif code == 'DCOILWTICO':
        detail = (f'以 100 桶原油为例，按起点价格计算需 {prior*100:,.2f} 美元，按最新现货价计算需 {last*100:,.2f} 美元。'
                  f'两者相差 {abs(last-prior)*100:,.2f} 美元，未计运输、仓储和其他费用。')
    elif code == 'DTWEXBGS':
        detail = (f'把 {recent[0][0]:%m 月 %d 日} 的指数设为 100，最新值相当于 {last/prior*100:.2f}。'
                  '这个换算便于比较不同时间段的涨跌幅。单一货币对美元的汇率可能与这篮子货币走势不同。')
    elif code == 'T10YIE':
        detail = (f'按最新读数换算，同期限普通美债与通胀保值美债的收益率相差 {abs(last)*100:.0f} 个基点。'
                  '如果普通美债收益率上升 5 个基点，实际收益率同时上升 3 个基点，通胀补偿就只增加 2 个基点。')
    else:
        detail = (f'按 1 万美元本金换算，收益率每变化 1 个基点，对应的年化金额就变化 1 美元。'
                  f'本期首尾读数相差 {abs(last-prior)*100:.0f} 个基点，按这一口径折合 {abs(last-prior)*100:.0f} 美元。'
                  '这个例子只说明利率变化的量级。已发行债券的票息、买入价格和实际持有期都会影响投资回报。')
    table = [['观测日期', '指标读数', '较上次变化']]
    for (_, prev), (d, value) in zip(points[-7:-1], recent):
        table.append([d.isoformat(), fmt(value), change(prev, value)])
    return dict(slug='daily-'+day.isoformat(), date=day.isoformat(), topic=tag,
                period=day.isoformat(), metric=tag, value=f'${last:.2f}' if code == 'DCOILWTICO' else fmt(last), color=['','mint','gold'][day.toordinal()%3],
                title=f'{name}，近 5 个观测日{change(prior)}',
                summary=f'截至 {stamp:%m 月 %d 日}，最新值为 {fmt(last)}，较上次{change(points[-2][1])}。',
                rows=[['近 20 次最低',fmt(low)],['最新值',fmt(last)],['近 20 次最高',fmt(high)]],
                trend_points=[[d.isoformat(), str(v), fmt(v)] for d, v in points[-20:]],
                table=table, caption=f'{name} · 最近 6 次有效观测',
                sections=[['这五个观测日发生了什么？',
                           f'从 {recent[0][0]:%m 月 %d 日}到 {stamp:%m 月 %d 日}，{name}从 {fmt(prior)} 变为 {fmt(last)}。{comparison}',path],
                          ['放在近 20 次读数中看',trend,
                           f'从 {points[-20][0]:%m 月 %d 日}起，最低值为 {fmt(low)}，最高值为 {fmt(high)}，两者相差 {amount(high-low)}。{position}'],
                          ['这项变化意味着什么？',context,detail],
                          ['下一次数据值得看什么？',caveat]],
                source='https://fred.stlouisfed.org/series/'+code,
                attribution='圣路易斯联储 FRED · '+code, observed=stamp.isoformat())


def historical_notes():
    records = json.loads(ARCHIVE.with_name('macro-history.json').read_text())
    for slug, record in records.items():
        topic = next(t for t in TOPICS if t[0] == record['code'])
        points = [(date.fromisoformat(d), Decimal(v)) for d, v in record['points']]
        yield note(topic, points, date.fromisoformat(slug.removeprefix('daily-')))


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
