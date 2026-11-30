"""Channel-independent, local catalog and indicative unit contribution model."""
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import os
import stat
import sqlite3

INITIAL_CHANNELS = ("Trendyol", "Hepsiburada", "Amazon", "Çiçeksepeti", "Pazarama", "GetirÇarşı")
CONNECTION_METHODS = ("api_credentials", "official_oauth", "browser_assistant", "file_transfer")
DEFAULT_CHANNEL_METHODS = {
    "Trendyol": "api_credentials",
    "Hepsiburada": "api_credentials",
    "Amazon": "official_oauth",
    "Çiçeksepeti": "api_credentials",
    "Pazarama": "file_transfer",
    "GetirÇarşı": "file_transfer",
}
MAX_AMOUNT = 100_000_000_000  # hundredths of a currency unit
SCHEMA = """
CREATE TABLE IF NOT EXISTS channels(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    connector TEXT NOT NULL DEFAULT 'manual'
);
CREATE TABLE IF NOT EXISTS channel_connections(
    channel_id INTEGER PRIMARY KEY REFERENCES channels(id),
    method TEXT NOT NULL CHECK(method IN ('api_credentials','official_oauth','browser_assistant','file_transfer')),
    verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS products(
    sku TEXT PRIMARY KEY, name TEXT NOT NULL, barcode TEXT,
    currency TEXT NOT NULL, cost INTEGER NOT NULL CHECK(cost>=0),
    stock INTEGER NOT NULL CHECK(stock>=0)
);
CREATE TABLE IF NOT EXISTS offers(
    sku TEXT NOT NULL REFERENCES products(sku),
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    channel_sku TEXT, price INTEGER NOT NULL CHECK(price>=0),
    discount INTEGER NOT NULL CHECK(discount>=0 AND discount<=price),
    commission INTEGER NOT NULL CHECK(commission>=0),
    shipping INTEGER NOT NULL CHECK(shipping>=0),
    other INTEGER NOT NULL CHECK(other>=0),
    PRIMARY KEY(sku, channel_id)
);
"""
def _private_file(path, create=False):
    # Only regular files owned by this OS account; never chmod a link or foreign file.
    path=Path(path)
    try:
        info=path.lstat()
    except FileNotFoundError:
        if not create: raise
        # Exclusive creation. Never open-and-close an existing SQLite DB descriptor
        # merely for a permission check: doing so can disrupt POSIX advisory locks.
        try:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
        except FileExistsError:
            return _private_file(path)
        else:
            os.close(fd)
            return
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1:
        raise OSError("Veritabanı bu kullanıcıya ait tek bağlantılı normal dosya olmalı.")
    if stat.S_IMODE(info.st_mode)!=0o600:
        os.chmod(path,0o600,follow_symlinks=False)

def private_db(path):
    if os.name!="posix" or str(path)==":memory:":
        return
    _private_file(path,create=True)
    for suffix in ("-journal","-wal","-shm"):
        sidecar=Path(str(path)+suffix)
        if sidecar.exists() or sidecar.is_symlink():
            try: _private_file(sidecar)
            except FileNotFoundError: pass  # SQLite may remove a journal concurrently.

def private_default_dir(path):
    # Only the app's explicitly selected default data directory; never a custom parent.
    p=Path(path)
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name=="posix":
        fd=os.open(p,os.O_RDONLY|getattr(os,"O_DIRECTORY",0)|getattr(os,"O_NOFOLLOW",0))
        try:
            info=os.fstat(fd)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid():
                raise OSError("Yerel veri klasörü bu kullanıcıya ait olmalı.")
            os.fchmod(fd,0o700)
        finally: os.close(fd)

# SQLite connection lifecycle and foreign-key policy are centralised.
@contextmanager
def connect(path):
    private_db(path)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    # Deleted local import/history rows must not remain recoverable in free SQLite pages.
    db.execute("PRAGMA secure_delete=ON")
    try:
        with db:
            yield db
    finally:
        db.close()

