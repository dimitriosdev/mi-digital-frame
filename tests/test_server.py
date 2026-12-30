import http.client
import json
import os
import tempfile
import threading
import unittest

from frame_server.channels import is_safe_segment, scan_channels
from frame_server.config import format_display_name, normalize_ip
from frame_server.http_server import FrameHTTPServer, FrameRequestHandler


class ServerHelpersTests(unittest.TestCase):
    def test_format_display_name_removes_number_and_replaces_underscores(self):
        self.assertEqual(format_display_name("01_Famous_Paintings"), "Famous Paintings")

    def test_normalize_ip_converts_ipv4_mapped_address(self):
        self.assertEqual(normalize_ip("::ffff:192.168.1.50"), "192.168.1.50")

    def test_is_safe_segment_rejects_hidden_and_path_segments(self):
        self.assertTrue(is_safe_segment("photo.jpg"))
        for value in ("", ".", "..", ".ipad", "a/b", r"a\b"):
            with self.subTest(value=value):
                self.assertFalse(is_safe_segment(value))


class ChannelScanTests(unittest.TestCase):
    def test_scan_channels_filters_empty_and_hidden_folders_and_reads_captions(self):
        with tempfile.TemporaryDirectory() as root:
            channel_dir = os.path.join(root, "01_Famous_Paintings")
            empty_dir = os.path.join(root, "02_Empty")
            hidden_dir = os.path.join(root, ".ipad")
            os.makedirs(channel_dir)
            os.makedirs(empty_dir)
            os.makedirs(hidden_dir)

            with open(os.path.join(channel_dir, "starry_night.jpg"), "wb") as image:
                image.write(b"image")
            with open(os.path.join(channel_dir, "captions.json"), "w", encoding="utf-8") as captions:
                json.dump({"starry_night.jpg": {"title": "The Starry Night"}}, captions)

            cfg = {
                "root_real": os.path.realpath(root),
                "zoom_earth_url": "",
                "google_earth_url": "",
            }
            channels = scan_channels(cfg)

            self.assertEqual([channel["id"] for channel in channels], ["01_Famous_Paintings", "flip-clock"])
            self.assertEqual(channels[0]["name"], "Famous Paintings")
            self.assertEqual(channels[0]["files"], ["starry_night.jpg"])
            self.assertEqual(channels[0]["captions"]["starry_night.jpg"]["title"], "The Starry Night")


class HealthEndpointTests(unittest.TestCase):
    def test_health_endpoint_returns_shared_settings(self):
        cfg = {
            "allowed_ips_set": {"127.0.0.1"},
            "slideshow_interval_sec": 300,
            "awake_start_hour": 7,
            "awake_end_hour": 23,
        }
        http_server = FrameHTTPServer(
            ("127.0.0.1", 0),
            FrameRequestHandler,
            cfg,
            weather_cache=None,
            use_ipv6=False,
        )
        thread = threading.Thread(target=http_server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection(*http_server.server_address, timeout=2)
            connection.request("GET", "/api/health")
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))

            self.assertEqual(response.status, 200)
            self.assertEqual(payload, {
                "status": "ok",
                "slideshow_interval_sec": 300,
                "awake_start_hour": 7,
                "awake_end_hour": 23,
            })

            connection.request("GET", "/js/frame-api.js")
            asset_response = connection.getresponse()
            asset_body = asset_response.read().decode("utf-8")
            self.assertEqual(asset_response.status, 200)
            self.assertIn("application/javascript", asset_response.getheader("Content-Type"))
            self.assertEqual(asset_response.getheader("Cache-Control"), "no-store")
            self.assertIn("global.FrameApi", asset_body)
            connection.close()
        finally:
            http_server.shutdown()
            http_server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
