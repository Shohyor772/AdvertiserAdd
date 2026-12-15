"""Development server with local certificates, without changing the system trust store."""
import ssl
from django.conf import settings
from django.contrib.staticfiles.management.commands.runserver import Command as RunServer
from django.core.servers.basehttp import WSGIServer


class LocalTLSServer(WSGIServer):
    def server_bind(self):
        super().server_bind()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        folder = settings.BASE_DIR / '.local' / 'tls'
        context.load_cert_chain(folder / 'localhost.crt', folder / 'localhost.key')
        self.base_environ['HTTPS'] = 'on'
        self.socket = context.wrap_socket(self.socket, server_side=True)


class Command(RunServer):
    protocol = 'https'
    server_cls = LocalTLSServer
