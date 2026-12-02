"""Cost evidence by vocabulary titles/headers, with original cells and explicit derived inputs."""
from __future__ import annotations

import math
import re

from .. import names
from ..inventory import FileInfo
from ..models import Fact, Method
from .excel_util import MAX_ROWS, XCell, cell_fact, grid, open_wb
from .summary import Cell, HEADS, NAMES, _amount, _clean, _fact, _ref, cost_line_facts, table_rows


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (float, int)) and math.isfinite(value):
        return float(value)
    return _amount(str(value)) if value is not None else None


def _sheets(wb, key):
    """Prefer a semantic title; aliases can select a differently titled sheet for re-reading."""
    found = []
    try:
        found.append(names.find_sheet(wb, key))
    except KeyError:
        pass
    for ws in wb:
        title = ' '.join(str(v) for row in ws.iter_rows(max_row=12, max_col=24, values_only=True)
                         for v in row if isinstance(v, str))
        if names.match(key, title) and ws.title not in {s.title for s in found}:
            found.append(ws)
    return found


def _cell(fi, ws, c):
    f = cell_fact(fi, ws, c, record_type='cost_line', record_key='_', field='_', value_norm=c.value)
    return Cell(f.value_raw, f.sources[0])


def _group(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return out


def _unit(text):
    if re.search(r'\bcr\b|crore', text, re.I):
        return 1.0
    if re.search(r'lakh|lac', text, re.I):
        return 100.0
    if re.search(r'\brs\b|rupees|inr|₹', text, re.I):
        return 1e7
    return None


def _head(text):
    if names.match('table.cost_total_project',text):
        return 'total_project'
    if names.match('table.cost_total_civil',text):
        return 'total_civil'
    if names.match('table.cost_subtotal',text):
        return None
    for kind, key in [('labour_cess','table.cost_labour'),('land_acquisition','table.cost_head_land'),('forest_clearance','table.cost_head_forest'),
                      ('environment','table.cost_head_environment')]:
        if names.match(key, text):
            return kind
    return next((h for h, rx in HEADS if re.search(rx, text, re.I)), None)


def _rate_base(label):
    m = re.search(r'@\s*(\d+(?:\.\d+)?)\s*%', label, re.I)
    if not m:
        return None, None
    base = None
    b = re.search(r'(?:on|of)\s+(.+)$', label[m.end():], re.I)
    if b:
        text = b.group(1).strip().rstrip(':').lower()
        ref = re.search(r'\(([a-e])\)', text)
        pct = re.search(r'(\d+(?:\.\d+)?)\s*%\s*of', text)
        base = (f'({ref.group(1).upper()})' if ref else text)
        if pct and ref:
            base = f'debt:{float(pct.group(1)):g}%*{base}'
        if re.search(r'with\s+gst', text):
            base += '+gst'
    return float(m.group(1)), base


def cost_details(fi, facts):
    """Additional label facts; existing cost fields remain byte-for-byte compatible."""
    out = []
    for key, row in _group(facts, 'cost_line').items():
        label = row['label']
        rate, base = _rate_base(label.value_norm)
        if rate is not None:
            out.append(_fact('cost_line',key,'rate_pct',label.value_raw,rate,label.sources))
        if base:
            out.append(_fact('cost_line',key,'base',label.value_raw,base,label.sources))
        if 'head' not in row and (head := _head(label.value_norm)):
            out.append(_fact('cost_line',key,'head',label.value_raw,head,label.sources))
    return out


def parse_workbook_cost_lines(fi: FileInfo) -> list[Fact]:
    wb = open_wb(fi)
    try:
        candidates = _sheets(wb, 'sheet.cost_recap')
        if len(candidates) > 1:
            financed = [ws for ws in candidates if any(names.match('table.cost_financing',str(c.value or ''))
                                                       for r in grid(ws,max_col=16) for c in r)]
            if len(financed) == 1:
                candidates = financed
        # Several alternative estimates cannot silently become one authoritative cost.
        if len(candidates) != 1:
            return []
        ws = candidates[0]
        rows = list(grid(ws, max_col=32))
        header = next((r for r in rows if any(names.match('table.cost_amount_header',str(c.value or ''))
                                              and _unit(str(c.value)) for c in r)), None)
        if header is None:
            return []
        amounts = [c for c in header if names.match('table.cost_amount_header',str(c.value or ''))
                   and not names.match('table.cost_previous',str(c.value)) and _unit(str(c.value))]
        if not amounts:
            return []
        ac = amounts[0]
        div = _unit(str(ac.value))
        desc = next((c.col for c in header if names.match('table.cost_description',str(c.value or ''))),None)
        if desc is None:
            return []
        finals = [i for i,r in enumerate(rows) if names.match('table.cost_total_project',_clean(r[desc-1].value))]
        if len(finals) != 1:
            return []
        end = finals[0]
        civil = next((i for i,r in enumerate(rows[:end])
                      if names.match('table.cost_total_civil',_clean(r[desc-1].value))),None)
        if civil is None:
            return []
        starts = [i for i,r in enumerate(rows[civil+1:end],civil+1)
                  if names.match('table.cost_labour',_clean(r[desc-1].value))]
        if len(starts) != 1:
            return []  # do not mix a legacy layout into an unrecognised final block
        start = starts[0]
        selected = rows[:civil+1] + rows[start:end+1]
        parsed = []
        for r in selected:
            amount = _number(r[ac.col-1].value)
            label = _cell(fi,ws,r[desc-1])
            if amount is None or r[0].row <= header[0].row:
                continue
            ref = _ref(_clean(r[0].value))
            head = _head(label.text)
            if not ref and not head:
                continue
            parsed.append(dict(tid=ws.title,ref=ref,head=head,ref_cell=_cell(fi,ws,r[0]) if ref else None,
                               label=label,amt_cell=_cell(fi,ws,r[ac.col-1]),amount=amount/div,
                               unit=1/div if div != 1 else .01))
        facts = cost_line_facts(fi,parsed)
        # Historical rate statements are evidence, but do not enter active cost-line links/arithmetic.
        statements = []
        for r in rows[header[0].row:end+1]:
            label = _cell(fi,ws,r[desc-1])
            if not names.match('table.cost_escalation',label.text):
                continue
            rate,_ = _rate_base(label.text)
            val = _number(r[ac.col-1].value)
            amount_cell = r[ac.col-1]
            amount_div = div
            if val is None:  # an old layout may only have a value in a second current-unit column
                for c in amounts[1:]:
                    if (val := _number(r[c.col-1].value)) is not None:
                        amount_cell,amount_div = r[c.col-1],_unit(str(c.value))
                        break
            if rate is None or val is None:
                continue
            key=f'{fi.doc_type.value}:ESC@{ws.title}!{label.src.cell}'
            statements += [_fact('escalation_statement',key,'label',label.text,label.text,label.src),
                           _fact('escalation_statement',key,'rate_pct',label.text,rate,label.src),
                           _fact('escalation_statement',key,'amount_cr',str(amount_cell.value),val/amount_div,
                                 _cell(fi,ws,amount_cell).src)]
        return facts + statements + escalation_summary(fi, statements)
    finally:
        wb.close()


def escalation_summary(fi, facts):
    rows = _group(facts,'escalation_statement')
    if not rows:
        return []
    refs=[f'{key}|{fld}' for key in rows for fld in ['rate_pct','amount_cr']]
    rates={r['rate_pct'].value_norm for r in rows.values()
           if r['amount_cr'].value_norm > 0 and r['rate_pct'].value_norm > 0}
    src=[s for r in rows.values() for s in r['rate_pct'].sources+r['amount_cr'].sources]
    key=f'{fi.doc_type.value}:ESC-SUM#{fi.file_id}'
    return [_fact('escalation_summary',key,'distinct_rates',', '.join(map(str,sorted(rates))),len(rates),src,
                  Method.derived,refs)]


def abstract_items(fi, facts):
    """Presence from verified positive abstract rows, not from mentions in narrative text."""
    out=[]
    statements=[]
    for key,r in _group(facts,'cost_line').items():
        label,amount=r['label'],r['amount_cr']
        head=r.get('head')
        kind={'land_acquisition':'cost_land','utility':'cost_utility','forest_clearance':'cost_environment',
              'environment':'cost_environment'}.get(head.value_norm if head else '')
        rate,_=_rate_base(label.value_norm)
        if names.match('table.cost_escalation',label.value_norm) and rate is not None:
            kind='cost_escalation'
            if fi.path.suffix.lower() != '.xlsx':
                sk=f'{key}:statement'
                statements += [_fact('escalation_statement',sk,'label',label.value_raw,label.value_norm,label.sources),
                               _fact('escalation_statement',sk,'rate_pct',label.value_raw,rate,label.sources),
                               _fact('escalation_statement',sk,'amount_cr',amount.value_raw,amount.value_norm,amount.sources)]
        if kind and (amount.value_norm > 0 or kind=='cost_escalation'):
            out += _item(f'{key}:item',kind,label, [f'{key}|amount_cr',f'{key}|label'])
    return out+statements+escalation_summary(fi,statements)


def _item(key,kind,evidence,inputs):
    from .completeness import vocabulary
    return [_fact('report_item',key,f,evidence.value_raw,v,evidence.sources,Method.derived,inputs)
            for f,v in [('kind',kind),('name',vocabulary()[kind]['name']),('found','yes')]]


def parse_subestimates(fi):
    wb=open_wb(fi);out=[]
    try:
        for sheet_key in ['sheet.cost_land','sheet.cost_utility']:
            for ws in _sheets(wb,sheet_key):
                rows=list(grid(ws,max_col=32));active=None;amount_col=None;area_col=None
                sections={}
                for r in rows:
                    for c in r:
                        if c.empty:continue
                        t=_clean(c.value)
                        for kind,k in [('forest_clearance','table.cost_forest_title'),
                                       ('land_acquisition','table.cost_land_title')]:
                            if names.match(k,t):
                                active=kind;amount_col=area_col=None
                        if sheet_key=='sheet.cost_utility':active='utility'
                    if not active:continue
                    for c in r:
                        t=_clean(c.value)
                        if names.match('table.cost_total_amount',t) or (active=='utility' and names.match('table.cost_amount_header',t)):
                            amount_col=c.col
                        if names.match('table.cost_area_ha',t) and not re.search('afforestation',t,re.I):area_col=c.col
                    label=next((c for c in r if not c.empty and _number(c.value) is None),None)
                    if label is None:continue
                    if area_col:
                        kind=next((kind for kind,k in [('forest_reserved','table.cost_land_reserved'),
                                                    ('forest_protected','table.cost_land_protected'),
                                                    ('private','table.cost_land_private')] if names.match(k,_clean(label.value))),None)
                        val=_number(r[area_col-1].value)
                        if kind and val is not None:
                            from .project_facts import LAND_NAMES
                            key=f'{fi.doc_type.value}:LAND#{kind}@{ws.title}!{label.coordinate}'
                            for f,v,c in [('kind',kind,label),('name',LAND_NAMES[kind],label),('area_ha',val,r[area_col-1])]:
                                out.append(cell_fact(fi,ws,c,record_type='land_area',record_key=key,field=f,value_norm=v,
                                                     unit='ha' if f=='area_ha' else None))
                    if amount_col and names.match('table.cost_total',_clean(label.value)):
                        val=_number(r[amount_col-1].value)
                        if val is not None:sections[active]=(label,r[amount_col-1],val)
                for head,(label,amt,val) in sections.items():
                    key=f'{fi.doc_type.value}:SUBEST#{head}@{ws.title}'
                    for f,v,c in [('head',head,label),('name',_clean(label.value),label),('amount_cr',val/1e7,amt)]:
                        out.append(cell_fact(fi,ws,c,record_type='cost_subestimate',record_key=key,field=f,value_norm=v,
                                             unit='Cr' if f=='amount_cr' else None))
        return out
    finally:wb.close()


def parse_materials(fi):
    wb=open_wb(fi);out=[]
    try:
        for ws in wb:
            qty_col=unit_col=None
            # Principal materials can be on a later schedule, after large blank areas.
            for n,raw in enumerate(ws.iter_rows(max_row=min(ws.max_row or 1,MAX_ROWS),
                                                max_col=min(ws.max_column or 1,128),values_only=True),1):
                r=[XCell(v,n,c) for c,v in enumerate(raw,1)]
                for c in r:
                    if names.match('table.material_quantity',_clean(c.value)):qty_col=c.col
                    if names.match('table.material_unit',_clean(c.value)):unit_col=c.col
                if not qty_col or not unit_col:continue
                q,u=r[qty_col-1],r[unit_col-1]
                val=_number(q.value)
                if val is None or val <= 0 or not re.fullmatch(r'mt|tonnes?|tons?|kg|bags?',_clean(u.value),re.I):continue
                label=next((c for c in r if any(names.match('table.material_'+m,_clean(c.value)) for m in ['cement','steel','bitumen'])),None)
                if label is None or names.match('table.material_excluded',_clean(label.value)):continue
                material=next(m for m in ['cement','steel','bitumen'] if names.match('table.material_'+m,_clean(label.value)))
                key=f'{fi.doc_type.value}:MAT#{material}@{ws.title}!{q.coordinate}'
                material_fact=None
                for f,v,c in [('material',material,label),('qty',val,q),('unit',_clean(u.value),u)]:
                    fact=cell_fact(fi,ws,c,record_type='material_qty',record_key=key,field=f,value_norm=v)
                    out.append(fact)
                    if f=='material':material_fact=fact
                out += _item(key+':item','material_'+material,material_fact,[f'{key}|material',f'{key}|qty',f'{key}|unit'])
        return out
    finally:wb.close()


def parse_workbook_features(fi):
    import openpyxl
    wb=open_wb(fi);out=[]
    formulas=openpyxl.load_workbook(fi.path,read_only=True,data_only=False)
    try:
        for ws in _sheets(wb,'sheet.cost_junction'):
            headers={}
            for r in grid(ws,max_col=32):
                for c in r:
                    if names.match('table.cost_junction_count',_clean(c.value)):
                        headers[c.col]=c
                for label in r:
                    kind=next((k for k in ['major','minor'] if names.match('table.cost_junction_'+k,_clean(label.value))),None)
                    if not kind:continue
                    nums=[c for c in r[label.col:] if _number(c.value) is not None]
                    counts=[c for c in nums if c.col in headers or re.fullmatch(
                        r'=COUNTIF\([^,]+,\s*\$?'+re.escape(label.coordinate)+r'\)',
                        str(formulas[ws.title][c.coordinate].value or ''),re.I)]
                    if len(counts)!=1:continue
                    count=counts[0];val=_number(count.value)
                    if val < 0 or not val.is_integer():continue
                    key=f'{fi.doc_type.value}:FEAT#{kind}_junction@{ws.title}!{label.coordinate}'
                    for f,v,c in [('kind',kind+'_junction',label),('name',NAMES[kind+'_junction'],label),('count',int(val),count)]:
                        out.append(cell_fact(fi,ws,c,record_type='feature_count',record_key=key,field=f,value_norm=v))
                    if count.col not in headers:
                        raw=str(formulas[ws.title][count.coordinate].value)
                        f=cell_fact(fi,ws,count,record_type='feature_count',record_key=key,field='count_formula',value_norm=raw)
                        f.value_raw=raw;f.method=Method.excel_formula
                        out.append(f)
        return out
    finally:
        wb.close();formulas.close()


def parse_normative(fi):
    out=[]
    if fi.path.suffix.lower()=='.xlsx':
        wb=open_wb(fi)
        try:
            groups=[]
            for ws in _sheets(wb,'sheet.cost_normative'):
                for r in grid(ws,max_col=32):groups.append([_cell(fi,ws,c) for c in r if not c.empty])
        finally:wb.close()
    else:
        groups=[r for _,_,rows in table_rows(fi) for r in rows]
    for r in groups:
        low=next((c for c in r if re.search(r'(\d+(?:\.\d+)?)\s*%\s*(?:to|[-–])\s*(\d+(?:\.\d+)?)\s*%',c.text)),None)
        adopted=next((c for c in r if names.match('table.normative_adopted',c.text)),None)
        if not low or not adopted:continue
        m=re.search(r'(\d+(?:\.\d+)?)\s*%\s*(?:to|[-–])\s*(\d+(?:\.\d+)?)\s*%',low.text)
        a=re.search(r'(\d+(?:\.\d+)?)\s*%',adopted.text)
        if not a:continue
        lo,hi,val=float(m[1]),float(m[2]),float(a[1])
        key=f'{fi.doc_type.value}:NORM@{low.src.sheet or low.src.table_id}:{low.src.row}'
        out += [_fact('normative_cost',key,f,c.text,v,c.src) for f,v,c in
                [('lower_pct',lo,low),('upper_pct',hi,low),('adopted_pct',val,adopted)]]
        out.append(_fact('normative_cost',key,'outside_pct',f'{val} within {lo} to {hi}',max(lo-val,val-hi,0),
                         [low.src,adopted.src],Method.derived,[f'{key}|{f}' for f in ['lower_pct','upper_pct','adopted_pct']]))
    return out


def parse_pptx_table_totals(fi):
    from pptx import Presentation
    merged = {}
    for n,slide in enumerate(Presentation(str(fi.path)).slides,1):
        tables=[sh.table for sh in slide.shapes if getattr(sh,'has_table',False)]
        for k,table in enumerate(tables,1):
            for i,row in enumerate(table.rows):
                for j,c in enumerate(row.cells):
                    if c.is_merge_origin and c.span_width>1:
                        merged.setdefault(f's{n}_t{k}',[]).append((i,j,j+c.span_width))
    out=[]
    for tid,page,rows in table_rows(fi):
        totals=[]
        for i,r in enumerate(rows):
            for c in r:
                if not names.match('table.printed_total',c.text):continue
                # Column total: add numeric detail rows on the opposite side of the labelled row.
                numeric_rows=[j for j,rr in enumerate(rows) if any(_number(cc.text) is not None for cc in rr)
                              and not any(names.match('table.printed_total',cc.text) for cc in rr)]
                for target in [cc for cc in r if cc.src.col>c.src.col and _number(cc.text) is not None]:
                    members=[cc for j in numeric_rows for cc in rows[j] if cc.src.col==target.src.col and _number(cc.text) is not None]
                    crosses=any(ri in numeric_rows and a<=target.src.col<b for ri,a,b in merged.get(tid,[]))
                    if crosses:
                        totals.append((target,None))  # a shared district amount cannot be allocated to either district
                    elif len(members)>=2:totals.append((target,members))
                # A Total column uses numeric cells from the same row, excluding serial-number columns.
                if not any(_number(cc.text) is not None for cc in r):
                    for rr in rows[i+1:]:
                        target=next((cc for cc in rr if cc.src.col==c.src.col and _number(cc.text) is not None),None)
                        if target is None:continue
                        textcols=[cc.src.col for cc in rr if _number(cc.text) is None]
                        start=max(textcols,default=-1)
                        members=[cc for cc in rr if start<cc.src.col<c.src.col and _number(cc.text) is not None]
                        if len(members)>=2:totals.append((target,members))
        done=set()
        for target,members in totals:
            ident=(target.src.row,target.src.col,tuple((c.src.row,c.src.col) for c in members or []))
            if ident in done:continue
            done.add(ident)
            key=f'{fi.doc_type.value}:TOTAL#{tid}:{len(done)}'
            out.append(_fact('table_total',key,'printed_total',target.text,_number(target.text),target.src))
            if members is None:
                continue  # missing diff is counted as not checked by the existing outcome layer
            refs=[]
            for k,c in enumerate(members):
                fld=f'part_{k}'
                out.append(_fact('table_total',key,fld,c.text,_number(c.text),c.src));refs.append(f'{key}|{fld}')
            total=round(sum(_number(c.text) for c in members),6)
            out.append(_fact('table_total',key,'computed_sum',' + '.join(c.text for c in members),total,
                             [c.src for c in members],Method.derived,refs))
            out.append(_fact('table_total',key,'diff',f'{target.text} - {total}',round(abs(_number(target.text)-total),6),
                             [target.src]+[c.src for c in members],Method.derived,[f'{key}|printed_total',f'{key}|computed_sum']))
    return out


def parse_economic_cost(fi):
    from .project_facts import texts
    out=[]
    for t in texts(fi):
        if not re.search(r'economic\s+analysis|economic\s+evaluation',t.text,re.I):continue
        for pattern in names.patterns('table.economic_capital'):
            for m in pattern.finditer(t.text):
                val=re.match(r'\s*(\d+(?:\.\d+)?)\s*(crores?|cr\.?|lakhs?|rs\.?)\b',t.text[m.end():],re.I)
                if not val:continue
                src=t.locate(val[1],m.group(0))
                if src is None:continue
                key=f'{fi.doc_type.value}:ECON@{t.group}:{m.start()}'
                amount=float(val[1])/_unit(val[2])
                out += [_fact('economic_cost',key,'amount_cr',val[1],amount,src),
                        _fact('economic_cost',key,'basis',val[1],m.group(0),src)]
    return out


def comparison_facts(facts, rtype, role):
    out=[]
    for key,r in _group(facts,rtype).items():
        if 'head' not in r or r['head'].value_norm not in ['forest_clearance','land_acquisition','utility']:
            continue
        label=r.get('label') or r.get('name') or r['head']
        for fld,val,evidence in [('head',r['head'].value_norm,r['head']),
                                 ('name',label.value_norm,label),('role',role,label),
                                 ('amount_cr',r['amount_cr'].value_norm,r['amount_cr'])]:
            srcfield=evidence.field
            out.append(_fact('cost_comparison',key+':compare',fld,evidence.value_raw,val,evidence.sources,
                             Method.derived,[f'{key}|{srcfield}']))
    return out


def parse_cost_batch(fi):
    from .summary import parse_cost_lines
    if fi.path.suffix.lower()=='.xlsx':
        lines=parse_workbook_cost_lines(fi)
        supporting=parse_subestimates(fi)
        out=lines+supporting+parse_materials(fi)+parse_workbook_features(fi)+parse_normative(fi)
        out+=comparison_facts(lines,'cost_line','abstract')+comparison_facts(supporting,'cost_subestimate','subestimate')
        for key,r in _group(lines,'cost_line').items():
            if r.get('head') and r['head'].value_norm=='total_project':
                for fld,val,f in [('amount_cr',r['amount_cr'].value_norm,r['amount_cr']),
                                  ('basis','financial total project cost',r['label'])]:
                    out.append(_fact('economic_cost',key+':economic',fld,f.value_raw,val,f.sources,
                                     Method.derived,[f'{key}|{f.field}']))
    else:
        lines=parse_cost_lines(fi);out=list(lines)
    return out+abstract_items(fi,lines)
