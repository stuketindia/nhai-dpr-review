"""Batch 5: real cost workbook evidence, rule behavior and name recovery."""
import pytest
from conftest import find
from variants import rename_sheets, rename_workbook_labels, rename_deck_cells
from dpr_ingest import names
from dpr_ingest.inventory import inspect
from dpr_ingest.models import Verification as V
from dpr_ingest.parsers import cost_batch as cost
from dpr_ingest.parsers.summary import parse_cost_lines
from dpr_ingest.verify import VerifyContext
from dpr_ingest.pipeline import verify_all
from rulehelp import SETTINGS, add, store


def recs(facts, rtype):
    out = {}
    for f in facts:
        if f.record_type == rtype:
            out.setdefault(f.record_key, {})[f.field] = f
    return list(out.values())


def values(rows, key):
    return {r[key].value_norm: r for r in rows if key in r}


def verified(facts, fi):
    checked = verify_all(facts, VerifyContext(paths={fi.file_id: fi.path}))
    assert checked
    bad = [(f.record_key, f.field, f.reason) for f in checked if f.verification != V.verified]
    assert not bad, bad[:10]


@pytest.fixture(scope="module")
def workbook(sample):
    return inspect(find(sample, 'Cost Estimate*.xlsx'))


@pytest.fixture(scope="module")
def deck(sample):
    return inspect(find(sample, 'PATSC PPT*.pptx'))


@pytest.fixture(scope="module")
def mr(sample):
    return inspect(find(sample, '*Main Report*.pdf'))


def test_real_recap_final_block_and_first_current_amount(workbook):
    facts = cost.parse_workbook_cost_lines(workbook)
    rows = recs(facts, 'cost_line')
    refs, heads = values(rows, 'ref'), values(rows, 'head')
    for ref, val in {'(A)':840.3532682163151, '(B)':991.6168564952518,
                     'iii':8.295835704984178, '(C)':1064.3407686767255,
                     'vi':42.01766341081576, '(D)':83.61515018752335}.items():
        assert refs[ref]['amount_cr'].value_norm == pytest.approx(val)
        assert sum(bool(r.get('ref')) and r['ref'].value_norm == ref for r in rows) == 1
    assert heads['gss']['amount_cr'].value_norm == pytest.approx(66.774914814)
    assert heads['bus_bay']['amount_cr'].value_norm == pytest.approx(.9010982)
    assert heads['total_civil']['amount_cr'].value_norm == pytest.approx(790.0795909508741)
    assert heads['labour_cess']['amount_cr'].value_norm == pytest.approx(7.9007959095)
    assert heads['utility']['amount_cr'].value_norm == pytest.approx(42.3728813559)
    assert 'head' not in refs['(A)'] # mentioning utility/cess does not make a subtotal another utility line
    assert heads['total_project']['amount_cr'].sources[0].cell == 'C45'
    assert refs['iii']['expected_cr'].value_norm == pytest.approx(8.8237093163)
    assert refs['(C)']['expected_cr'].value_norm == pytest.approx(913.0771803978)
    assert refs['iii']['excess_cr'].value_norm > .5
    assert refs['(C)']['excess_cr'].value_norm > 150
    assert refs['vi']['rate_pct'].value_norm == 2.5
    assert refs['vi']['base'].value_norm == '(A)'
    verified(facts, workbook)


def test_real_supporting_totals_and_land(workbook):
    facts = cost.parse_subestimates(workbook)
    rows = values(recs(facts, 'cost_subestimate'), 'head')
    assert rows['forest_clearance']['amount_cr'].value_norm == pytest.approx(35.125398)
    assert rows['land_acquisition']['amount_cr'].value_norm == pytest.approx(52.692655)
    assert rows['utility']['amount_cr'].value_norm == 10
    assert rows['utility']['amount_cr'].sources[0].cell == 'F77'
    land = values(recs(facts, 'land_area'), 'kind')
    assert land['forest_reserved']['area_ha'].value_norm == 62.76
    assert land['forest_protected']['area_ha'].value_norm == 43.6806
    assert land['private']['area_ha'].value_norm == 68.222
    verified(facts, workbook)


def test_real_reserved_and_protected_diversion_prose(mr):
    from dpr_ingest.parsers.project_facts import parse_land
    facts = parse_land(mr)
    land = values(recs(facts, 'land_area'), 'kind')
    assert land['forest_reserved']['area_ha'].value_norm == 45.2631
    assert land['forest_protected']['area_ha'].value_norm == 35.3848
    verified(facts, mr)


