# -*- coding: utf-8 -*-
"""يستخرج أكتوبر من تقرير حركة المبيعات (HTML) ويدمجه:
اللترات والحركات والأيام والسلسلة اليومية فعلية؛ الإيراد مقدَّر بمعامل سعر مزيج المحطة من الشهرين المجاورين."""
import json, re, datetime, statistics

SRC = '/root/.claude/uploads/bbe90883-f58e-5d80-931d-0b157411afd9/cd74442f-_____-____-________-_______-2026_1.html'
src = open(SRC, encoding='utf-8').read()

d = json.load(open('data.json'))
DD = {s['code']: s for s in d['stations']}
met = json.load(open('metrics.json'))

DOW_AR = {5: 'السبت', 6: 'الأحد', 0: 'الإثنين', 1: 'الثلاثاء', 2: 'الأربعاء', 3: 'الخميس', 4: 'الجمعة'}
DOW_ORDER = ['السبت', 'الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة']

def num(s):
    return float(s.replace(',', ''))

cards = re.split(r'id="c-([A-Z]{2}\d{3})"', src)[1:]
OCT = {}
for i in range(0, len(cards), 2):
    code, body = cards[i], cards[i + 1]
    body = body[:body.find('id="c-')] if 'id="c-' in body else body
    mv = re.search(r'لترات أكتوبر</span><b class="n[^"]*">([\d,]+)</b><i>([\d,]+) حركة بيع</i>', body)
    md = re.search(r'لتر/يوم · (\d+) يوم مسجّل', body)
    dly = re.findall(r'(\d+) أكتوبر \([^)]+\): ([\d,]+) لتر · ([\d,]+) حركة', body)
    if not mv or not dly:
        print('SKIP (no data):', code)
        continue
    OCT[code] = dict(vol=num(mv.group(1)), tx=int(num(mv.group(2))),
                     days=int(md.group(1)) if md else len(dly),
                     daily={f'2026-10-{int(dd):02d}': (num(lt), int(num(tt))) for dd, lt, tt in dly})
print('extracted:', len(OCT), 'stations')

def ratio_for(st):
    """ر.س/لتر من سبتمبر ونوفمبر (أو أقرب الأشهر المتاحة)."""
    mm = st['monthly']
    rev = vol = 0.0
    for k in ('2026-09', '2026-11'):
        e = mm.get(k)
        if e and e.get('volume'):
            rev += e['revenue']; vol += e['volume']
    if not vol:
        for k in sorted(mm, reverse=True):
            e = mm[k]
            if e.get('volume'):
                rev += e['revenue']; vol += e['volume']
                break
    if not vol:
        ov = st['overall']
        rev, vol = ov['revenue'], ov.get('volume') or 0
    return (rev / vol) if vol else 2.1

log = []
skipped_new = []
for code, rec in OCT.items():
    st = DD.get(code)
    if st is None:
        skipped_new.append(code)
        continue
    r = ratio_for(st)
    vol, tx, days = rec['vol'], rec['tx'], rec['days']
    rev = round(vol * r, 2)
    daily_l = []
    for k in sorted(rec['daily']):
        v, t = rec['daily'][k]
        daily_l.append({'date': k, 'rev': round(v * r, 2), 'vis': t, 'vol': round(v, 2)})
    dow_agg = {}
    for x in daily_l:
        dt = datetime.date(*map(int, x['date'].split('-')))
        nm = DOW_AR[dt.weekday()]
        a = dow_agg.setdefault(nm, [0, 0.0, 0])
        a[0] += x['vis']; a[1] += x['rev']; a[2] += 1
    dow = [{'d': nm, 'tot': dow_agg[nm][0], 'avg': round(dow_agg[nm][0] / dow_agg[nm][2], 2),
            'rev': round(dow_agg[nm][1], 2)} for nm in DOW_ORDER if nm in dow_agg]
    old = st['monthly'].pop('2026-10', None)
    ent = dict(revenue=rev, visits=tx, volume=round(vol, 2), vol_partial=0, vol_rows=tx,
               avg_invoice=round(rev / tx, 2) if tx else None,
               avg_liters=round(vol / tx, 2) if tx else None,
               ndays=days,
               daily_avg_rev=round(rev / days, 2) if days else None,
               daily_avg_vis=round(tx / days, 1) if days else None,
               dow=dow, daily=daily_l, rev_est=True,
               srcs=[{'src': 'تقرير حركة أكتوبر (لترات وحركات فعلية؛ الإيراد مقدَّر بمعامل سعر مزيج المحطة %.3f ر.س/لتر)' % r,
                      'rev': rev, 'vis': tx}])
    st['monthly']['2026-10'] = ent
    ov = st['overall']
    sub = old or {}
    ov['revenue'] = round(ov['revenue'] + rev - (sub.get('revenue') or 0), 2)
    ov['visits'] = ov['visits'] + tx - (sub.get('visits') or 0)
    ov['volume'] = round(ov['volume'] + vol - (sub.get('volume') or 0), 2)
    ov['ndays'] = ov['ndays'] + days - (sub.get('ndays') or 0)
    if ov.get('dow'):
        oidx = {x['d']: x for x in ov['dow']}
        for nd in dow:
            t = oidx.get(nd['d'])
            if t is None:
                ov['dow'].append(dict(nd))
            else:
                old_days = round(t['tot'] / t['avg']) if t.get('avg') else 0
                nd_days = round(nd['tot'] / nd['avg']) if nd.get('avg') else 0
                t['tot'] += nd['tot']
                t['rev'] = round((t.get('rev') or 0) + nd['rev'], 2)
                if old_days + nd_days:
                    t['avg'] = round(t['tot'] / (old_days + nd_days), 2)
    else:
        ov['dow'] = [dict(x) for x in dow]
    log.append((code, round(vol), round(rev)))

