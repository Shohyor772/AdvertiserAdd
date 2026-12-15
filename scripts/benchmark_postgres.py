"""Run with manage.py test scripts.benchmark_postgres in an isolated Django test database."""
import json
from pathlib import Path
import statistics
import time
from unittest import skipUnless

from django.conf import settings
from django.db import connection
from django.test import TestCase, override_settings

from catalog.models import BloggerProfile
from users.models import User


@skipUnless(connection.vendor == 'postgresql', 'A PostgreSQL test server is required')
@override_settings(REDIS_URL='', CACHES={'default':{'BACKEND':'django.core.cache.backends.locmem.LocMemCache'}})
class CatalogBenchmark(TestCase):
    def test_catalog_50000(self):
        self.assertEqual(BloggerProfile.objects.count(), 0)
        for batch in range(50):
            users = User.objects.bulk_create([
                User(username=f'bench_{batch}_{i}', password='!', user_type='blogger') for i in range(1000)
            ])
            BloggerProfile.objects.bulk_create([
                BloggerProfile(user=user, price=1000+i*20, subscribers=i*100+500,
                               city='Москва' if i % 2 else 'Казань', category='Красота', views=100+i*10)
                for i, user in enumerate(users)
            ])
        samples = []
        for i in range(33):
            start = time.perf_counter()
            response = self.client.get('/api/bloggers/', {
                'category':'красота', 'city':'Москва', 'price_max':16000, 'subscribers_min':10000,
                'ordering':'-rating', 'page':1+i%5,
            })
            elapsed = (time.perf_counter()-start)*1000
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data['results']), 24)
            if i >= 3:
                samples.append(elapsed)
        report = {
            'kind':'PostgreSQL, Django test client, sequential filtered requests, no Redis, 3 warmups',
            'profiles': BloggerProfile.objects.count(), 'matches': response.data['count'],
            'requests':len(samples), 'mean_ms':round(statistics.mean(samples), 2),
            'p95_ms':round(sorted(samples)[28], 2), 'max_ms':round(max(samples), 2),
            'concurrent_users_tested':False,
        }
        print(report)
        target = Path(settings.BASE_DIR) / 'docs' / 'postgres-benchmark.json'
        target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