def test_normative_range_only_where_stated(workbook, deck):
    assert cost.parse_normative(workbook) == []
    facts = cost.parse_normative(deck)
    row = recs(facts, 'normative_cost')[0]
    assert [row[f].value_norm for f in ['lower_pct','upper_pct','adopted_pct','outside_pct']] == [10,15,10,0]
    assert row['adopted_pct'].sources[0].slide == 35
    verified(facts, deck)


def test_zero_old_escalation_is_observation_not_active(workbook):
    facts = cost.parse_workbook_cost_lines(workbook)
    statements = recs(facts, 'escalation_statement')
    assert sorted((r['rate_pct'].value_norm,r['amount_cr'].value_norm) for r in statements) == \
        [(2.5,pytest.approx(42.0176634108)),(5,0)]
    summary = recs(facts, 'escalation_summary')[0]
    assert summary['distinct_rates'].value_norm == 1
    verified(facts, workbook)


def test_material_quantities_are_not_rates_concrete_or_gfrp(workbook):
    facts = cost.parse_materials(workbook)
    rows = recs(facts, 'material_qty')
    assert {r['material'].value_norm for r in rows} == {'steel'}
    assert any(r['qty'].value_norm == 2710.125 and r['unit'].value_norm.lower() == 'mt' for r in rows)
    assert not any('GFRP' in r['material'].value_raw for r in rows)
    verified(facts, workbook)


def test_junction_count_column_is_not_length(workbook):
    facts = cost.parse_workbook_features(workbook)
    rows = values(recs(facts, 'feature_count'), 'kind')
    assert rows['major_junction']['count'].value_norm == 5
    assert rows['minor_junction']['count'].value_norm == 129
    assert rows['major_junction']['count'].sources[0].cell == 'U3'
    verified(facts, workbook)


def test_pptx_totals_include_first_land_row_and_traffic(deck):
    facts = cost.parse_pptx_table_totals(deck)
    rows = recs(facts, 'table_total')
    land = [r for r in rows if r['printed_total'].sources[0].slide == 12]
    assert len(land) >= 3
    assert any(r['printed_total'].value_norm == 291.9575 for r in land)
    grand = [r for r in land if r['printed_total'].value_norm == 291.9575]
    assert all(r['diff'].value_norm < .001 for r in grand)
    district = [r for r in land if r['printed_total'].value_norm in [222.5498,69.4077]]
    assert len(district)==2 and all('diff' not in r for r in district)
    assert any(r['printed_total'].sources[0].slide == 8 for r in rows)
    verified(facts, deck)


def test_cost_streams_are_not_an_explicit_capital_cost(mr):
    assert cost.parse_economic_cost(mr) == []


def test_existing_abstract_gets_stated_rate_and_base(deck):
    facts = parse_cost_lines(deck)
    refs = values(recs(facts, 'cost_line'), 'ref')
    assert refs['iii']['rate_pct'].value_norm == 1.5
    assert refs['iii']['base'].value_norm == 'debt:70%*(A)'
    assert refs['vi']['rate_pct'].value_norm == 2.5
    verified(facts, deck)


@pytest.mark.parametrize('rid,link_type,rtype,field,extra,a,b', [
    ('COST-MR-WORKBOOK','cost_line','cost_line','amount_cr',{'head':'bus_bay'},.7884312,.9010982),
    ('COST-PATSC-WORKBOOK','cost_line','cost_line','amount_cr',{'head':'bus_bay'},.90,.95),
    ('COST-RATE-MATCH','cost_line','cost_line','rate_pct',{'ref':'vi'},2.5,5),
    ('LAND-WORKBOOK-MR','land','land_area','area_ha',{'kind':'forest_reserved','name':'reserved forest'},45.2631,62.76),
    ('SUM-FEATURES-WORKBOOK','feature','feature_count','count',{'kind':'major_junction','name':'major junctions'},3,5),
])
def test_new_link_rules_flag_disagreement(tmp_path,rid,link_type,rtype,field,extra,a,b):
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.rules.checks import check_match
    from dpr_ingest.link import link_all
    r = next(r for r in load_catalogue() if r.rule_id == rid)
    st = store(tmp_path)
    doc = 'presentation' if rid == 'COST-PATSC-WORKBOOK' else 'main_report'
    add(st,doc,'a',rtype,**extra,**{field:a})
    add(st,'cost_estimate','b',rtype,**extra,**{field:b})
    st.build_flat_tables();link_all(st)
    hits = check_match(r,st,SETTINGS)
    assert hits and hits[0].fact_ids


