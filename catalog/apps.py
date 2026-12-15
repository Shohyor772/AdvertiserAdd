from django.apps import AppConfig


class CatalogConfig(AppConfig):
    name = 'catalog'
    def ready(self):
        import os
        import sys
        from django.conf import settings
        from .search import register_cache_invalidation
        register_cache_invalidation()
        if settings.LOCAL_MAINTENANCE and set(sys.argv) & {'runserver', 'runhttps'} and ('--noreload' in sys.argv or os.getenv('RUN_MAIN') == 'true'):
            from .maintenance import start
            start()
