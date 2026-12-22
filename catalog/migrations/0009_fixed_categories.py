from django.db import migrations, models


# Keep this snapshot fixed when the live list changes in future migrations.
CATEGORIES = (
    'Авто и мото', 'Бизнес и финансы', 'Дом и интерьер', 'Еда и кулинария',
    'Животные', 'Здоровье', 'Игры', 'Кино и сериалы', 'Красота', 'Мода',
    'Музыка', 'Наука', 'Новости', 'Образование', 'Психология', 'Путешествия',
    'Развлечения', 'Семья и дети', 'Спорт', 'Технологии', 'Фитнес',
    'Хобби и творчество', 'Разное',
)
CATEGORY_CHOICES = [(name, name) for name in CATEGORIES]


def normalize_existing_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    names = {category.casefold(): category for category in CATEGORIES}
    names.update({
        'зож': 'Здоровье',
        'бизнес': 'Бизнес и финансы',
        'финансы': 'Бизнес и финансы',
        'еда': 'Еда и кулинария',
        'кулинария': 'Еда и кулинария',
        'кино': 'Кино и сериалы',
        'technology': 'Технологии',
    })

    def canonical(value):
        return names.get(' '.join(value.split()).casefold(), 'Разное')

    for model_name in ('BloggerProfile', 'Campaign'):
        records = apps.get_model('catalog', model_name).objects.using(database)
        previous = list(
            records.exclude(category__in=CATEGORIES).order_by().values_list('category', flat=True).distinct()
        )
        for value in previous:
            records.filter(category=value).update(category=canonical(value))

    searches = apps.get_model('catalog', 'SavedSearch').objects.using(database)
    for search in searches.iterator():
        if not isinstance(search.filters, dict):
            continue
        current = search.filters.get('category')
        if isinstance(current, str) and current.strip():
            updated = canonical(current)
            if current != updated:
                search.filters['category'] = updated
                search.save(using=database, update_fields=['filters'])


class Migration(migrations.Migration):
    dependencies = [('catalog', '0008_sandbox_accounts')]

    operations = [
        migrations.RunPython(normalize_existing_categories, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='bloggerprofile',
            name='category',
            field=models.CharField(choices=CATEGORY_CHOICES, default='Разное', max_length=100),
        ),
        migrations.AlterField(
            model_name='campaign',
            name='category',
            field=models.CharField(choices=CATEGORY_CHOICES, max_length=100),
        ),
        migrations.AddConstraint(
            model_name='bloggerprofile',
            constraint=models.CheckConstraint(
                condition=models.Q(category__in=CATEGORIES), name='blogger_category_allowed',
            ),
        ),
        migrations.AddConstraint(
            model_name='campaign',
            constraint=models.CheckConstraint(
                condition=models.Q(category__in=CATEGORIES), name='campaign_category_allowed',
            ),
        ),
    ]