@pytest.mark.parametrize('key,parser,old', [
    ('sheet.cost_recap',cost.parse_workbook_cost_lines,'RECAP (HAM)'),
    ('sheet.cost_land',cost.parse_subestimates,'Forest-LA'),
    ('sheet.cost_utility',cost.parse_subestimates,'UTILITY'),
    ('sheet.cost_junction',cost.parse_workbook_features,'Summ-Junction'),
])
def test_renamed_source_keeps_title_detection(workbook,tmp_path,key,parser,old):
    # A tab rename alone is harmless: semantic titles still identify the content.
    fi=inspect(rename_sheets(workbook.path,tmp_path/workbook.name,{old:'Alternative schedule'}))
    assert parser(fi)


def test_unsupported_cess_rate_stays_disabled():
    from dpr_ingest.rules.model import load_catalogue
    r=next(r for r in load_catalogue() if r.rule_id=='COST-LABOUR-CESS')
    assert not r.enabled and 'limits to confirm' in r.clause.lower()


@pytest.mark.parametrize('key,parser,old,title,record_type,field,want',[
    ('sheet.cost_recap',cost.parse_workbook_cost_lines,'RECAP (HAM)','RECAPULATION SHEET (HAM)','cost_line','head','total_project'),
    ('sheet.cost_utility',cost.parse_subestimates,'UTILITY','Sub Estimate No. 17 : Cost of Utility Shifting (Govt. Utilities)','cost_subestimate','head','utility'),
    ('sheet.cost_land',cost.parse_subestimates,'Forest-LA','COST FOR FOREST CLEARANCE & COMPULSARY AFFORESTATION','cost_subestimate','head','land_acquisition'),
    ('sheet.cost_junction',cost.parse_workbook_features,'Summ-Junction','List of Junctions','feature_count','kind','major_junction'),
])
def test_unknown_sheet_and_title_need_an_alias(workbook,tmp_path,key,parser,old,title,record_type,field,want):
    renamed=rename_sheets(workbook.path,tmp_path/'tabs.xlsx',{old:'Unfamiliar register'})
    changes={title:'Unfamiliar register title'}
    if key=='sheet.cost_recap':
        changes['RECAPULATION SHEET (EPC)']='Alternative register title'
    path=rename_workbook_labels(renamed,tmp_path/workbook.name,changes)
    fi=inspect(path)
    assert not any(f.record_type==record_type and f.field==field and f.value_norm==want for f in parser(fi))
    from dpr_ingest.recovery import missing
    assert key in {e.key for e in missing(fi,parser(fi))}
    with names.using({key:['Unfamiliar register']}):
        facts=parser(fi)
    assert any(f.record_type==record_type and f.field==field and f.value_norm==want for f in facts)
    verified(facts,fi)


def test_unknown_amount_heading_recovers_via_agent(workbook,tmp_path):
    path=rename_workbook_labels(workbook.path,tmp_path/workbook.name,
                                {'Amount (Rs.)':'Current money (Rs.)','Amount \n(Rs. Cr.)':'Current money (Rs. Cr.)'})
    fi=inspect(path)
    assert not cost.parse_workbook_cost_lines(fi)
    from dpr_ingest.recovery import recover
    class Model:
        def ask_json(self,prompt):
            if 'money column' not in prompt:return {'candidate':None}
            for line in prompt.splitlines():
                if line.startswith('[') and '] Current money (Rs.) |' in line:
                    return {'candidate':int(line[1:].split(']')[0]),'reason':'the current amount column'}
            return {'candidate':None}
    facts,suggestions=recover(fi,[],Model(),VerifyContext(paths={fi.file_id:fi.path}),tmp_path/'cache')
    assert recs(facts,'cost_line')
    assert all(f.verification==V.needs_check and f.reason.startswith('via_alias:') for f in facts)
    assert any(s['key']=='table.cost_amount_header' and s['status']=='suggested' for s in suggestions)


def test_normative_adopted_heading_alias(deck,tmp_path):
    from pptx import Presentation
    prs=Presentation(str(deck.path))
    old=next(c.text for s in prs.slides for sh in s.shapes if getattr(sh,'has_table',False)
             for r in sh.table.rows for c in r.cells if 'Normative Cost has been considered' in c.text)
    fi=inspect(rename_deck_cells(deck.path,tmp_path/deck.name,{old:'Miscellaneous allowance adopted 10%'}))
    assert not cost.parse_normative(fi)
    with names.using({'table.normative_adopted':['Miscellaneous allowance adopted']}):
        facts=cost.parse_normative(fi)
    assert recs(facts,'normative_cost')[0]['adopted_pct'].value_norm==10
    verified(facts,fi)


