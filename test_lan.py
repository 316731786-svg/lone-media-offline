import os
import unittest
from unittest.mock import patch
import lan_mcp as m
from lan_browser import allowed, origin


class Limits(unittest.TestCase):
    def test_network(self):
        with patch.dict(os.environ, LONE_NAS_IP="192.168.8.9"):
            self.assertTrue(allowed(origin()+"/home/"))
            for url in ["http://example.com", origin()+"@example.org", origin()+"0", "file:///local",
                        "http://127.0.0.1:5055", "http://192.168.8.10:5055"]:
                self.assertFalse(allowed(url))
        for value in ("8.8.8.8", "169.254.169.254", "localhost", "127.0.0.1", "10.1.2.3:88"):
            with patch.dict(os.environ, LONE_NAS_IP=value), self.assertRaises(ValueError):
                origin()

    def test_read(self):
        with patch.dict(os.environ, LONE_WRITE="0"):
            self.assertEqual(set(m.tools()), set(m.READ))
            for tool in m.WRITE:
                with self.assertRaises(ValueError):
                    m.validate(tool, {})
            for folder in ("../outside", "/absolute", "a//b", "x%2fy", ".x", "D:\\a", "x\n"):
                with self.assertRaises(ValueError):
                    m.validate("nas_list", dict(folder=folder))
            m.validate("nas_list", dict(folder="电影/动画"))

    def test_write(self):
        with patch.dict(os.environ, LONE_WRITE="1", LONE_ALLOW_CLOUD_MATCH="0"):
            m.validate("nas_move", dict(source="电影/示例", target="电视剧"))
            with self.assertRaises(ValueError):
                m.validate("video_create", dict(name="测试", folder="电影"))
            with patch.dict(os.environ, LONE_ALLOW_CLOUD_MATCH="1"):
                m.validate("video_create", dict(name="测试", folder="电影"))
            for name, args in [("nas_move",dict(source="a",target="a/b")),
                               ("nas_mkdir",dict(folder="/",name="a/b")),
                               ("video_classes",dict(url="bad")),("delete",{})]:
                with self.assertRaises(ValueError):
                    m.validate(name,args)

    def test_redaction(self):
        def failure(*_):
            raise RuntimeError("private-detail")
        req = dict(method="tools/call",params=dict(name="video_classes"))
        result = m.dispatch(req, failure)
        self.assertTrue(result["isError"])
        self.assertNotIn("private-detail",str(result))


if __name__ == "__main__":
    unittest.main()
