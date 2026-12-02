# -*- coding: utf-8 -*-
"""يدمج تجميعات نوفمبر (nov/b*.json من ملفات معاملات Drive) في data.json:
شهر كامل لكل محطة (يومي/ساعات/أيام أسبوع/وقود/دفع) + إنشاء المحطات الجديدة."""
import json, glob, datetime, statistics

S = '.'
d = json.load(open('data.json'))
DD = {s['code']: s for s in d['stations']}
met = json.load(open('metrics.json'))
XL = {m['num']: m for m in json.load(open('stations.json'))}
AL = json.load(open('alloc_stations.json'))

NOV = {}
for f in sorted(glob.glob('nov/b*.json')):
    for x in json.load(open(f)):
        NOV[x['code']] = x

REGION = {'MK': 'مكة', 'RY': 'الرياض', 'JA': 'جازان', 'AS': 'عسير', 'MD': 'المدينة المنورة',
          'EP': 'الشرقية', 'HA': 'حائل', 'NJ': 'نجران', 'QS': 'القصيم', 'TB': 'تبوك',
          'NB': 'الحدود الشمالية', 'BH': 'الباحة', 'JO': 'الجوف'}
DOW_AR = {5: 'السبت', 6: 'الأحد', 0: 'الإثنين', 1: 'الثلاثاء', 2: 'الأربعاء', 3: 'الخميس', 4: 'الجمعة'}
DOW_ORDER = ['السبت', 'الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة']
NEW_NAMES = {'AS255': 'قرية المهدي', 'BH253': 'مثلث الاطاولة', 'JA059': 'طريق الملك فهد',
             'JA405': 'دوار المنجا', 'MK013': 'بن العباس - الشوقية', 'MK082': 'الوزيرية',
             'MK311': 'قويزة', 'MK318': 'الخرمة', 'RY201': 'نبض - طنجة'}

def month_payload(rec):
    """يبني حمولة شهر نوفمبر من سجل التجميع: أيام نوفمبر فقط."""
    daily = {k: v for k, v in rec['daily'].items() if k.startswith('2026-11')}
    ndays = len(daily)
    rev = sum(v[1] for v in daily.values())
    vis = sum(v[0] for v in daily.values())
    vol = sum(v[2] for v in daily.values())
    hours = [{'h': h, 'rev': round(rec['hours'][h][1], 2), 'vis': rec['hours'][h][0]} for h in range(24)]
    daily_l = [{'date': k, 'rev': round(v[1], 2), 'vis': v[0], 'vol': round(v[2], 2)} for k, v in sorted(daily.items())]
    dow_agg = {}
    for k, v in daily.items():
        dt = datetime.date(*map(int, k.split('-')))
        nm = DOW_AR[dt.weekday()]
        a = dow_agg.setdefault(nm, [0, 0.0, 0])
        a[0] += v[0]; a[1] += v[1]; a[2] += 1
    dow = [{'d': nm, 'tot': dow_agg[nm][0], 'avg': round(dow_agg[nm][0] / dow_agg[nm][2], 2),
            'rev': round(dow_agg[nm][1], 2)} for nm in DOW_ORDER if nm in dow_agg]
    fuels = [{'fuel': k, 'rev': round(v[1], 2), 'vis': v[0], 'vol': round(v[2], 2)}
             for k, v in sorted(rec['fuels'].items(), key=lambda x: -x[1][1])]
    pays = [{'pay': k, 'rev': round(v[1], 2), 'vis': v[0]}
            for k, v in sorted(rec['pays'].items(), key=lambda x: -x[1][1])]
    pv = max(hours, key=lambda x: x['vis']); pr = max(hours, key=lambda x: x['rev'])
    dates = sorted(daily)
    span = (datetime.date(*map(int, dates[-1].split('-'))) - datetime.date(*map(int, dates[0].split('-')))).days + 1 if dates else 0
    missing = []
    if dates:
        d0 = datetime.date(*map(int, dates[0].split('-')))
        have = set(dates)
        for i in range(span):
            ds = (d0 + datetime.timedelta(days=i)).isoformat()
            if ds not in have:
                missing.append(ds)
    ent = dict(revenue=round(rev, 2), visits=vis, volume=round(vol, 2),
               vol_partial=0, vol_rows=vis,
               avg_invoice=round(rev / vis, 2) if vis else None,
               avg_liters=round(vol / vis, 2) if vis else None,
               ndays=ndays,
               daily_avg_rev=round(rev / ndays, 2) if ndays else None,
               daily_avg_vis=round(vis / ndays, 1) if ndays else None,
               hours=hours, dow=dow, daily=daily_l, fuels=fuels, pays=pays,
               pays_known=[], srcs=[{'src': 'ملفات معاملات نوفمبر', 'rev': round(rev, 2), 'vis': vis}],
               peak_vis_hour=pv['h'], peak_vis_val=pv['vis'],
               peak_rev_hour=pr['h'], peak_rev_val=round(pr['rev']),
               cov={'from': dates[0] if dates else None, 'to': dates[-1] if dates else None,
                    'days': ndays, 'span': span, 'missing': missing})
    return ent