# metrics refresh for touched stations
def shares(ov):
    hv = [h['vis'] for h in ov.get('hours') or []] or [0] * 24
    tot = sum(hv) or 1
    return (sum(hv[16:24]) / tot, sum(hv[0:5]) / tot, sum(hv[5:12]) / tot, sum(hv[12:16]) / tot)

for code, _, _ in log:
    st = DD[code]; ov = st['overall']; m = met[code]
    months = sorted(st['monthly'])
    m['months'] = months; m['nmonths'] = len(months)
    m['revenue'] = round(ov['revenue'], 2); m['visits'] = ov['visits']
    m['volume'] = round(ov['volume'], 2); m['ndays'] = ov['ndays']
    m['avg_invoice'] = round(ov['revenue'] / ov['visits'], 2) if ov['visits'] else None
    m['avg_liters'] = round(ov['volume'] / ov['visits'], 2) if ov['visits'] else None
    m['daily_rev'] = round(ov['revenue'] / ov['ndays'], 2) if ov['ndays'] else None
    m['daily_vis'] = round(ov['visits'] / ov['ndays'], 1) if ov['ndays'] else None
    dws = {x['d']: x for x in ov.get('dow') or []}
    wk = [dws[n]['avg'] for n in ('الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس') if n in dws and dws[n].get('avg')]
    we = [dws[n]['avg'] for n in ('الجمعة', 'السبت') if n in dws and dws[n].get('avg')]
    if wk and we:
        m['wk_avg'] = round(statistics.mean(wk), 1)
        m['we_avg'] = round(statistics.mean(we), 1)
        m['we_ratio'] = round(m['we_avg'] / m['wk_avg'], 3) if m['wk_avg'] else None
    ov['avg_invoice'] = round(ov['revenue'] / ov['visits']) if ov['visits'] else None
    ov['avg_liters'] = round(ov['volume'] / ov['visits']) if ov['visits'] else None
    ov['daily_avg_rev'] = round(ov['revenue'] / ov['ndays']) if ov['ndays'] else None
    ov['daily_avg_vis'] = round(ov['visits'] / ov['ndays']) if ov['ndays'] else None

order = sorted((x for x in met.values() if x.get('daily_rev')), key=lambda x: -x['daily_rev'])
for i, x in enumerate(order):
    x['rank_drev'] = i + 1
order2 = sorted((x for x in met.values() if x.get('avg_invoice')), key=lambda x: -x['avg_invoice'])
for i, x in enumerate(order2):
    x['rank_inv'] = i + 1

json.dump(d, open('data.json', 'w'), ensure_ascii=False)
json.dump(met, open('metrics.json', 'w'), ensure_ascii=False, indent=1)
tot_vol = sum(v for _, v, _ in log)
tot_rev = sum(r for _, _, r in log)
print('merged October into', len(log), 'stations | skipped (not in data):', skipped_new)
print(f'October network: {tot_vol:,.0f} L | est revenue {tot_rev:,.0f} SAR')
print('MK016 Oct:', DD['MK016']['monthly'].get('2026-10', {}).get('revenue'))
print('MK323 Oct:', DD['MK323']['monthly'].get('2026-10', {}).get('revenue'))
