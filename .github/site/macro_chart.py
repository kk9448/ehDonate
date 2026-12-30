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
