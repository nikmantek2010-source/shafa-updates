"""Read-only fixtures for the Avtorik and Shafa layouts. No credentials or user records."""
import json,subprocess,threading,tempfile,io
from unittest import TestCase
from unittest.mock import patch,MagicMock
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
from autoseller import cabinet,supply,site_run,queue_run,connect,shafa_listing,prefill
from autoseller.store import Stop, Store
from test_core import pix
CDN='https://backend.mydrop.com.ua/vendor/products/'
FILE='abcd90000.jpg'
ORIG=CDN+'uploads/'+FILE
THUMB=CDN+'thumbs/800/'+FILE+'.webp'
def product():
    return supply.avrow(supply.AVROOT+'/products/10101',['','Штаны котоновые Essentials Серые','100','1300','S - 0\nM - 1\nL - 2\nXL - 2'],THUMB)
def detail():
    return dict(images=[ORIG],tables=[[['Дроп. ціна:', '1 300 грн']],[['ВАРІАЦІЯ','НАЯВНІСТЬ','ЗАМОВИТИ'],['S','0',''],['M','1',''],['L','2',''],['XL','2','']]])
def card(i,t):return ['https://shafa.ua/uk/item/'+str(i)+'-demo',t]
def read(rows,**counts):
    return dict(items=rows,counts=list(dict(dict.fromkeys(cabinet.STATES,0),**counts).items()),blocked=False,pages=[])

