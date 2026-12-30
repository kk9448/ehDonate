"""Render a daily note's frozen observations without a browser data request."""
from decimal import Decimal
from html import escape


def render_chart(points):
    if not points:
        return ''
    values = [Decimal(value) for _, value, _ in points]
    low, high = min(values), max(values)
    coords, markers = [], []
    for i, (stamp, _, label) in enumerate(points):
        x = 100 * i / (len(points) - 1)
        y = 50 if high == low else 94 - 88 * float((values[i] - low) / (high - low))
        coords.append(f'{x:.3f},{y:.3f}')
        markers.append(f'<i style="left:{x:.3f}%;top:{y:.3f}%" '
                       f'data-label="{escape(stamp)} · {escape(label)}"></i>')
    ticks = ''.join(f'<span style="left:{100*i/19:.3f}%">{escape(points[i][0][5:])}</span>' for i in (0, 5, 10, 15, 19))
    labels = [points[values.index(v)][2].split()[0].rstrip('%') for v in (low, high)]
    axis = (f'<span>{escape(labels[0])}</span>' if high == low else
            f'<span>{escape(labels[1])}</span><span>{escape(labels[0])}</span>')
    line = ' '.join(coords)
    latest = escape(points[-1][0] + ' · ' + points[-1][2])
    return f"""<figure class="trend">
<figcaption><strong>近 20 个交易日走势</strong><output>{latest}</output></figcaption>
<div class="plot">
<div class="axis">{axis}</div>
<div class="track" tabindex="0" role="slider" aria-label="逐日查看指标读数"
 aria-valuemin="1" aria-valuemax="20" aria-valuenow="20" aria-valuetext="{latest}">
<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
<defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".22"/>
<stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
<path d="M0 6H100M0 28H100M0 50H100M0 72H100M0 94H100" stroke="var(--line)" vector-effect="non-scaling-stroke"/>
<polygon points="0,100 {line} 100,100" fill="url(#wash)"/>
<polyline points="{line}" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
</svg>{''.join(markers)}<div class="dates">{ticks}</div></div></div></figure>
<script>
(() => {{
 const track=document.querySelector('.track'), dots=track.querySelectorAll('i');
 const output=document.querySelector('.trend output');
 let index=dots.length-1;
 function show(i){{
   dots[index].classList.remove('active');
   index=Math.max(0,Math.min(dots.length-1,i));
   dots[index].classList.add('active');
   output.textContent=dots[index].dataset.label;
   track.setAttribute('aria-valuenow',index+1);
   track.setAttribute('aria-valuetext',output.textContent);
 }}
 function inspect(e){{
   const box=track.getBoundingClientRect();
   show(Math.round((e.clientX-box.left)/box.width*(dots.length-1)));
 }}
 track.onpointerdown=track.onpointermove=inspect;
 track.onpointerleave=e=>{{if(e.pointerType==='mouse')show(dots.length-1)}};
 track.onkeydown=e=>{{
   const next={{ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:index+1,ArrowDown:index-1,Home:0,End:dots.length-1}};
   if(Object.hasOwn(next,e.key)){{e.preventDefault();show(next[e.key])}}
 }};
 show(index);
}})();
</script>"""


# Each topic selects a palette and a photo, independent of the publication date.
PREVIEW_ART = {
    'DCOILWTICO': 'blue oil',
    'T10Y2Y': 'teal bank',
    'PCE': 'violet cart',
    'DTWEXBGS': 'teal rates dollar',
    'DFII10': 'teal rates interest',
    'DGS2': 'blue rates bond',
    'DGS10': 'blue rates capitol',
    'T10YIE': 'violet economy inflation',
    'GDP': 'teal economy skyline',
    '个人消费': 'violet economy shopping',
}


def render_preview(article, points, records):
    """Use the article's own observations or published comparison table."""
    code = article.get('source', '').split('/')[-1] if points else article['topic']
    label = {'DCOILWTICO': 'WTI 原油', 'T10Y2Y': '10Y − 2Y', 'DGS2': '2 年美债',
             'DGS10': '10 年美债', 'DTWEXBGS': '美元指数', 'DFII10': '实际利率',
             'T10YIE': '通胀补偿'}.get(code, article['metric'])
    if points:
        values = [Decimal(row[1]) for row in points]
        low, high = min(values), max(values)
        coords = []
        for i, value in enumerate(values):
            x = 10 + 178 * i / (len(values)-1)
            y = 24 if high == low else 40 - 32 * float((value-low)/(high-low))
            coords.append(f'{x:.2f},{y:.2f}')
        line = ' '.join(coords)
        graphic = f"""<svg viewBox="0 0 200 50" preserveAspectRatio="none" aria-hidden="true">
<path d="M10 10H190 M10 25H190 M10 40H190" stroke="#d2dae4" stroke-width="1.5" stroke-dasharray="5 3"/>
<polyline points="{line}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
<circle cx="188" cy="{y}" r="6" fill="currentColor" opacity=".2"/>
<circle cx="188" cy="{y}" r="3.4" fill="currentColor" stroke="white"/></svg>"""
        period = '20 日'
    else:
        if article['topic'] == 'PCE':
            pairs = [('10月', records[0][1]), ('11月', records[0][2])]
        elif article['topic'] == 'GDP':
            pairs = [('Q2', records[0][1]), ('Q3', records[1][1])]
        else:
            pairs = [(r[0], r[2]) for r in records[:2]]
        maximum = max(Decimal(v.rstrip('%')) for _, v in pairs)
        bars = ''.join(f'<div>{escape(k)}<i style="width:{Decimal(v.rstrip("%"))/maximum*100:.2f}%"></i>{escape(v)}</div>'
                       for k, v in pairs)
        graphic = f'<div class="compare">{bars}</div>'
        period = ''
    art = PREVIEW_ART.get(code, 'blue economy calculator')
    return f"""<div class="preview {art}">
<div class="metric">{escape(label)}<small>{period}</small></div>
<b>{escape(article['value'])}</b>{graphic}</div>"""
