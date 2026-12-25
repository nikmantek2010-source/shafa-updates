"""Publisher lifecycle and real-world HTML shapes. Never contact a seller session."""
from unittest import TestCase
from unittest.mock import patch,MagicMock
import tempfile,os
from pathlib import Path
from autoseller import supply as f,shafa_listing as listing,queue_run,catalog_run,connect,site_run
from autoseller.control import Control
from autoseller.store import Stop
from test_core import pix
from types import SimpleNamespace
from playwright.sync_api import sync_playwright
from datetime import datetime,timezone

def row(num,stock='M - 1'):
    return f.avrow(f.AVROOT+'/products/'+str(num),['','Худі Nike сірий',str(num),'905',stock],
        'https://backend.mydrop.com.ua/vendor/products/uploads/'+str(num)+'.jpg')

class Restart(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.start()
        self.addCleanup(lambda:self.ctrl.close())
        with self.s.db:
            for key,val in [('catalog_defaults',{'limit':1,'terms':'Доставка поштою.'}),('shafa_owner','demo'),('checked_ads',True),('catalog_proof','demo')]:
                self.s.put(key,val)
        self.req=dict(keys=[f.AV],send=True,watch=True,resume=True,new=True,daily=1)
        self.old=row(200)
        f.persist(self.s,f.AV,[self.old])
    def start(self):
        self.ctrl=Control(str(self.home))
        self.s=self.ctrl.store
    def arm(self,**kw):
        with patch.object(self.ctrl,'enqueue',return_value={}):
            self.ctrl.api('supply_sync',dict(self.req,**kw))
        return self.ctrl.supply_watch['policy']
    def test_lower_id_survives_restart_and_cap(self):
        self.arm()
        self.ctrl.close()
        self.start()
        fresh=row(110)
        f.persist(self.s,f.AV,[self.old,fresh])
        policy=self.ctrl.supply_watch['policy']
        with self.s.db:
            todo,linked,skips=f.recon.plan(self.s,policy)
        self.assertEqual([pair[1]['id'] for pair in todo],[fresh['id']])
        self.assertEqual(sum(skips.values()),1)
        with self.s.db:
            self.s.put('catalog_defaults',dict(limit=1,terms='Доставка поштою.'))
        self.ctrl.api('stop',{})
        self.assertIsNone(self.s.get('supplier_resume'))
        self.assertTrue(f.recon.includes(self.arm(),fresh))
        self.assertFalse(f.recon.includes(self.arm(),self.old))
    def test_stale_and_missing_stock_never_authorize(self):
        p=self.arm(backfill=True)
        f.persist(self.s,f.AV,[row(201,'XL - 0'),row(202,'M'),self.old])
        with self.s.db:
            todo,_,skips=f.recon.plan(self.s,p)
        self.assertEqual(len(todo),1)
        self.assertEqual(skips['остатки'],2)
        f.failure(self.s,f.AV,'No connection')
        with self.s.db:self.assertFalse(f.recon.plan(self.s,p)[0])
        with self.assertRaises(Stop):f.persist(self.s,f.AV,[self.old,self.old])
    def test_crash_after_reservation_only_restores_reads(self):
        self.arm(backfill=True)
        self.s.reserve(self.old['id'],'create','seal',1)
        self.ctrl.close()
        self.start()
        self.assertEqual(self.s.pending(self.old['id'])['status'],'uncertain')
        self.assertFalse(self.ctrl.supply_watch['send'])
        self.assertRaises(Stop,self.arm,backfill=True)
    def test_switching_owner_disarms(self):
        self.arm()
        with self.s.db:self.s.put('shafa_owner','demo2')
        self.assertFalse(f.recon.restore(self.s)['send'])
    def test_restart_needs_consent(self):
        self.arm(resume=False)
        self.assertIsNone(f.recon.restore(self.s))
    def test_xml_restore(self):
        p=dict(owner='demo',limit=1,online=True,pricing=catalog_run.pricing_key(self.s.get('settings')))
        with self.s.db:
            self.s.put('catalog_resume',p)
            self.s.put('origin','remote')
        self.ctrl.close()
        with patch.object(connect.Secret,'has',return_value=True):self.start()
        self.assertTrue(self.ctrl.running)
        self.assertEqual(self.ctrl.catalog_policy,p)
        self.ctrl.api('pause',{})
        self.assertIsNone(self.s.get('catalog_resume'))
    def test_quota_and_verification(self):
        policy=self.arm(backfill=True)
        s=self.s
        f.persist(s,f.AV,[self.old,row(100)])
        photo=connect.inspect_image(pix(),s.home/'photo')
        clicks=[]
        driver=SimpleNamespace(prepare=lambda j:None,check_ready=lambda j:None,commit=lambda j:clicks.append(j['id']) or True,
            result=lambda j:dict(url='https://shafa.ua/uk/item/12345678',ids=['12345678'],title=j['title'],sellers=['demo'],
            colors=[j['color']],categories=[j['category']],sizes=j['sizes'],prices=[1055],active=True,description=j['description'],
            photo_count=1,brand=j['brand'],condition='Новий',quantity=1))
        with patch.object(f,'gallery',return_value=[photo]),patch.object(site_run,'Driver',return_value=driver):
            f.publish(self.ctrl,policy)
            self.assertEqual(s.get('last_supply_check')['created'],1)
            self.assertEqual(s.get('plan_'+row(100)['id'])['phase'],'deferred')
            f.publish(self.ctrl,policy)
            self.assertEqual(len(clicks),1)
            self.assertEqual(s.get('last_supply_check')['created'],0)
            self.assertEqual(s.ad(self.old['id'])['id'],'12345678')
    def test_photo_recompression(self):
        folder=self.s.home/'photo'
        files=[connect.inspect_image(pix(c,fmt),folder) for c,fmt in [('blue','PNG'),('blue','JPEG'),('red','JPEG')]]
        self.assertEqual(f.unique_photos(folder,files),[files[0],files[2]])

class Stock(TestCase):
    def test_ranges_and_aliases(self):
        self.assertEqual(f.stock('98–104 — 3 шт'),{'98-104':3})
        self.assertFalse(f.stock('XXL - 1\n2XL - 2'))
        self.assertFalse(f.stock('104–98 — 1 шт'))
        self.assertFalse(f.stock('98–104'))
        self.assertFalse(f.explicit_counts(dict(date='2024-01-01T10:00:00+02:00',text='Залишки:\nM - 3 шт')))
        self.assertEqual(f.explicit_counts(dict(date=datetime.now(timezone.utc).isoformat(),text='Залишки:\nM — 3 шт')),{'M':3})
    def test_zero_snapshot(self):
        j=dict.fromkeys(('title','price','description','category','sizes','owner','color','section','brand','state','units','identity'),'')
        self.assertEqual(queue_run.snapshot(dict(j,shop_before=0))['shop_before'],0)
        ctx=MagicMock();pg=ctx.new_page.return_value
        pg.goto.return_value.status=200;pg.url='https://shafa.ua/uk/member/demo'
        pg.evaluate.return_value=dict(total=0,items=[])
        self.assertEqual(listing.storefront(ctx,'demo',title='X',snapshot=True),(0,False))
        pg.evaluate.return_value=dict(total=2,items=[['https://shafa.ua/item/100000',['Y']]])
        self.assertRaises(Stop,listing.storefront,ctx,'demo',title='X',snapshot=True)
    def test_visible_item_data(self):
        with sync_playwright() as pw:
            br=pw.chromium.launch(executable_path=os.getenv('TEST_CHROME'))
            try:
                pg=br.new_page()
                url='https://shafa.ua/uk/item/12345678'
                raw="""<link rel="canonical" href="URL"><p>В наявності<span>6 шт</span></p><h1>Худі</h1><p>1055 грн</p>
                <h2>Опис</h2><p>Текст</p><h2>Характеристики</h2><ul>
                <li><p>Стан:</p><p>Новий</p></li>
                <li><p>Колір:</p><ul><li>Синій</li></ul></li><li><p>Розмір:</p><ul><li>M</li></ul></li>
                <li><p>Категорії:</p><ul><li>Худі</li></ul></li></ul>
                <script type="application/ld+json">{"@type":"Product","name":"Худі","url":"URL","image":["https://images.shafastatic.net/98765"],
                "brand":{"name":"Nike"},"offers":{"@type":"Offer","url":"URL","price":1055,"priceCurrency":"UAH","seller":{"name":"demo"},
                "availability":"https://schema.org/InStock","eligibleQuantity":{"value":6}}}</script>""".replace('URL',url)
                pg.route('**/*',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=raw))
                pg.goto(url)
                got=listing.extract(pg)
                want=dict(aid='12345678',title='Худі',seller='demo',price=1055,state='Новий',sizes=['M'],color='Синій',category='Худі',
                          units={'M':6},brand='Nike',description='Текст',digests=['abc'])
                listing.verify_fields(want,got)
                for changes in [dict(brand='Reebok'),dict(condition='Інший'),dict(photo_count=2),dict(quantity=0),dict(sellers=['other']),dict(prices=[900])]:
                    self.assertRaises(Stop,listing.verify_fields,want,dict(got,**changes))
                pg.evaluate("document.body.insertAdjacentHTML('beforeend','<h2>Продавець</h2><p>other</p>')")
                self.assertRaises(Stop,listing._extract,pg)
            finally:br.close()
    def test_browser_storefront(self):
        with sync_playwright() as pw:
            br=pw.chromium.launch(executable_path=os.getenv('TEST_CHROME'))
            try:
                ctx=br.new_context()
                page="""<h5>demo</h5><a href="/uk/member/demo">Мої товари <b>2</b></a>
                <a href="/uk/item/300000"><img alt="Худі"></a><a href="/uk/item/300000">Худі</a>
                <a href="/uk/item/300001">Кардиган</a>
                <aside><a href="/uk/item/900000">Джинси</a></aside>"""
                ctx.route("**/*",lambda r:r.fulfill(content_type="text/html; charset=utf-8",body=page))
                self.assertEqual(listing.storefront(ctx,"demo",title="Худі",snapshot=True),(300001,True))
                self.assertEqual(listing.storefront(ctx,"demo",title="Джинси",snapshot=True),(300001,False))
                self.assertEqual(listing.storefront(ctx,"demo",title="Кардиган"),'https://shafa.ua/uk/item/300001')
                page='<h5>demo</h5><a href="/uk/member/demo">Мої товари 0</a>'
                self.assertEqual(listing.storefront(ctx,"demo",title="Новий",snapshot=True),(0,False))
                r=row(100)
                a=r['pics'][0]
                b=a.replace('100.jpg','222.jpg')
                page=f"""<h2>{r['title']}</h2><div class="gallery"><img src="{a}"><img src="{b}"></div>
                    <div class="gallery"><img src="{a.replace('100','333')}"></div>"""
                self.assertEqual(f.detail(ctx.new_page(),r)['pics'],[a,b])
            finally:br.close()
    def test_history_checkpoint_is_not_new_stock(self):
        pg=MagicMock()
        def raw(num):
            return dict(id=str(num),date=datetime.now(timezone.utc).isoformat(),text='Худі Nike\nарт. 5654\nКолір: сірий\nЗалишки:\nM - 2 шт\nL - 1 шт\nДроп: 905 грн',photos=[])
        key='tvoy_click_boutique'
        prev=f.post(key,raw(101))
        cursor={}
        pg.evaluate.side_effect=[[raw(110)],[raw(99),raw(98)],[raw(12),raw(1)]]
        with patch.object(f,'open_public'):rows=f.telegram(pg,key,MagicMock(is_set=lambda:False),{prev['id']:prev},cursor)
        self.assertEqual(len(rows),5)
        self.assertEqual(cursor['before'],1)
        p=dict(since={key:101},initial={key:[prev['id']]})
        self.assertEqual([r['num'] for r in rows if f.recon.includes(p,r)],['110'])
        self.assertTrue(all(f.recon.includes(dict(p,backfill=True),r) for r in rows))