def merge_list(target, items, key, fields):
    idx = {x[key]: x for x in target}
    for it in items:
        t = idx.get(it[key])
        if t is None:
            target.append(dict(it))
        else:
            for f in fields:
                t[f] = round((t.get(f) or 0) + (it.get(f) or 0), 2)
    return target

log_add, log_new = [], []
for code, rec in NOV.items():
    ent = month_payload(rec)
    if code in DD:
        st = DD[code]
        old = st['monthly'].pop('2026-11', None)
        st['monthly']['2026-11'] = ent
        ov = st['overall']
        sub = old or {}
        ov['revenue'] = round(ov['revenue'] + ent['revenue'] - (sub.get('revenue') or 0), 2)
        ov['visits'] = ov['visits'] + ent['visits'] - (sub.get('visits') or 0)
        ov['volume'] = round(ov['volume'] + ent['volume'] - (sub.get('volume') or 0), 2)
        ov['ndays'] = ov['ndays'] + ent['ndays'] - (sub.get('ndays') or 0)
        for h in range(24):
            ov['hours'][h]['vis'] += ent['hours'][h]['vis']
            ov['hours'][h]['rev'] = round(ov['hours'][h]['rev'] + ent['hours'][h]['rev'], 2)
        ov.setdefault('daily', [])
        ov['daily'] = [x for x in ov['daily'] if not x['date'].startswith('2026-11')] + \
                      [{'date': x['date'], 'rev': x['rev'], 'vis': x['vis'], 'vol': x['vol']} for x in ent['daily']]
        if ov.get('dow'):
            oidx = {x['d']: x for x in ov['dow']}
            for nd in ent['dow']:
                t = oidx.get(nd['d'])
                if t is None:
                    ov['dow'].append(dict(nd))
                else:
                    old_days = round(t['tot'] / t['avg']) if t.get('avg') else 0
                    nov_days = round(nd['tot'] / nd['avg']) if nd.get('avg') else 0
                    t['tot'] += nd['tot']
                    t['rev'] = round((t.get('rev') or 0) + nd['rev'], 2)
                    if old_days + nov_days:
                        t['avg'] = round(t['tot'] / (old_days + nov_days), 2)
        else:
            ov['dow'] = [dict(x) for x in ent['dow']]
        merge_list(ov.setdefault('fuels', []), ent['fuels'], 'fuel', ('rev', 'vis', 'vol'))
        merge_list(ov.setdefault('pays', []), ent['pays'], 'pay', ('rev', 'vis'))
        log_add.append((code, round(ent['revenue'])))
    else:
        xm = XL.get(code)
        al = AL.get(code)
        name = NEW_NAMES.get(code) or (xm and xm['name']) or (al and al['name']) or code
        region = REGION.get(code[:2], '')
        ov = dict(revenue=ent['revenue'], visits=ent['visits'], volume=ent['volume'],
                  vol_partial=0, vol_rows=ent['visits'],
                  avg_invoice=round(ent['revenue'] / ent['visits']) if ent['visits'] else None,
                  avg_liters=round(ent['volume'] / ent['visits']) if ent['visits'] else None,
                  ndays=ent['ndays'],
                  daily_avg_rev=round(ent['revenue'] / ent['ndays']) if ent['ndays'] else None,
                  daily_avg_vis=round(ent['visits'] / ent['ndays']) if ent['ndays'] else None,
                  hours=[dict(x) for x in ent['hours']], dow=[dict(x) for x in ent['dow']],
                  daily=[dict(x) for x in ent['daily']],
                  fuels=[dict(x) for x in ent['fuels']], pays=[dict(x) for x in ent['pays']],
                  pays_known=[], srcs=[{'src': 'ملفات معاملات نوفمبر', 'rev': ent['revenue'], 'vis': ent['visits']}],
                  peak_vis_hour=ent['peak_vis_hour'], peak_vis_val=ent['peak_vis_val'],
                  peak_rev_hour=ent['peak_rev_hour'], peak_rev_val=ent['peak_rev_val'])
        st = dict(code=code, name=name, region=region, months=['2026-11'],
                  monthly={'2026-11': ent}, overall=ov, is_new=True)
        d['stations'].append(st)
        DD[code] = st
        log_new.append((code, name, round(ent['revenue'])))

# ---- metrics refresh for all touched + new ----
def shares(ov):
    hv = [h['vis'] for h in ov.get('hours') or []] or [0] * 24
    tot = sum(hv) or 1
    return (sum(hv[16:24]) / tot, sum(hv[0:5]) / tot, sum(hv[5:12]) / tot, sum(hv[12:16]) / tot)

