"""Safe, add-only local product imports. No marketplace requests."""
import csv
import io
from pathlib import Path
from zipfile import ZipFile
import core

HEADERS = ("sku", "name", "barcode", "currency", "cost", "stock")
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
MAX_UNCOMPRESSED = 40 * 1024 * 1024

def read_csv(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("CSV dosyası UTF-8 olmalıdır.") from None
    if not text or "\x00" in text:
        raise ValueError("Geçersiz CSV.")
    first = text.splitlines()[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    except csv.Error as ex:
        raise ValueError(f"CSV biçimi hatalı: {ex}") from None

XLSX_SECURITY_ERROR = (
    "Excel güvenli XML desteği etkin değil. openpyxl ve defusedxml kurulu olmalı. "
    "README'deki kurulumu yapıp uygulamayı yeniden başlatın veya CSV kullanın."
)

def _safe_xlsx_backend():
    """Require openpyxl's actual protected streaming parser, not just installation."""
    try:
        import openpyxl
        from defusedxml import ElementTree as protected_xml
        from openpyxl.xml import functions as xml_functions
    except ImportError:
        raise ValueError(XLSX_SECURITY_ERROR) from None
    # openpyxl's documented defusedxml support can be disabled by an environment
    # setting, or be absent when openpyxl was imported before installation.
    if not openpyxl.DEFUSEDXML or xml_functions.iterparse is not protected_xml.iterparse:
        raise ValueError(XLSX_SECURITY_ERROR)
    return openpyxl

def read_xlsx(data):
    openpyxl = _safe_xlsx_backend()
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos)>1500 or sum(x.file_size for x in infos)>MAX_UNCOMPRESSED:
                raise ValueError("Excel dosyası güvenli açma sınırını aşıyor.")
            if any(x.flag_bits & 1 for x in infos):
                raise ValueError("Şifreli Excel desteklenmiyor.")
        try:
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
        except Exception as ex:
            raise ValueError("Geçerli bir XLSX dosyası açılamadı.") from ex
    except ValueError:
        raise
    except Exception as ex:
        raise ValueError("Geçerli bir XLSX dosyası açılamadı.") from ex
    try:
        if len(book.worksheets)!=1:
            raise ValueError("Excel dosyasında tek çalışma sayfası bulunmalı.")
        ws=book.worksheets[0]
        # Reset declared dimension so inaccurate metadata cannot hide rows/cells.
        ws.reset_dimensions()
        for index,row in enumerate(ws.iter_rows(), 1):
            if index>MAX_ROWS+1:
                raise ValueError("En fazla 5000 ürün satırı desteklenir.")
            if len(row)>len(HEADERS):
                raise ValueError(f"Satır {index}: şablon dışında sütun var.")
            if any(cell.data_type in ("f","e") for cell in row):
                raise ValueError(f"Satır {index}: formül veya hata hücresi desteklenmez.")
            values=[cell.value for cell in row]
            if index>1 and values and values[0] is not None and not isinstance(values[0],str):
                raise ValueError(f"Satır {index}: SKU hücresi metin olmalı.")
            if index>1 and len(values)>2 and values[2] is not None and not isinstance(values[2],str):
                raise ValueError(f"Satır {index}: barkod hücresi metin olmalı.")
            yield ["" if v is None else str(v) for v in values]
    except ValueError:
        raise
    except Exception as ex:
        raise ValueError("Excel sayfası güvenle okunamadı.") from ex
    finally:
        book.close()

def parse(filename,data):
    if not data or len(data)>MAX_BYTES:
        raise ValueError("Dosya boş veya 5 MB sınırını aşıyor.")
    ext=Path(filename).suffix.lower()
    rows=read_csv(data) if ext==".csv" else read_xlsx(data) if ext==".xlsx" else None
    if rows is None:
        raise ValueError("Yalnızca .csv veya .xlsx kabul edilir.")
    products=[]
    seen=set()
    header=next(rows,None)
    if header is None or tuple(x.strip().lower() for x in header)!=HEADERS:
        raise ValueError("Başlıklar şablonla aynı olmalı: " + ", ".join(HEADERS))
    try:
        for number,row in enumerate(rows,2):
            if number>MAX_ROWS+1:
                raise ValueError("En fazla 5000 ürün satırı desteklenir.")
            if not any(str(v).strip() for v in row):
                continue
            try:
                if len(row)!=len(HEADERS):
                    raise ValueError("Eksik veya fazla sütun.")
                sku,name,barcode,cur,cost,stock=row
                sku=core.clean(sku,"SKU",limit=100)
                name=core.clean(name,"Ürün adı")
                barcode=core.clean(barcode,"Barkod",required=False,limit=100)
                cur=core.currency(cur)
                cost=core.amount(cost)
                stock=core.count(stock)
                if sku in seen:
                    raise ValueError(f"Tekrarlı SKU: {sku}")
                seen.add(sku)
                products.append((sku,name,barcode,cur,cost,stock))
            except ValueError as ex:
                raise ValueError(f"Satır {number}: {ex}") from None
    finally:
        rows.close()
    if not products:
        raise ValueError("İçe aktarılacak ürün yok.")
    return products

def import_products(path,filename,data):
    products=parse(filename,data)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for product in products:
            if db.execute("SELECT 1 FROM products WHERE sku=?",(product[0],)).fetchone():
                raise ValueError(f"SKU zaten mevcut: {product[0]}. Hiçbir ürün aktarılmadı.")
        db.executemany("INSERT INTO products(sku,name,barcode,currency,cost,stock) VALUES(?,?,?,?,?,?)",products)
    return len(products)
