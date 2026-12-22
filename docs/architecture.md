# Архитектура и схемы финальной учебной версии

Порядок запуска и восстановления описан в [настройках стенда](local-setup.md).

По умолчанию регистрация и расчёты автономны. Подключение соцсетей и тестовой ЮKassa включается отдельно.

## Компоненты локального запуска

Для сдачи второй недели подготовлен [комплект UML](uml/README.md): варианты использования, компоненты, последовательность тестового резерва и состояния сделки. Доступны изображения PNG и редактируемые исходники PlantUML. Приведённые ниже Mermaid-схемы дополняют этот комплект.

```mermaid
flowchart LR
    B[Блогер] --> UI[React / Vite]
    A[Рекламодатель] --> UI
    M[Администратор] --> UI
    M --> ADM[Django Admin]
    UI -->|REST / JWT| API[Django REST Framework]
    ADM --> S[Сервисы переходов сделки]
    API --> S
    API --> DB[(PostgreSQL)]
    S --> DB
    API --> CACHE[Redis или локальный кеш]
    API -->|проверка прав| FILES[Приватные файлы в media]
    SERVER[Django runserver] --> LOCAL[Локальный планировщик]
    LOCAL --> TASKS[Задачи автоприёмки и подбора]
    TASKS --> S
    TASKS --> DB
    LOCAL --> BACKUP[Суточный pg_dump]
    DB --> BACKUP
    S --> TEST[Учебный журнал операций в базе]
```

React обращается к API по HTTP или HTTPS. Сервер проверяет JWT, роли и принадлежность объекта. Финансовые операции используют блокировки строк PostgreSQL. Redis хранит кеш каталога и сессий. В Docker фоновую обработку можно передать Celery.

| Компонент | Фактический статус |
|---|---|
| React/Vite, Django REST API, PostgreSQL | Подготовленный стенд |
| Redis, планировщик, media и backups | Для Windows используется Redis через WSL |
| SQLite | Запасной режим для нового клона и изолированных браузерных тестов |
| Redis/Celery Worker/Beat | Необязательный инфраструктурный вариант вне основного учебного режима; не требуется для защиты |
| Google, YouTube, Telegram и тестовая ЮKassa | Включаются независимо при наличии ключей |

## Карта пользовательских сценариев

Ниже показаны связи действий в учебном режиме. Редактируемые схемы и изображения находятся в [комплекте UML](uml/README.md).

```mermaid
flowchart LR
    Advertiser[Рекламодатель] --> Register[Регистрация / подтверждение email]
    Blogger[Блогер] --> Register
    Blogger --> DemoLogin[Демовход Google, YouTube или Telegram]
    Blogger --> Profile[Ручное заполнение профиля]
    Profile --> Categories[Общий справочник тематик]
    Advertiser --> Search[Расширенный поиск / сортировки / CSV]
    Advertiser --> Campaign[Создать кампанию]
    Search --> Categories
    Campaign --> Categories
    Campaign --> Match[Подбор и уведомления]
    Match --> Blogger
    Advertiser --> Proposal[Отправить ТЗ и цену]
    Proposal --> Chat[Создать переписку]
    Blogger --> Negotiate[Встречная цена / согласие / отказ]
    Negotiate --> Chat
    Advertiser --> Reserve[Тестовый резерв]
    Blogger --> Submit[Сдать публикацию]
    Advertiser --> Accept[Принять / отправить на доработку]
    Accept --> Reviews[Взаимные отзывы / рейтинг]
    Advertiser --> Dispute[Открыть спор / доказательства]
    Admin[Администратор] --> Resolve[Материалы / решение / тестовая выплата или возврат]
    Dispute --> Resolve
    Blogger --> Reviews
    Admin --> Moderate[Пользователи / блокировки / проверка профилей]
    Profile --> Quality[Локальный отчёт статистики]
    Campaign --> Response[Сохранённый отклик блогера]
    Blogger --> Response
```

## Основные связи данных

```mermaid
erDiagram
    USER ||--o{ WALLET_CREDIT : funds
    USER ||--o| BLOGGER_PROFILE : owns
    USER ||--o{ CAMPAIGN : creates
    CAMPAIGN ||--o{ CAMPAIGN_RESPONSE : receives
    BLOGGER_PROFILE ||--o{ CAMPAIGN_RESPONSE : submits
    USER ||--o{ PROPOSAL : sends
    BLOGGER_PROFILE ||--o{ PROPOSAL : receives
    CAMPAIGN o|--o{ PROPOSAL : groups
    PROPOSAL ||--o{ CHAT_MESSAGE : contains
    USER ||--o{ CHAT_MESSAGE : writes
    PROPOSAL ||--o| DEAL : becomes
    DEAL ||--o| PAYMENT : records
    DEAL ||--o{ LEDGER_ENTRY : contains
    DEAL ||--o| DISPUTE : may_have
    DEAL ||--o{ REVIEW : receives
    USER ||--o{ REVIEW : authors
    USER ||--o{ REVIEW : is_rated_by
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ SAVED_SEARCH : saves
```

