"""Regression checks for failure modes observed on the actual KBO pages."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location('kbo_collection',Path(__file__).parents[1]/'scripts/collect_kbo_records.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

def test_monthly_total_does_not_replace_daily_headers():
    source='''<table><tr><th>일자</th><th>H</th></tr>
    <tr><td>03.28</td><td>2</td></tr>
    <tr><th>합계</th><td>2</td></tr></table>'''
    headers,rows=module.tables(source)[0]
    assert headers==['일자','H']
    assert rows[0][0]==['03.28','2']

def test_five_link_pager_block_is_not_end_of_records():
    class Fake:
        def page(self,category,year,series,page,previous):
            count=30 if page<=5 else 1
            rows=''.join(f'<tr><td><a href="Basic.aspx?playerId={page*100+i}">선수{i}</a></td><td>1</td></tr>' for i in range(count))
            pager=''.join(f'<a id="ucPager_btnNo{i}">{i}</a>' for i in (range(1,6) if page<=5 else [6]))
            if page<=5:pager+='<a id="ucPager_btnNext">다음</a>'
            return '<table><tr><th>선수명</th><th>G</th></tr>'+rows+'</table>'+pager
    rows,pages=module.Collector.season(Fake(),'hitting_basic1',2026,0)
    assert len(rows)==151
    assert pages==6

def test_repeated_page_is_rejected_instead_of_inflating_records():
    import pytest
    class Fake:
        def page(self,*args):
            rows=''.join(f'<tr><td><a href="Basic.aspx?playerId={i}">선수</a></td></tr>' for i in range(30))
            return '<table><tr><th>선수명</th></tr>'+rows+'</table><a id="ucPager_btnNext">다음</a>'
    with pytest.raises(RuntimeError,match='Repeated page'):
        module.Collector.season(Fake(),'hitting_basic1',2026,0)

def test_modern_postseason_response_is_not_accepted_on_selector_echo_alone():
    import pytest
    with pytest.raises(RuntimeError,match='regular-season rows'):
        module.Collector.page(object(),'hitting_basic1',2026,7,1)

def test_regular_season_sized_rows_are_rejected_in_postseason():
    import pytest
    class Fake:
        def page(self,*args):
            return '<table><tr><th>선수명</th><th>G</th></tr><tr><td><a href="Basic.aspx?playerId=123">선수</a></td><td>144</td></tr></table>'
    with pytest.raises(RuntimeError,match='Implausible postseason'):
        module.Collector.season(Fake(),'hitting_legacy',2026,7)

def test_repeated_natural_key_is_not_silently_deduplicated():
    import pytest
    class Fake:
        def page(self,*args):
            row='<tr><td><a href="Basic.aspx?playerId=123">선수</a></td><td>1루수</td></tr>'
            return '<table><tr><th>선수명</th><th>POS</th></tr>'+row+row+'</table>'
    with pytest.raises(RuntimeError,match='Duplicate natural keys'):
        module.Collector.season(Fake(),'fielding',2026,0)