class Guard(TestCase):
    def setUp(self):
        self.abort=threading.Event()
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
    def test_product(self):
        r=product()
        self.assertEqual(supply.check_av_detail(r,detail()),ORIG)
        self.assertEqual(r['sale'],1450)
        self.assertEqual(supply.screen(r)[1],dict(category='Штани',brand='Essentials',color='Сірий'))
        self.assertEqual(r['qty'],dict(S=0,M=1,L=2,XL=2))
    def test_recheck(self):
        for change in ['photo','variant','qty','price','ambiguous','missing','same_total','provider']:
            with self.subTest(change=change):
                d=detail()
                if change=='photo':d['images']=[THUMB,ORIG+'2']
                if change=='variant':d['tables'][1][1][0]='L'
                if change=='qty':d['tables'][1][3][1]='0'
                if change=='price':d['tables'][0][0][1]='1400 грн'
                if change=='ambiguous':d['tables']*=2
                if change=='missing':d['tables'][1].pop(1)
                if change=='same_total':d['tables'][1][1][1],d['tables'][1][2][1]='1','0'
                if change=='provider':d['images']=[ORIG.replace('mydrop.com.ua','example.org')]
                self.assertRaises(supply.Changed,supply.check_av_detail,product(),d)
    def test_telegram(self):
        raw=dict(id='8898',text='Худі Nike\nарт. 5654\nКолір: сірий\nРозміри: M, ХХL\nЗалишки:\nM - 1 шт\nXXL - 3 шт\nДроп: 905 грн',date=datetime.now(timezone.utc).isoformat(),photos=[])
        get=lambda:supply.post('tvoy_click_boutique',raw)['qty']
        self.assertEqual(get(),{'M':1,'XXL':3})
        raw['text']=raw['text'].replace('ХХL','L')
        self.assertEqual(get(),{})
    def test_WEBP(self):
        meta=connect.inspect_image(pix(fmt='WEBP'),self.path)
        self.assertEqual((self.path/meta['file']).read_bytes()[:8],b'\x89PNG\r\n\x1a\n')
        buf=io.BytesIO()
        Image.new('RGB',(600,600),'red').save(buf,'WEBP',save_all=True,append_images=[Image.new('RGB',(600,600),'blue')],duration=100)
        self.assertRaises(Stop,connect.inspect_image,buf.getvalue(),self.path)
    def test_no_new_submission_while_uncertain(self):
        s=Store(self.path,seed=False)
        self.addCleanup(s.close)
        with s.db:s.put('catalog_defaults',{'limit':1})
        self.assertEqual(queue_run.manual_limit(s),1)
        s.reserve('other','create','b',1)
        with self.assertRaisesRegex(Stop,'незавершённая'):s.reserve('another','create','a',10,evidence={'owner':'test'})
    def test_dom(self):
        script="""global.location=new URL('https://shafa.ua/uk/my/clothes/active')
        function node(link,innerText){return Object.assign(new URL(link,location),{innerText,closest:sel=>innerText==='Куртка синя'&&sel.includes('footer')?{}:null,querySelector:()=>null,getClientRects:()=>[1]})}
        const document={querySelector:()=>null,links:[node('/uk/my/clothes/active','Активні\\n1'),node('/uk/my/clothes/inactive','Деактивовані 10'),
          node('/uk/item/100005-demo','Заповнено на 76%'),node('/uk/item/100005-demo','Куртка синя'),node('/uk/my/clothes/active?page=2','2')]}
        process.stdout.write(JSON.stringify(("""+cabinet.READ+""")()))"""
        raw=json.loads(subprocess.check_output(['node','-e',script]))
        counts,batch=cabinet.unpack(raw)
        self.assertEqual(counts,dict(active=1,inactive=10))
        self.assertEqual(batch,{'100005':'Куртка синя'})
        disagreement=dict(raw,items=raw['items']+[card(100005,'Інший товар')])
        self.assertRaises(Stop,cabinet.unpack,disagreement)
        self.assertEqual(cabinet.page_number(raw['pages'][0],cabinet.ROOT+'/active'),2)
    def context(self,responses):
        ctx=MagicMock()
        pg=ctx.new_page.return_value
        def visit(url,**kw):
            pg.url=url
            return MagicMock(status=200)
        pg.goto.side_effect=visit
        pg.evaluate.side_effect=lambda js: responses[pg.url] if js==cabinet.READ else None
        return ctx,pg
    def test_live_counts_across_pages(self):
        a=cabinet.ROOT+'/active'
        b=cabinet.ROOT+'/inactive'
        c=dict(active=2,inactive=1)
        data={a:dict(read([card(100005,'Джинси MOM')],**c),pages=[a+'?page=2']),
              a+'?page=2':read([card(100006,'Худі чорне')],**c),
              b:read([card(100007,'Кардиган Ralph Lauren Синій')],**c)}
        ctx,pg=self.context(data)
        cnt,found=cabinet.scan(ctx,self.abort)
        self.assertEqual(len(found),3)
        self.assertIsNone(cabinet.conflict(product(),found))
        self.assertEqual(cabinet.conflict(dict(title='Кардиган Ralph Lauren Чорний'),found),('100007','inactive'))
        pg.close.assert_called_once()
        data[b]=read([],active=2,inactive=0)
        self.assertRaises(Stop,cabinet.scan,ctx,self.abort)
    def test_failure_before_commit(self):
        for payload in (read([],active=1),dict(read([]),blocked=True),read([card(100005,'')],active=1),dict(read([]),counts=[])):
            ctx,pg=self.context({cabinet.ROOT+'/active':payload})
            self.assertRaises(Stop,cabinet.scan,ctx,self.abort)
            pg.close.assert_called_once()
    def test_private_public_disagreement(self):
        ctx=MagicMock()
        pg=ctx.new_page.return_value
        pg.goto.return_value.status=200
        pg.url='https://shafa.ua/uk/member/demo'
        pg.evaluate.return_value=dict(total=1,items=[card(100005,['Худі'])])
        self.assertRaises(Stop,shafa_listing.storefront,ctx,'demo',snapshot=True,expected_ids={100006})
    def test_price_or_stock_changed_during_fill(self):
        d=site_run.Driver(MagicMock(),self.abort,MagicMock())
        job=dict(op='create',id='product',title='Брюки',owner='demo',av_row=product())
        with patch.object(d,'check_cabinet',return_value=set()),patch.object(shafa_listing,'storefront',return_value=(0,False)),patch.object(supply,'recheck_av',side_effect=supply.Changed('остаток')),patch.object(d,'evaluate') as ev:
            self.assertRaises(site_run.CardIssue,d.check_ready,job)
            ev.assert_not_called()

    def test_one_item_restart(self):
        from autoseller.control import Control
        from types import SimpleNamespace
        import time
        ctrl=Control(self.path)
        try:
            s=ctrl.store
            terms='Відправка після підтвердження.'
            with s.db:
                for k,v in [('catalog_defaults',dict(limit=1,terms=terms)),('shafa_owner','demo'),('checked_ads',True),('catalog_proof','demo')]:
                    s.put(k,v)
            row=product()
            gid=row['id']
            supply.persist(s,supply.AV,[row])
            meta=connect.inspect_image(pix(fmt='WEBP'),s.home/'photo')
            stamp=time.time()
            ctrl.selection=dict(id=gid,token=row['token'],files=[meta],stamp=stamp)
            req=dict(supply.automatic_fields(row),id=gid,key=row['key'],owner='demo',token=row['token'],stamp=stamp,
                     terms=terms,author=False,confirm=True,images=[0],used=0,limit=1,send=True)
            data=supply.one_request(ctrl,req)
            sent=[]
            def submit(j):
                self.assertTrue(s.pending(gid))
                self.assertEqual(int(j['price']),1450)
                self.assertEqual(j['units'],dict(M=1,L=2,XL=2))
                self.assertEqual(j['brand'],'Essentials')
                self.assertEqual(j['category'],'Брюки')
                self.assertEqual(j['av_row']['id'],gid)
                self.assertTrue(j['photos'][0][2])
                sent.append(j)
                return True
            driver=SimpleNamespace(prepare=lambda j:None, check_ready=lambda j:None,commit=submit,
                  result=lambda j:dict(url='https://shafa.ua/uk/item/1000901',ids=['1000901'],title=j['title'],sellers=['demo'],
                  colors=[j['color']],categories=[j['category']],sizes=j['sizes'],prices=[1450],active=True,description=j['description'],
                  photo_count=1,brand=j['brand'],condition='Новий',quantity=5))
            with patch.object(supply,'sync',side_effect=lambda c,b:supply.persist(s,supply.AV,[row])),patch.object(site_run,'Driver',return_value=driver):
                supply.send_one(ctrl,data)
                self.assertEqual(s.ad(gid)['id'],'1000901')
                self.assertEqual(s.counts(),(1,1))
                self.assertRaises(Stop,supply.send_one,ctrl,data)
                self.assertEqual(len(sent),1)
        finally:ctrl.close()
        s=Store(self.path,seed=False)
        self.addCleanup(s.close)
        self.assertEqual(s.ad(gid)['id'],'1000901')
        self.assertEqual(s.counts(),(1,1))
        self.assertEqual(s.db.execute("pragma quick_check").fetchone()[0],"ok")

    def test_persistent_profile_separate_from_permission(self):
        from autoseller.control import Control
        ctrl=Control(self.path)
        try:
            self.assertIsNone(ctrl.edge.profile)
            with patch.object(supply,'one_request',side_effect=Stop('invalid')):
                self.assertRaises(Stop,ctrl.api,'supply_once',dict(keepLogin=True))
            self.assertIsNone(ctrl.edge.profile)
            with patch.object(supply,'one_request',return_value={}),patch.object(ctrl,'enqueue',return_value={}):
                ctrl.api('supply_once',dict(keepLogin=True))
                self.assertEqual(ctrl.edge.profile,self.path/'edge-shafa')
        finally:ctrl.close()
        ctrl=Control(self.path)
        try:
            self.assertEqual(ctrl.edge.profile,self.path/'edge-shafa')
            self.assertFalse(ctrl.supply_watch)
            self.assertFalse(ctrl.catalog_policy)
            self.assertFalse(ctrl.running)
            with patch.object(supply,'one_request',return_value={}),patch.object(ctrl,'enqueue',return_value={}):
                ctrl.api('supply_once',dict(keepLogin=False))
                self.assertIsNone(ctrl.edge.profile)
        finally:ctrl.close()

