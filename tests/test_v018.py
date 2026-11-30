"""Large-photo regression: separate upload, working-copy and exact output limits."""
import binascii
import http.client
import io
from pathlib import Path
import random
import struct
import tempfile
import threading
import unittest
import zlib
from unittest.mock import patch
from http.server import HTTPServer
from urllib.parse import urlencode
import app
import core
import product_studio as studio

def photo(size,fmt="JPEG",mode="RGB",color=None,**kwargs):
    from PIL import Image
    b=io.BytesIO()
    with Image.new(mode,size,color or ("#c8513b" if mode=="RGB" else (10,30,90,127))) as im:
        im.save(b,fmt,**kwargs)
    return b.getvalue()

def png_header(width,height):
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",binascii.crc32(kind+data)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"\0"))+chunk(b"IEND",b"")

@unittest.skipUnless(studio.image_available(),"Pillow gerekli")
class LargePhotoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"studio.db"
        core.init(self.path);studio.init(self.path)
        studio.save_product(self.path,"A","Test","","TRY","1","1",new="1")
    def upload(self,raw):
        self.assertEqual(studio.upload_images(self.path,"A",[raw]),1)
        return studio.read(self.path,"A")[-1][-1]
    def test_24mp_jpeg_upload_crop_and_exact_output(self):
        from PIL import Image
        raw=photo((6000,4000))
        row=self.upload(raw)
        self.assertLessEqual(row["width"]*row["height"],studio.MAX_PIXELS)
        self.assertAlmostEqual(row["width"]/row["height"],1.5,places=3)
        original=studio.image_data(self.path,row["id"],"original")
        self.assertEqual(studio.prepare_images(self.path,"A",width="1200",ratio="4:5"),1)
        data,mime=studio.image_data(self.path,row["id"],"prepared")
        self.assertEqual(mime,"image/jpeg")
        with Image.open(io.BytesIO(data)) as out:self.assertEqual(out.size,(1200,1500))
        self.assertEqual(studio.image_data(self.path,row["id"],"original"),original)
    def test_48mp_exif_orientation(self):
        from PIL import Image
        exif=Image.Exif();exif[274]=6;exif[270]="private"
        row=self.upload(photo((8000,6000),exif=exif))
        self.assertAlmostEqual(row["width"]/row["height"],.75,places=3)
        data,_=studio.image_data(self.path,row["id"],"original")
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size,(row["width"],row["height"]))
            self.assertEqual(len(im.getexif()),0)
    def test_64mp_exact_boundary_accepted(self):
        row=self.upload(photo((8000,8000)))
        self.assertEqual((row["width"],row["height"]),(4000,4000))
    def test_transparent_large_png(self):
        from PIL import Image
        row=self.upload(photo((6000,3000),"PNG","RGBA"))
        data,mime=studio.image_data(self.path,row["id"],"original")
        self.assertEqual(mime,"image/png")
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.mode,"RGBA")
            self.assertEqual(im.getpixel((0,0))[3],127)
        self.assertAlmostEqual(row["width"]/row["height"],2,places=3)
    def test_dense_over_5mb_png_normalized_below_8mb(self):
        from PIL import Image
        size=(2400,1800)
        random_data=random.Random(111).randbytes(size[0]*size[1]*4)
        b=io.BytesIO()
        with Image.frombytes("RGBA",size,random_data) as im:im.save(b,"PNG")
        raw=b.getvalue()
        self.assertGreater(len(raw),8*1024*1024)
        self.assertLess(len(raw),studio.MAX_IMAGE_BYTES)
        row=self.upload(raw)
        self.assertLess(row["width"],size[0])
        self.assertAlmostEqual(row["width"]/row["height"],4/3,places=2)
        data,mime=studio.image_data(self.path,row["id"],"original")
        self.assertEqual(mime,"image/png");self.assertLessEqual(len(data),studio.MAX_NORMALIZED_BYTES)
        with Image.open(io.BytesIO(data)) as im:self.assertEqual(im.mode,"RGBA")
    def test_oversize_declared_dimensions_rejected_before_decode_and_atomic(self):
        from PIL import Image
        old=Image.MAX_IMAGE_PIXELS
        for size in ((8001,8000),(16001,1),(100000,100000)):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError,"64 MP"):
                    studio._decode(png_header(*size))
        self.assertEqual(Image.MAX_IMAGE_PIXELS,old)
        with self.assertRaises(ValueError):studio.upload_images(self.path,"A",[photo((120,120)),png_header(8001,8000)])
        self.assertEqual(studio.read(self.path,"A")[-1],[])
    def test_existing_working_resolution_and_output_limits(self):
        row=self.upload(photo((6000,2000)))
        self.assertEqual((row["width"],row["height"]),(6000,2000))
        with self.assertRaises(ValueError):studio.prepare_images(self.path,"A",width="3001")
        with self.assertRaises(ValueError):studio._decode(photo((6000,3000)),uploaded=False)
    def test_uploaded_byte_limits_enforced_before_decode(self):
        with self.assertRaisesRegex(ValueError,"20 MB"):
            studio._decode(b"x"*(studio.MAX_IMAGE_BYTES+1))
        with patch("product_studio._normalize_upload",side_effect=AssertionError("must not decode")):
            with self.assertRaisesRegex(ValueError,"40 MB"):
                studio.upload_images(self.path,"A",[b"x"*studio.MAX_IMAGE_BYTES]*3)

    def test_http_large_upload_and_prepare(self):
        from PIL import Image
        server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,demo=True))
        port=server.server_port;origin=f"http://127.0.0.1:{port}"
        server.RequestHandlerClass=app.handler_for(self.path,"csrf",port,demo=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join);self.addCleanup(server.shutdown)
        def req(route,body=None,ctype=None):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=30)
            try:
                c.request("GET" if body is None else "POST",route,body,{"Origin":origin,**({"Content-Type":ctype} if ctype else {})})
                r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
            finally:c.close()
        status,_,html=req("/studio?sku=A&tab=images")
        self.assertEqual(status,200)
        for attr,value in (("data-max-files",studio.MAX_IMAGES),("data-max-file-bytes",studio.MAX_IMAGE_BYTES),("data-max-total-bytes",studio.MAX_UPLOAD_BYTES)):
            self.assertIn(f'{attr}="{value}"'.encode(),html)
        # A 24 MP JPEG with a large valid metadata segment stream (>5 MiB) exercises both prior limits.
        raw=photo((6000,4000))
        padding=b"\xff\xef"+struct.pack(">H",60002)+b"x"*60000
        raw=raw[:2]+padding*90+raw[2:]
        self.assertGreater(len(raw),5*1024*1024)
        boundary="commerce_hub_018_boundary"
        ctype="multipart/form-data; boundary="+boundary
        body=b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k,v in (("csrf","csrf"),("sku","A")))
        body+=f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="large.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()+raw+f'\r\n--{boundary}--\r\n'.encode()
        code,h,_=req("/studio/upload",body,ctype)
        self.assertEqual(code,303)
        self.assertEqual(req(h["Location"])[0],200)
        self.assertEqual(req("/studio/prepare",urlencode(dict(csrf="csrf",sku="A",width="1000",ratio="1:1")),"application/x-www-form-urlencoded")[0],303)
        row=studio.read(self.path,"A")[-1][0]
        code,_,data=req(f"/studio/image?id={row['id']}&kind=prepared")
        self.assertEqual(code,200)
        with Image.open(io.BytesIO(data)) as out:self.assertEqual(out.size,(1000,1000))
