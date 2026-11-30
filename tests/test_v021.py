import tempfile,unittest,re
from pathlib import Path
from html.parser import HTMLParser
import app,core,demo_data,product_studio,i18n,studio_ui,read_ui,publish_ui,help_ui

class Contract(HTMLParser):
    """Track form protocol, links, element structure; ignore labels/localized display values."""
    def __init__(self,markup):
        super().__init__(); self.tags=[];self.feed(markup)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in {"input","select","textarea","button","form","option","a","script","img","dialog","section"}:
            keep={"id","name","type","method","action","href","src","required","readonly","hidden","form","enctype","data-i"}
            vals={k:v for k,v in attrs.items() if k in keep}
            if tag=="option" or tag=="input" and attrs.get("type")=="hidden":
                vals["value"]=attrs.get("value")
            if tag=="a" and vals.get("href") is not None:
                # only language-independent routes; random form notes not compared
                vals["href"]=re.sub(r"TEST-[A-F0-9]{8}","TEST-ID",vals["href"])
            self.tags.append((tag,vals))

class DesktopLocalizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.sqlite3"
        demo_data.populate(self.path);product_studio.populate_demo(self.path)
        core.save_product(self.path,"X-KEEP","Ürün adı <img onerror=x>","0000123","TRY","10.25","3")
    def tearDown(self):i18n.set_language("tr")
    def pages(self):
        return [
            app.page(self.path,"fixed",view="catalog",demo=True),
            app.page(self.path,"fixed",view="finance",demo=True),
            studio_ui.render(self.path,"fixed",sku="DEMO-001",tab="info",demo=True),
            studio_ui.render(self.path,"fixed",sku="DEMO-001",tab="images",demo=True),
            studio_ui.render(self.path,"fixed",sku="DEMO-001",tab="prices",demo=True),
            studio_ui.render(self.path,"fixed",tab="bulk",demo=True),
            publish_ui.render(self.path,"fixed",demo=True),
            read_ui.render(self.path,"fixed",demo=True),
            help_ui.render("fixed",demo=True),
        ]
    def test_english_major_screens_and_user_data(self):
        i18n.set_language("en")
        pages=self.pages()
        for title,index in [("Central product catalog",0),("Payment amount comparison",1),("Product details",2),("Live crop preview",3),("Sales terms",4),("Bulk add products",5),("Bulk test session",6),("Channel data center",7),("Frequently asked questions",8)]:
            self.assertIn(title,pages[index])
        self.assertIn("Ürün adı &lt;img onerror=x&gt;",pages[0])
        self.assertIn('0000123',pages[0])
        self.assertIn("10.25 TRY",pages[0])
        self.assertNotIn("<img onerror=x>",pages[0])
    def test_all_30_show_clear_fallback_and_same_protocol(self):
        i18n.set_language("tr");baseline=Contract(app.page(self.path,"fixed",demo=True)).tags
        for code,locale in i18n.LOCALES.items():
            i18n.set_language(code)
            markup=app.page(self.path,"fixed",demo=True)
            self.assertIn('lang="'+code+'"',markup)
            if code!="tr":
                self.assertIn(locale["messages"]["partial"],markup)
                self.assertIn(f'lang="{i18n.detail_language()}" dir="{i18n.detail_direction()}"',markup)
            self.assertEqual(Contract(markup).tags,baseline,code)
    def test_english_and_turkish_form_contracts(self):
        i18n.set_language("tr");before=self.pages()
        i18n.set_language("en");after=self.pages()
        for a,b in zip(before,after):self.assertEqual(Contract(a).tags,Contract(b).tags)
    def test_exact_display_and_input_formats(self):
        for code,want in [("tr","-1234,56"),("en","-1234.56"),("de","-1234,56"),("ar","-١٢٣٤٫٥٦"),("fa","-۱۲۳۴٫۵۶"),("bn","-১২৩৪.৫৬")]:
            i18n.set_language(code)
            self.assertEqual(i18n.display_amount(-123456),want)
            self.assertEqual(core.amount(i18n.input_amount(123456)),123456)
            self.assertEqual(core.format_amount(123456),"1234,56")
    def test_static_dictionary_preserves_markup(self):
        canonical=lambda x:re.findall(r"<[^>]*>",re.sub(r'(aria-label|placeholder|title|alt)="[^"]*"',r'\1="TRANSLATED"',x))
        for mapping in [i18n.DETAIL_EN,*i18n.DETAIL_OVERLAYS.values()]:
            for tr,en in mapping.items():self.assertEqual(canonical(tr),canonical(en),tr[:100])
    def test_filipino_browser_alias(self):
        self.assertEqual(i18n.preferred("fil-PH"),"tl")
