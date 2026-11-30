import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import desktop
import runpy
manifest=runpy.run_path(str(Path(__file__).resolve().parents[1]/"packaging"/"build_extensions.py"))["manifest"]
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
# Avoid import conflict with the third-party packaging module.
class TestRelease(unittest.TestCase):
    @unittest.skipUnless(os.name=="posix" and sys.platform!="darwin","Linux XDG path")
    def test_data_path(self):
        with patch.dict(os.environ,{"XDG_DATA_HOME":"/tmp/test-data"}):
            self.assertEqual(desktop.data_dir(),Path("/tmp/test-data/CommerceHub"))
    @unittest.skipUnless(os.name=="posix" and sys.platform!="darwin","Linux XDG path")
    def test_relative_xdg_ignored(self):
        with patch.dict(os.environ,{"XDG_DATA_HOME":"relative"}):
            self.assertEqual(desktop.data_dir(),Path.home()/".local/share/CommerceHub")
    @unittest.skipUnless(os.name=="nt","Windows path")
    def test_windows_data_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ,{"LOCALAPPDATA":tmp}):
                self.assertEqual(desktop.data_dir(),Path(tmp)/"CommerceHub")
        with patch.dict(os.environ,{"LOCALAPPDATA":"relative"}):
            self.assertEqual(desktop.data_dir(),Path.home()/"AppData/Local/CommerceHub")
    @unittest.skipUnless(sys.platform=="darwin","macOS path")
    def test_macos_data_path(self):
        with patch.dict(os.environ,{"XDG_DATA_HOME":"/tmp/ignored"}):
            self.assertEqual(desktop.data_dir(),Path.home()/"Library/Application Support/CommerceHub")
    def test_windows_and_macos_data_dir_cross_platform(self):
        from pathlib import PureWindowsPath, PurePosixPath
        class FakeWinPath(PureWindowsPath):
            @classmethod
            def home(cls):
                return cls("C:/Users/TestUser")
        with patch.object(desktop.os,"name","nt"), patch.object(desktop,"Path",FakeWinPath), patch.dict(os.environ,{"LOCALAPPDATA":"D:/LocalApp"}):
            self.assertEqual(desktop.data_dir(),FakeWinPath("D:/LocalApp/CommerceHub"))
        with patch.object(desktop.os,"name","nt"), patch.object(desktop,"Path",FakeWinPath), patch.dict(os.environ,{"LOCALAPPDATA":"relative"}):
            self.assertEqual(desktop.data_dir(),FakeWinPath("C:/Users/TestUser/AppData/Local/CommerceHub"))
        class FakeMacPath(PurePosixPath):
            @classmethod
            def home(cls):
                return cls("/Users/TestUser")
        # Mock the path implementation too: the host may actually be Windows.
        with patch.object(desktop.os,"name","posix"), patch.object(desktop.sys,"platform","darwin"), patch.object(desktop,"Path",FakeMacPath), patch.dict(os.environ,{"XDG_DATA_HOME":"/tmp/ignored"}):
            self.assertEqual(desktop.data_dir(),FakeMacPath("/Users/TestUser/Library/Application Support/CommerceHub"))
    def test_browser_permissions(self):
        for target in ("chromium","firefox","opera"):
            m=manifest(target)
            self.assertEqual(m["manifest_version"],3)
            self.assertFalse(set(m)&{"host_permissions","content_scripts","optional_host_permissions","background"})
            self.assertEqual(m.get("permissions",[]),["sidePanel"] if target=="chromium" else [])
            self.assertIn("connect-src 'none'",m["content_security_policy"]["extension_pages"])
    def test_firefox_privacy(self):
        self.assertEqual(manifest("firefox")["browser_specific_settings"]["gecko"]["data_collection_permissions"]["required"],["none"])
    def test_manifest_sidebar(self):
        self.assertEqual(manifest("chromium")["side_panel"]["default_path"],"panel.html")
        for target in ("firefox","opera"):
            self.assertEqual(manifest(target)["sidebar_action"]["default_panel"],"panel.html")
    def test_links_and_scripts(self):
        class Tags(HTMLParser):
            def __init__(self): super().__init__(); self.scripts=[];self.links=[];self.ids=[]
            def handle_starttag(self,tag,attrs):
                a=dict(attrs)
                if tag=="script":self.scripts.append(a.get("src"))
                if tag=="a":self.links.append(a.get("href"))
                if "id" in a:self.ids.append(a["id"])
        p=Tags();p.feed((ROOT/"extension/panel.html").read_text(encoding="utf-8"))
        self.assertEqual(p.scripts,["locales.js","math.js","panel.js"])
        self.assertEqual(p.links,["http://127.0.0.1:8766/","https://ai-mam-core.pages.dev"])
        self.assertEqual(len(p.ids),len(set(p.ids)))
    def test_no_network_client(self):
        code=(ROOT/"extension/panel.js").read_text(encoding="utf-8")+"\n"+(ROOT/"extension/math.js").read_text(encoding="utf-8")
        for forbidden in ("fetch(","XMLHttpRequest","WebSocket","sendBeacon","eval(","new Function("):
            self.assertNotIn(forbidden,code)