@pytest.mark.parametrize('rid,kind,docs',[
    ('COST-HAS-LA','cost_land',['main_report','presentation']),
    ('COST-HAS-UTILITY','cost_utility',['main_report','presentation']),
    ('COST-HAS-ENV','cost_environment',['main_report','presentation']),
    ('COST-ESCALATION','cost_escalation',['main_report','presentation','cost_estimate']),
    ('BOQ-MATERIALS','material_steel',['cost_estimate']),
])
def test_presence_rules_distinguish_missing_item_and_missing_document(tmp_path,rid,kind,docs):
    from dpr_ingest.models import Chunk
    from dpr_ingest.rules.checks import check_required_item
    from dpr_ingest.rules.outcome import outcome
    from dpr_ingest.rules.model import load_catalogue
    st=store(tmp_path);r=next(r for r in load_catalogue() if r.rule_id==rid)
    for doc in docs:
        st.add_file(doc,'unused.pdf',f'{doc}.pdf',doc,doc,1,1)
        st.add_chunk(Chunk(file_id=doc,page=1,text='A readable source document'))
    st.build_flat_tables()
    hits=check_required_item(r,st,SETTINGS)
    assert hits and {h.values['doc_label'] for h in hits}
    assert outcome(r,st,SETTINGS,len(hits))['confidence'] != 'red'
    for doc in docs:
        for k in r.params['kinds']:
            add(st,doc,f'{doc}:{k}','report_item',kind=k,found='yes')
    st.build_flat_tables()
    assert not check_required_item(r,st,SETTINGS)
    st.db.execute('DELETE FROM chunks WHERE file_id=?',(docs[-1],))
    # For this synthetic PDF, presence facts alone do not make an unreadable file readable.
    assert outcome(r,st,SETTINGS,0)['confidence']=='red'


@pytest.mark.parametrize('rid,rtype,field,value',[
    ('COST-NORMATIVE-RANGE','normative_cost','outside_pct',2),
    ('COST-ESCALATION-ONE','escalation_summary','distinct_rates',2),
])
def test_threshold_rules_use_document_statements(tmp_path,rid,rtype,field,value):
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.rules.checks import check_threshold
    st=store(tmp_path);r=next(r for r in load_catalogue() if r.rule_id==rid)
    add(st,'presentation','bad',rtype,**{field:value})
    st.build_flat_tables()
    assert len(check_threshold(r,st,SETTINGS))==1