def init(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT OR IGNORE INTO channels(name) VALUES(?)", [(x,) for x in INITIAL_CHANNELS])
        rows = db.execute("SELECT id, name FROM channels").fetchall()
        for row in rows:
            default_method = DEFAULT_CHANNEL_METHODS.get(row["name"], "file_transfer")
            db.execute(
                "INSERT OR IGNORE INTO channel_connections(channel_id, method, verified) VALUES(?, ?, 0)",
                (row["id"], default_method),
            )

def clean(value, title, required=True, limit=200):
    value = str(value).strip()
    if (required and not value) or len(value)>limit:
        raise ValueError(f"{title}: geçersiz veya çok uzun değer.")
    return value

def currency(value):
    value = clean(value, "Para birimi", limit=3).upper()
    if not re.fullmatch(r"[A-Z]{3}", value):
        raise ValueError("Para birimi üç harfli kod olmalı (ör. TRY, EUR).")
    return value

def amount(value):
    value = str(value).strip().replace(",", ".")
    if not re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", value):
        raise ValueError("Tutar, en fazla iki ondalık basamaklı negatif olmayan sayı olmalı.")
    try:
        cents = int(Decimal(value)*100)
    except (InvalidOperation, OverflowError):
        raise ValueError("Geçersiz tutar.") from None
    if cents > MAX_AMOUNT:
        raise ValueError("Tutar sınırı aşıldı.")
    return cents

def count(value):
    value = str(value).strip()
    if not re.fullmatch(r"\d{1,9}", value):
        raise ValueError("Stok negatif olmayan tam sayı olmalı.")
    return int(value)

def add_channel(path, name, method=None):
    name = clean(name, "Kanal adı", limit=80)
    if method is not None and method not in CONNECTION_METHODS:
        raise ValueError("Desteklenmeyen bağlantı yöntemi.")
    chosen = method or DEFAULT_CHANNEL_METHODS.get(name, "file_transfer")
    with connect(path) as db:
        try:
            cur = db.execute("INSERT INTO channels(name) VALUES(?)", (name,))
            db.execute(
                "INSERT OR IGNORE INTO channel_connections(channel_id, method, verified) VALUES(?, ?, 0)",
                (cur.lastrowid, chosen),
            )
        except sqlite3.IntegrityError as e:
            raise ValueError("Bu kanal zaten var.") from e


def set_channel_connection(path, channel_id, method):
    channel_id = count(channel_id)
    if method not in CONNECTION_METHODS:
        raise ValueError("Desteklenmeyen bağlantı yöntemi.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id, name FROM channels WHERE id=?", (channel_id,)).fetchone()
        if not row:
            raise ValueError("Kanal bulunamadı.")
        db.execute("UPDATE channels SET connector=? WHERE id=?", (method, channel_id))
        db.execute(
            """INSERT INTO channel_connections(channel_id, method, verified, updated_at)
               VALUES(?, ?, 0, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
               ON CONFLICT(channel_id) DO UPDATE SET
               method=excluded.method, verified=0, updated_at=excluded.updated_at""",
            (channel_id, method),
        )
        return row["name"]


def read_channel_connections(path):
    with connect(path) as db:
        has_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='channel_connections'"
        ).fetchone()
        if not has_table:
            return {}
        return {
            row["channel_id"]: {
                "method": row["method"],
                "verified": bool(row["verified"]),
                "updated_at": row["updated_at"],
            }
            for row in db.execute("SELECT channel_id, method, verified, updated_at FROM channel_connections")
        }

def save_product(path, sku, name, barcode, currency_code, cost, stock):
    sku = clean(sku, "SKU", limit=100)
    name = clean(name, "Ürün adı")
    barcode = clean(barcode, "Barkod", required=False, limit=100)
    cur = currency(currency_code)
    cost, stock = amount(cost), count(stock)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT currency FROM products WHERE sku=?", (sku,)).fetchone()
        if old and old["currency"] != cur:
            if db.execute("SELECT 1 FROM offers WHERE sku=?", (sku,)).fetchone():
                raise ValueError("Kanal kayıtları bulunan ürünün para birimi değiştirilemez.")
        db.execute("""
            INSERT INTO products(sku,name,barcode,currency,cost,stock)
            VALUES(?,?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET
            name=excluded.name, barcode=excluded.barcode, currency=excluded.currency,
            cost=excluded.cost, stock=excluded.stock
        """, (sku,name,barcode,cur,cost,stock))

def save_offer(path, sku, channel_id, channel_sku, price, discount, commission, shipping, other):
    sku = clean(sku, "SKU", limit=100)
    channel_sku = clean(channel_sku, "Kanal SKU", required=False, limit=100)
    channel_id = count(channel_id)
    price,discount,commission,shipping,other = map(amount, (price,discount,commission,shipping,other))
    if discount>price:
        raise ValueError("Satıcı indirimi satış fiyatını aşamaz.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM products WHERE sku=?", (sku,)).fetchone():
            raise ValueError("Ürün bulunamadı.")
        if not db.execute("SELECT 1 FROM channels WHERE id=?", (channel_id,)).fetchone():
            raise ValueError("Kanal bulunamadı.")
        db.execute("""
            INSERT INTO offers(sku,channel_id,channel_sku,price,discount,commission,shipping,other)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(sku,channel_id) DO UPDATE SET
            channel_sku=excluded.channel_sku,price=excluded.price,discount=excluded.discount,
            commission=excluded.commission,shipping=excluded.shipping,other=excluded.other
        """, (sku,channel_id,channel_sku,price,discount,commission,shipping,other))

def contribution(cost, price, discount, commission, shipping, other):
    """Indicative unit contribution, not accounting profit; integer hundredths."""
    return price-discount-commission-shipping-other-cost

def read_all(path):
    with connect(path) as db:
        products = [dict(r) for r in db.execute("SELECT * FROM products ORDER BY name,sku")]
        channels = [dict(r) for r in db.execute("SELECT * FROM channels ORDER BY id")]
        offers = [dict(r) for r in db.execute("""
          SELECT o.*,p.name,p.currency,p.cost,c.name AS channel_name
          FROM offers o JOIN products p ON p.sku=o.sku JOIN channels c ON c.id=o.channel_id
          ORDER BY p.name,c.name
        """)]
    for o in offers:
        o["contribution"] = contribution(*(o[k] for k in ("cost","price","discount","commission","shipping","other")))
    return products,channels,offers

def format_amount(cents):
    sign = "-" if cents<0 else ""
    value = abs(cents)
    return f"{sign}{value//100},{value%100:02}"