for code in NOV:
    st = DD[code]; ov = st['overall']
    months = sorted(st['monthly'])
    m = met.get(code)
    if m is None:
        m = met[code] = dict(code=code, name=st['name'], region=st['region'],
                             cls=None, note='محطة جديدة — أول بيانات نوفمبر 2026', size=None,
                             growth=None, cash=None, card=None, apps=None, cv=None,
                             wk_avg=None, we_avg=None, we_ratio=None,
                             g91=None, g95=None, dsl=None)
    m['name'] = st['name']
    m['months'] = months; m['nmonths'] = len(months)
    m['revenue'] = round(ov['revenue'], 2); m['visits'] = ov['visits']
    m['volume'] = round(ov['volume'], 2); m['ndays'] = ov['ndays']
    m['avg_invoice'] = round(ov['revenue'] / ov['visits'], 2) if ov['visits'] else None
    m['avg_liters'] = round(ov['volume'] / ov['visits'], 2) if ov['visits'] else None
    m['daily_rev'] = round(ov['revenue'] / ov['ndays'], 2) if ov['ndays'] else None
    m['daily_vis'] = round(ov['visits'] / ov['ndays'], 1) if ov['ndays'] else None
    ev, ni, mo_, mi = shares(ov)
    m['evening'], m['night'], m['morning'], m['midday'] = round(ev, 3), round(ni, 3), round(mo_, 3), round(mi, 3)
    if ov.get('hours'):
        pv = max(ov['hours'], key=lambda x: x['vis']); pr = max(ov['hours'], key=lambda x: x['rev'])
        ov['peak_vis_hour'], ov['peak_vis_val'] = pv['h'], round(pv['vis'])
        ov['peak_rev_hour'], ov['peak_rev_val'] = pr['h'], round(pr['rev'])
        m['peak_hour'] = pv['h']; m['peak_rev_hour'] = pr['h']
    ov['avg_invoice'] = round(ov['revenue'] / ov['visits']) if ov['visits'] else None
    ov['avg_liters'] = round(ov['volume'] / ov['visits']) if ov['visits'] else None
    ov['daily_avg_rev'] = round(ov['revenue'] / ov['ndays']) if ov['ndays'] else None
    ov['daily_avg_vis'] = round(ov['visits'] / ov['ndays']) if ov['ndays'] else None
    # weekend ratio from overall dow
    dws = {x['d']: x for x in ov.get('dow') or []}
    wk = [dws[n]['avg'] for n in ('الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس') if n in dws and dws[n].get('avg')]
    we = [dws[n]['avg'] for n in ('الجمعة', 'السبت') if n in dws and dws[n].get('avg')]
    if wk and we:
        m['wk_avg'] = round(statistics.mean(wk), 1)
        m['we_avg'] = round(statistics.mean(we), 1)
        m['we_ratio'] = round(m['we_avg'] / m['wk_avg'], 3) if m['wk_avg'] else None
    # fuel shares by revenue
    fr = {f['fuel']: f['rev'] for f in ov.get('fuels') or []}
    ftot = sum(fr.values())
    if ftot:
        m['g91'] = round(fr.get('Gasoline 91', 0) / ftot, 3)
        m['g95'] = round(fr.get('Gasoline 95', 0) / ftot, 3)
        m['dsl'] = round(fr.get('Diesel', 0) / ftot, 3)
    # pay shares by revenue (cash/card/apps)
    pr_ = {p['pay']: p['rev'] for p in ov.get('pays') or []}
    ptot = sum(pr_.values())
    if ptot:
        known = {k.lower(): v for k, v in pr_.items()}
        m['cash'] = round(known.get('cash', 0) / ptot, 4)
        m['card'] = round(known.get('card', 0) / ptot, 4)
        apps = sum(v for k, v in pr_.items() if k.lower() not in ('cash', 'card', 'not specified'))
        m['apps'] = round(apps / ptot, 4)
    # cv over overall daily
    drevs = [x['rev'] for x in ov.get('daily') or [] if x.get('rev')]
    if len(drevs) >= 7:
        m['cv'] = round(statistics.pstdev(drevs) / statistics.mean(drevs), 2)

# dense re-rank everyone
order = sorted((x for x in met.values() if x.get('daily_rev')), key=lambda x: -x['daily_rev'])
for i, x in enumerate(order):
    x['rank_drev'] = i + 1
order2 = sorted((x for x in met.values() if x.get('avg_invoice')), key=lambda x: -x['avg_invoice'])
for i, x in enumerate(order2):
    x['rank_inv'] = i + 1
nt = len(d['stations'])
for x in met.values():
    x['n_total'] = nt

json.dump(d, open('data.json', 'w'), ensure_ascii=False)
json.dump(met, open('metrics.json', 'w'), ensure_ascii=False, indent=1)
print('merged Nov into', len(log_add), 'stations | new stations:', len(log_new))
for x in log_new: print('  NEW', x)
print('no Nov file (kept as-was):', [c for c in DD if c not in NOV])
tot_nov = sum(month_payload(r)['revenue'] for r in NOV.values())
print(f'November network revenue: {tot_nov:,.0f}')
print('total stations now:', nt)
