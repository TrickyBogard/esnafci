"""Non-destructive transfer of a previous local SQLite database to a new version."""
import argparse
from contextlib import closing
from pathlib import Path
import os
import sqlite3

def upgrade(source,target):
    source=Path(source).resolve(strict=True)
    target=Path(target).resolve()
    target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Exclusive file creation; never replace a previous target or source.
    fd=os.open(target,os.O_CREAT | os.O_EXCL | os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as old, closing(sqlite3.connect(target)) as new:
            old.backup(new)
            if new.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                raise ValueError("Veritabanı bütünlük denetimi başarısız.")
            if not {"products","channels","offers"}.issubset({r[0] for r in new.execute("SELECT name FROM sqlite_master WHERE type='table'")}):
                raise ValueError("Kaynak geçerli bir E-Ticaret Merkezi veritabanı değil.")
    except BaseException:
        target.unlink(missing_ok=True)
        raise

def main():
    p=argparse.ArgumentParser(description="Eski veritabanını yeni sürüme güvenle kopyala.")
    p.add_argument("source")
    p.add_argument("--target",default=str(Path(__file__).resolve().parent/"data"/"commerce.sqlite3"))
    args=p.parse_args()
    try:
        upgrade(args.source,args.target)
    except FileExistsError:
        p.exit(1,"Hedef zaten var; üzerine yazılmadı.\n")
    except (OSError,ValueError,sqlite3.Error) as ex:
        p.exit(1,f"Yükseltme başarısız: {ex}\n")
    print("Veritabanı kopyalandı; eski dosya korunuyor.")

if __name__=="__main__":
    main()
