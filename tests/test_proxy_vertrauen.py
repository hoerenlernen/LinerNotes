"""Vertrauen in Proxy-Koepfe - ohne Netz und ohne Geraete.

Hinter nginx (LINER_HINTER_PROXY=1) wertet uvicorn X-Forwarded-For aus. Das
darf nur fuer Verbindungen von 127.0.0.1 gelten, und bei einer von nginx
angehaengten Kette zaehlt der rechte (echte) Eintrag. Sonst koennte ein Geraet
im Netz mit einem gefaelschten Kopf als Player durchgehen (NOTIFY-Pruefung).
"""
import asyncio
import os
import re
import unittest

from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

SERVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "server.py")


def absender(client, xff=None):
    gesehen = {}

    async def app(scope, receive, send):
        gesehen["host"] = scope["client"][0]

    scope = {"type": "http", "scheme": "http", "client": (client, 40000),
             "headers": [(b"x-forwarded-for", xff.encode())] if xff else []}
    asyncio.run(ProxyHeadersMiddleware(app, trusted_hosts="127.0.0.1")(scope, None, None))
    return gesehen["host"]


class ProxyVertrauen(unittest.TestCase):
    def test_nginx_kette_rechter_eintrag_zaehlt(self):
        # Geraet schickt "Player-IP", nginx haengt die echte Adresse an
        self.assertEqual(absender("127.0.0.1", "192.0.2.20, 192.0.2.99"), "192.0.2.99")

    def test_fremder_absender_wird_nicht_vertraut(self):
        self.assertEqual(absender("192.0.2.99", "192.0.2.20"), "192.0.2.99")

    def test_server_bindet_lokal_und_vertraut_nur_localhost(self):
        s = open(SERVER, encoding="utf-8").read()
        self.assertIn('os.environ.get("LINER_BIND", "127.0.0.1")', s)
        self.assertRegex(s, r'forwarded_allow_ips="127\.0\.0\.1"\)')
        self.assertNotRegex(s, r'forwarded_allow_ips=.*\*')
        self.assertIsNotNone(re.search(r'LINER_HINTER_PROXY", "0"\) == "1"', s))


if __name__ == "__main__":
    unittest.main()
