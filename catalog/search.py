from django.db.models import Avg, Count, Q, F, Func, Value, CharField
from django.db.models.functions import Lower
from rest_framework import serializers
from .models import BloggerProfile


class FoldText(Func):
    """Keep Cyrillic search independent of the OS locale and database template."""
    function = 'catalog_lower'
    output_field = CharField()

    def as_postgresql(self, compiler, connection, **extra_context):
        letters = 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
        translated = Func(self.source_expressions[0], Value(letters), Value(letters.lower()),
                          function='translate', output_field=CharField())
        return compiler.compile(Lower(translated))


def register_sqlite_lower(sender, connection, **kwargs):
    if connection.vendor == 'sqlite':
        connection.connection.create_function('catalog_lower', 1, lambda text: (text or '').lower(),
                                              deterministic=True)


def register_cache_invalidation():
    from django.conf import settings
    from django.core.cache import cache
    from django.db import transaction
    from django.db.models.signals import post_save, post_delete
    from users.models import User
    from .models import Review

    def invalidate(**kwargs):
        if settings.REDIS_URL:
            transaction.on_commit(lambda: cache.delete('catalog-version'))

    for model in [User, BloggerProfile, Review]:
        for signal in [post_save, post_delete]:
            signal.connect(invalidate, sender=model, weak=False, dispatch_uid='catalog-refresh')


class SearchParams(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=120)
    platform = serializers.CharField(required=False, allow_blank=True, max_length=50)
    category = serializers.CharField(required=False, allow_blank=True, max_length=100)
    city = serializers.CharField(required=False, allow_blank=True, max_length=120)
    price_min = serializers.IntegerField(required=False, min_value=0)
    price_max = serializers.IntegerField(required=False, min_value=0)
    subscribers_min = serializers.IntegerField(required=False, min_value=0)
    subscribers_max = serializers.IntegerField(required=False, min_value=0)
    female_percent = serializers.IntegerField(required=False, min_value=0, max_value=100)
    male_percent = serializers.IntegerField(required=False, min_value=0, max_value=100)
    age_min = serializers.IntegerField(required=False, min_value=0, max_value=100)
    age_max = serializers.IntegerField(required=False, min_value=0, max_value=100)
    verified = serializers.BooleanField(required=False)
    ordering = serializers.ChoiceField(required=False, choices=['price', '-price', 'subscribers', '-subscribers', '-rating', 'rating', 'username'])
    def validate(self, data):
        for key in ['price', 'subscribers', 'age']:
            if key+'_min' in data and key+'_max' in data and data[key+'_min'] > data[key+'_max']:
                raise serializers.ValidationError('Нижняя граница диапазона не может быть больше верхней.')
        return data


def search_bloggers(params):
    s = SearchParams(data=params)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    qs = BloggerProfile.objects.filter(user__is_active=True).select_related('user').annotate(rating_value=Avg('user__received_reviews__rating'), reviews_count=Count('user__received_reviews', distinct=True))
    if d.get('q'):
        term = d['q'].lower()
        qs = qs.alias(login_lower=FoldText('user__username'), name_lower=FoldText('user__first_name'))
        qs = qs.filter(Q(login_lower__contains=term) | Q(name_lower__contains=term))
    for f in ['platform', 'category', 'city']:
        if d.get(f):
            alias = f + '_lower'
            qs = qs.alias(**{alias:FoldText(f)}).filter(**{alias:d[f].lower()})
    for f in ['price', 'subscribers']:
        for bound, lookup in [('min', 'gte'), ('max', 'lte')]:
            if f+'_'+bound in d:
                qs = qs.filter(**{f+'__'+lookup: d[f+'_'+bound]})
    if 'female_percent' in d:
        qs = qs.filter(female_percent__gte=d['female_percent'])
    if 'male_percent' in d:
        qs = qs.filter(female_percent__lte=100-d['male_percent'])
    if 'age_min' in d:
        qs = qs.filter(age_min__gte=d['age_min'])
    if 'age_max' in d:
        qs = qs.filter(age_max__lte=d['age_max'])
    if d.get('verified'):
        qs = qs.filter(is_verified=True)
    ordering = {'-rating': '-rating_value', 'rating': 'rating_value', 'username': 'user__username'}.get(d.get('ordering'), d.get('ordering', '-subscribers'))
    if ordering in ['rating_value', '-rating_value']:
        ordering = F('rating_value').desc(nulls_last=True) if ordering.startswith('-') else F('rating_value').asc(nulls_last=True)
    return qs.order_by(ordering, 'id')