class BrandLookup(TestCase):
    def setUp(self):
        self.page=MagicMock(url='https://shafa.ua/uk/new')
        self.abort=threading.Event()
        self.box=self.page.locator.return_value
        self.box.count.return_value=1
        self.box.input_value.return_value=''
        self.option=self.box.and_.return_value
        self.option.count.return_value=1
    def act(self,op):
        return prefill._native_brand(self.page,self.abort,dict(status=op,label='essentials'),'test','Essentials')
    def test_real_input_readback(self):
        self.assertEqual(self.act('fillBrand')['status'],'pendingBrand')
        self.box.fill.assert_called_once_with('Essentials',timeout=2000)
        self.assertEqual(self.act('clickBrand')['status'],'changed')
        match=self.page.get_by_role.call_args.kwargs['name']
        self.assertTrue(match.fullmatch('Essentials'))
        for label in ('Liv Essentials','Pretty Essentials','Essentials kids','ESSENTIALS 2'):
            self.assertFalse(match.fullmatch(label))
        self.option.click.assert_called_once()
    def test_option_replaced(self):
        for n in [0,2]:
            self.option.count.return_value=n
            self.assertEqual(self.act('clickBrand')['reason'],'option_changed')
        self.option.click.assert_not_called()
    def test_stops(self):
        self.box.input_value.return_value='Polo'
        self.assertEqual(self.act('fillBrand')['reason'],'box_changed')
        self.box.fill.assert_not_called()
        self.option.click.side_effect=TimeoutError
        self.assertEqual(self.act('clickBrand')['reason'],'click_unconfirmed')
        self.abort.set()
        self.assertRaises(Stop,self.act,'clickBrand')
        self.option.click.assert_called_once()
        self.abort.clear()
        self.page.url='https://example.org/uk/new'
        self.assertRaises(Stop,self.act,'fillBrand')
