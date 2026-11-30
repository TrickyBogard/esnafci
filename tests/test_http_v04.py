import unittest
import test_http
import automation as a

class AutomationHTTP(unittest.TestCase):
    setUp=test_http.HTTPTests.setUp
    tearDown=test_http.HTTPTests.tearDown
    request=test_http.HTTPTests.request
    def test_demo_workflow(self):
        self.assertEqual(self.request("POST","/auto_demo",{"csrf":self.token})[0],303)
        rid=a.read(self.db)[1]["id"]
        data=dict(csrf=self.token,run_id=rid,mode="both",buffer="0",max_change_pct="5")
        self.assertEqual(self.request("POST","/auto_preview",data)[0],303)
        page=self.request("GET",f"/?auto={rid}")[1]
        self.assertIn("Fiyat değişimi sınırı aşıldı",page)
        self.assertNotIn("Planı yalnız simülasyona uygula",page)
        data["max_change_pct"]="20"
        self.assertEqual(self.request("POST","/auto_preview",data)[0],303)
        page=self.request("GET",f"/?auto={rid}")[1]
        self.assertIn("133,33 TRY",page)
        self.assertIn("Planı yalnız simülasyona uygula",page)
        pid=a.read(self.db,rid)[4][0]["id"]
        self.assertEqual(self.request("POST","/auto_apply",dict(csrf=self.token,plan_id=pid))[0],303)
        self.assertIn("Simülasyona uygulandı",self.request("GET",f"/?auto={rid}")[1])
    def test_csrf_and_empty_catalog(self):
        self.assertEqual(self.request("POST","/auto_demo",{"csrf":"bad"})[0],403)
        self.assertEqual(self.request("POST","/auto_catalog",{"csrf":self.token})[0],400)
        self.assertEqual(a.read(self.db)[0],[])
if __name__=="__main__":unittest.main()