def test_supporting_and_economic_links_and_missing_sources(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.checks import check_match
    from dpr_ingest.rules.outcome import outcome
    from dpr_ingest.rules.model import load_catalogue
    cat={r.rule_id:r for r in load_catalogue()};st=store(tmp_path)
    add(st,'cost_estimate','sub','cost_comparison',head='utility',role='subestimate',name='utility shifting',amount_cr=10)
    add(st,'cost_estimate','abstract','cost_comparison',head='utility',role='abstract',name='utility shifting',amount_cr=42)
    add(st,'cost_estimate','financial','economic_cost',amount_cr=900,basis='financial')
    st.build_flat_tables();link_all(st)
    r=cat['COST-SUBEST-MATCH']
    assert len(check_match(r,st,SETTINGS))==1
    assert check_match(r,st,SETTINGS)[0].values['cost_name']=='utility'
    assert outcome(r,st,SETTINGS,1)['confidence']=='orange' # other expected heads are absent
    r=cat['ECON-COST']
    assert outcome(r,st,SETTINGS,0)['confidence']=='red'
    add(st,'main_report','economic','economic_cost',amount_cr=810,basis='economic')
    st.build_flat_tables();link_all(st)
    assert len(check_match(r,st,SETTINGS))==1


def test_unknown_final_block_marker_is_not_mixed_with_old_layout(workbook,tmp_path):
    fi=inspect(rename_workbook_labels(workbook.path,tmp_path/workbook.name,
                                     {'Labour Cess @ 1%':'Construction workers levy @ 1%'}))
    assert cost.parse_workbook_cost_lines(fi)==[]
    with names.using({'table.cost_labour':['Construction workers levy']}):
        facts=cost.parse_workbook_cost_lines(fi)
    rows=values(recs(facts,'cost_line'),'ref')
    assert rows['iii']['amount_cr'].value_norm==pytest.approx(8.295835705)
    verified(facts,fi)


def test_materials_after_blank_rows_and_shifted_columns(tmp_path):
    from openpyxl import Workbook
    wb=Workbook();ws=wb.active;ws.title='Materials'
    ws['AO49']='Description';ws['AP49']='Quantity';ws['AQ49']='Unit'
    ws['AO50']='Cement';ws['AP50']=100;ws['AQ50']='MT'
    path=tmp_path/'Cost Estimate.xlsx';wb.save(path);wb.close()
    fi=inspect(path)
    facts=cost.parse_materials(fi)
    r=recs(facts,'material_qty')[0]
    assert r['qty'].value_norm==100 and r['qty'].sources[0].cell=='AP50'
    verified(facts,fi)


def test_junction_counts_require_a_header_or_count_formula(tmp_path):
    from openpyxl import Workbook
    wb=Workbook();ws=wb.active;ws['A1']='List of Junctions'
    ws['C3']='Major';ws['D3']=150;ws['E3']=5
    path=tmp_path/'Cost Estimate.xlsx';wb.save(path);wb.close()
    assert cost.parse_workbook_features(inspect(path))==[]


def test_zero_active_escalation_still_states_a_rate(workbook):
    facts=cost.parse_workbook_cost_lines(workbook)
    adjusted=[f.model_copy(update={'value_norm':0}) if f.record_type=='cost_line' and f.field=='amount_cr'
              else f for f in facts]
    items=cost.abstract_items(workbook,adjusted)
    assert any(f.field=='kind' and f.value_norm=='cost_escalation' for f in items)
    zero_rate=[f.model_copy(update={'value_norm':0}) if f.record_type=='escalation_statement' and f.field=='rate_pct'
               else f for f in facts]
    assert recs(cost.escalation_summary(workbook,zero_rate),'escalation_summary')[0]['distinct_rates'].value_norm==0


def test_agent_can_recover_a_late_sheet_and_its_comparison(workbook,tmp_path):
    from dpr_ingest.recovery import candidates,recover
    renamed=rename_sheets(workbook.path,tmp_path/'tabs.xlsx',{'UTILITY':'Unfamiliar utilities register'})
    path=rename_workbook_labels(renamed,tmp_path/workbook.name,
        {'Sub Estimate No. 17 : Cost of Utility Shifting (Govt. Utilities)':'Relocation register'})
    fi=inspect(path);facts=cost.parse_cost_batch(fi)
    assert not any(r['head'].value_norm=='utility' for r in recs(facts,'cost_subestimate'))
    cands=candidates(fi,'sheet.cost_utility')
    assert any(c['label']=='Unfamiliar utilities register' for c in cands)
    class Model:
        def ask_json(self,prompt):
            if 'the detailed utility shifting sub-estimate' not in prompt:return {'candidate':None}
            for line in prompt.splitlines():
                if line.startswith('[') and '] Unfamiliar utilities register |' in line:
                    return {'candidate':int(line[1:].split(']')[0]),'reason':'the utilities register'}
            return {'candidate':None}
    found,_=recover(fi,facts,Model(),VerifyContext(paths={fi.file_id:fi.path}),tmp_path/'cache')
    assert any(r['head'].value_norm=='utility' and r['amount_cr'].value_norm==10
               for r in recs(found,'cost_subestimate'))
    assert any(r['head'].value_norm=='utility' and r['role'].value_norm=='subestimate'
               for r in recs(found,'cost_comparison'))
    assert all(f.verification==V.needs_check for f in found)


def test_rate_coverage_requires_all_documents_and_both_fields(tmp_path):
    from dpr_ingest.link import link_all
    from dpr_ingest.rules.model import load_catalogue
    from dpr_ingest.rules.outcome import outcome
    st=store(tmp_path)
    r=next(r for r in load_catalogue() if r.rule_id=='COST-RATE-MATCH')
    for doc in ['main_report','presentation','cost_estimate']:
        add(st,doc,doc,'cost_line',ref='vi',rate_pct=2.5,**({} if doc=='presentation' else {'base':'(A)'}))
    st.build_flat_tables();link_all(st)
    assert outcome(r,st,SETTINGS,0)['confidence']=='orange'
    st.db.execute("DELETE FROM cost_lines WHERE doc_type='presentation'")
    assert outcome(r,st,SETTINGS,0)['confidence']=='red'