Имена на схеме соответствуют моделям в `users/models.py` и `catalog/models.py`. Связь кампании с предложением необязательна. `SocialIdentity` сохраняется в схеме базы для совместимости отключённых адаптеров и не участвует в учебных сценариях. Картинка `docs/images/er-diagram.png` относится к раннему этапу проектирования; актуальная схема данных приведена здесь.

## Состояния сделки

```mermaid
stateDiagram-v2
    [*] --> awaiting_payment: другая сторона принимает цену
    awaiting_payment --> in_progress: создание тестового резерва
    in_progress --> submitted: блогер сдаёт HTTPS-ссылку
    submitted --> revision: рекламодатель указывает замечания
    revision --> submitted: повторная сдача
    submitted --> completed: приёмка / прошло 3 дня
    in_progress --> disputed: рекламодатель открывает спор
    submitted --> disputed: рекламодатель открывает спор
    revision --> disputed: рекламодатель открывает спор
    disputed --> completed: администратор в пользу блогера
    disputed --> refunded: администратор в пользу рекламодателя
    submitted --> settling: тестовый шлюз
    disputed --> settling: решение по спору через шлюз
    settling --> completed: выплата подтверждена
    settling --> refunded: возврат подтверждён
    completed --> [*]
    refunded --> [*]
```

## Последовательность создания учебного резерва

```mermaid
sequenceDiagram
    actor A as Рекламодатель
    participant UI as React
    participant API as Django
    participant DB as База данных
    actor B as Блогер
    A->>UI: Создать тестовый резерв
    UI->>API: POST /api/deals/id/pay/ + JWT
    API->>API: Проверить DEBUG, PAYMENT_MODE=test, роль и состояние
    API->>DB: Блокировка сделки и плательщика, проверка остатка
    API->>DB: Payment(held), Ledger(hold), Deal(in_progress)
    API->>DB: Уведомление блогеру
    API->>DB: COMMIT
    API-->>UI: Статус «В работе», is_test=true
    B->>API: Получить уведомления / открыть чат
    API-->>B: Тестовый резерв создан
```

В режиме тестовой ЮKassa браузер получает адрес подтверждения. По уведомлению, кнопке или таймеру сервер сам запрашивает результат у шлюза. Статус меняется после проверки идентификатора, суммы, валюты и привязки платежа к сделке.

## Ключевые решения

- Старые `User`, `BloggerProfile`, `Proposal` сохранены. Новые сущности добавляются миграциями; внешние ключи финансовых записей используют PROTECT.
- Единые сервисы переходов вызываются из API, админки и фоновых заданий. Для PostgreSQL блокируется строка сделки; уникальные ограничения предотвращают повторные проводки одного вида и отзывы одного автора.
- Содержимое SQLite перенесено в PostgreSQL с построчной сверкой. Старый файл сохранён.
- JWT короткоживущий, refresh вращается и может быть отозван. Проверяются роль и принадлежность объекта; JWT не помещаются в URL.
- Файлы ТЗ и доказательств не публикуются через `/media/`. Скачивание требует участия в сделке или прав администратора и принудительного attachment.
- Локальная проверка статистики ищет аномалии самозаявленных метрик. Отсутствие аномалии не переводит профиль в «проверен» и не доказывает отсутствие ботов.
- Демопрофиль привязывается к браузеру. Для импорта реальной статистики нужно разрешение провайдера.

## Дополнения завершённой учебной версии

- Автономное подтверждение email включено. Социальный вход настраивается отдельно. Swagger использует локальные статические ресурсы.
- Локальный daemon-планировщик запускается вместе с runserver, выполняет автоприёмку/подбор/эвристики раз в минуту и суточный backup. В тестовом сервере планировщик отключён, чтобы сценарии были детерминированными.
- `CampaignResponse` сохраняет уникальный отклик блогера в базе. Кампания хранит возрастные ограничения; её подобранные профили и отклики доступны владельцу, а предложение может ссылаться на кампанию.
- Модерация доступна staff-пользователям в React. Блокировка хранится отдельно от неподтверждённого email, действия журналируются, администраторские аккаунты защищены от изменения через эту панель.
- Локальный отчёт качества содержит найденные аномалии, время проверки и источник данных. Автоматическая проверка не выставляет is_verified: подтверждение выполняет модератор.
