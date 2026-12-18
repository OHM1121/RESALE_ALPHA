"""0.3.33 ssl_context_cache_v0333: one shared HTTPS context for http.client / urllib; ssl.create_default_context itself stays untouched."""
import os
import ssl
import sys
import threading
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "python"))
import ssl_context_cache_v0333 as scc


def fake_ssl():
    calls = {"n": 0}
    mod = types.SimpleNamespace()

    def create_default_context(*a, **k):
        calls["n"] += 1
        return object()
    mod.create_default_context = create_default_context
    mod._create_default_https_context = create_default_context
    return mod, calls


class SslContextCacheTest(unittest.TestCase):
    def setUp(self):
        scc.uninstall()
        scc._STATE.update(hits=0, builds=0, passthrough=0, skipped="")
        os.environ.pop("ARTITRADE_DISABLE_SSL_CONTEXT_CACHE", None)

    def tearDown(self):
        scc.uninstall()

    def test_reuses_one_context(self):
        mod, calls = fake_ssl()
        self.assertTrue(scc.install(mod))
        first = mod._create_default_https_context()
        for _ in range(20):
            self.assertIs(mod._create_default_https_context(), first)
        self.assertEqual(calls["n"], 1)
        self.assertEqual(scc.stats()["hits"], 20)
        self.assertEqual(scc.stats()["builds"], 1)

    def test_create_default_context_is_not_replaced(self):
        mod, calls = fake_ssl()
        original = mod.create_default_context
        scc.install(mod)
        self.assertIs(mod.create_default_context, original)
        self.assertIsNot(mod.create_default_context(), mod.create_default_context())

    def test_arguments_pass_through(self):
        mod, calls = fake_ssl()
        scc.install(mod)
        a = mod._create_default_https_context(cafile="x")
        b = mod._create_default_https_context(cafile="x")
        self.assertIsNot(a, b)
        self.assertEqual(scc.stats()["passthrough"], 2)

    def test_expires_after_ttl(self):
        mod, calls = fake_ssl()
        scc.install(mod)
        mod._create_default_https_context()
        scc._STATE["built_at"] -= scc.TTL_SECONDS + 1
        mod._create_default_https_context()
        self.assertEqual(calls["n"], 2)

    def test_replaced_hook_is_left_alone(self):
        mod, calls = fake_ssl()
        mod._create_default_https_context = lambda: "someone else"
        self.assertFalse(scc.install(mod))
        self.assertEqual(scc.stats()["skipped"], "HOOK_ALREADY_REPLACED")
        self.assertEqual(mod._create_default_https_context(), "someone else")

    def test_kill_switch(self):
        os.environ["ARTITRADE_DISABLE_SSL_CONTEXT_CACHE"] = "1"
        mod, _ = fake_ssl()
        self.assertFalse(scc.install(mod))
        self.assertEqual(scc.stats()["skipped"], "KILL_SWITCH")

    def test_install_twice_and_uninstall_restore(self):
        mod, _ = fake_ssl()
        original = mod._create_default_https_context
        scc.install(mod)
        scc.install(mod)
        scc.uninstall(mod)
        self.assertIs(mod._create_default_https_context, original)

    def test_threads_share_the_context(self):
        mod, calls = fake_ssl()
        scc.install(mod)
        seen = []
        def work():
            for _ in range(50):
                seen.append(mod._create_default_https_context())
        ts = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(set(map(id, seen))), 1 if calls["n"] == 1 else calls["n"])
        self.assertLessEqual(calls["n"], 8)

    def test_real_ssl_context_is_a_verifying_client_context(self):
        scc.install()
        try:
            ctx = ssl._create_default_https_context()
            self.assertIs(ssl._create_default_https_context(), ctx)
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        finally:
            scc.uninstall()


if __name__ == "__main__":
    unittest.main()
