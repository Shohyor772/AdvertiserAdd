from django.apps import AppConfig


class CatalogConfig(AppConfig):
    name = 'catalog'
    def ready(self):
        import os
        import sys
        from django.conf import settings
        from django.db.backends.signals import connection_created
        from .search import register_cache_invalidation, register_sqlite_lower
        connection_created.connect(register_sqlite_lower)
        register_cache_invalidation()
        if settings.LOCAL_MAINTENANCE and set(sys.argv) & {'runserver', 'runhttps'} and ('--noreload' in sys.argv or os.getenv('RUN_MAIN') == 'true'):
            from .maintenance import start
            start()
