"""Render the fixed UML presentation layouts using Pillow; editable models: docs/uml/*.puml.

The layouts below are maintained alongside the PlantUML sources, not parsed from them.
Run with Python + Pillow. No network or project database is used.
"""
from pathlib import Path
from math import atan2, cos, sin, pi
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'uml'
FONT = Path('C:/Windows/Fonts/arial.ttf')
BOLD = Path('C:/Windows/Fonts/arialbd.ttf')
INK, BLUE, LIGHT, GRAY = '#183247', '#205f91', '#eef5fa', '#526679'


class Canvas:
    def __init__(self, w, h, title, subtitle):
        self.im = Image.new('RGB', (w, h), 'white')
        self.d = ImageDraw.Draw(self.im)
        self.w, self.h = w, h
        self.text(w/2, 38, title, 32, bold=True)
        self.text(w/2, 85, subtitle, 20, fill=GRAY)

    def text(self, x, y, value, size=21, bold=False, fill=INK):
        font = ImageFont.truetype(str(BOLD if bold else FONT), size)
        self.d.multiline_text((x, y), value, font=font, fill=fill, anchor='mm', align='center', spacing=5)

    def line(self, points, dashed=False, arrow=False, fill=GRAY):
        if dashed:
            for (x1,y1),(x2,y2) in zip(points,points[1:]):
                distance=((x2-x1)**2+(y2-y1)**2)**.5
                for n in range(0,int(distance),17):
                    a,b=n/max(distance,1),min(n+9,distance)/max(distance,1)
                    self.d.line((x1+(x2-x1)*a,y1+(y2-y1)*a,x1+(x2-x1)*b,y1+(y2-y1)*b),fill=fill,width=2)
        else:
            self.d.line(points, fill=fill, width=2)
        if arrow:
            x,y=points[-1]; px,py=points[-2]; a=atan2(y-py,x-px)
            for offset in [-.42,.42]:
                self.d.line((x,y,x-14*cos(a+offset),y-14*sin(a+offset)),fill=fill,width=2)

    def box(self, x,y,w,h,label,kind='component'):
        if kind=='state':
            self.d.rounded_rectangle((x,y,x+w,y+h),radius=16,fill=LIGHT,outline=BLUE,width=2)
        else:
            self.d.rectangle((x,y,x+w,y+h),fill=LIGHT,outline=BLUE,width=2)
        if kind=='component':
            self.d.rectangle((x+w-29,y+10,x+w-12,y+32),outline=BLUE,width=2)
            for yy in [y+14,y+25]:
                self.d.rectangle((x+w-34,yy,x+w-25,yy+5),fill='white',outline=BLUE)
        self.text(x+w/2,y+h/2,label,21)

    def actor(self,x,y,label):
        self.d.ellipse((x-13,y-43,x+13,y-17),outline=INK,width=3)
        self.line([(x,y-17),(x,y+29)],fill=INK)
        self.line([(x-25,y),(x+25,y)],fill=INK)
        self.line([(x-24,y+58),(x,y+29),(x+24,y+58)],fill=INK)
        self.text(x,y+85,label,21,bold=True)

    def oval(self,x,y,w,h,label):
        self.d.ellipse((x-w/2,y-h/2,x+w/2,y+h/2),fill=LIGHT,outline=BLUE,width=2)
        self.text(x,y,label,21)

    def footer(self,text):
        self.text(self.w/2,self.h-28,text,18,fill=GRAY)

    def save(self,name):
        self.im.save(OUT / (name+'.png'))


def usecases():
    c=Canvas(1800,1640,'Диаграмма вариантов использования','AdvertiserAdd · автономная учебная версия')
    c.d.rectangle((230,145,1550,1430),outline=BLUE,width=2)
    c.text(890,178,'Веб-сервис рекламного сотрудничества',24,bold=True)
    c.actor(95,650,'Рекламо-\nдатель')
    c.actor(1685,520,'Блогер')
    c.actor(1685,1200,'Администратор')
    # Actor associations have no arrowheads: they do not encode execution order.
    cases=[
        (580,330,'Найти блогера\nФильтры и сортировка','A'),
        (580,470,'Создать кампанию','A'),
        (580,610,'Отправить предложение\nЦена и задание','A'),
        (580,750,'Создать тестовый резерв','A'),
        (580,890,'Принять результат /\nвернуть на доработку','A'),
        (580,1030,'Открыть спор','A'),
        (1190,330,'Заполнить профиль\nи статистику','B'),
        (1190,470,'Откликнуться\nна кампанию','B'),
        (1190,610,'Сдать работу\nСсылка на публикацию','B'),
        (1190,1030,'Рассмотреть спор\nи вынести решение','M'),
        (1190,1170,'Управлять пользователями\nи проверкой профилей','M'),
        (1190,1310,'Управлять доступом\nк аналитике','M'),
        (890,245,'Регистрация и вход','AB'),
        (1190,810,'Обсудить и согласовать\nусловия','AB'),
        (580,1280,'Оставить отзыв','AB'),
    ]
    for x,y,label,roles in cases:
        for role in roles:
            if role=='A' and label=='Регистрация и вход':
                c.line([(125,650),(280,650),(280,245),(700,245)],fill='#97a8b6')
                continue
            if role=='B' and label=='Регистрация и вход':
                c.line([(1655,520),(1510,520),(1510,245),(1080,245)],fill='#97a8b6')
                continue
            if role=='A' and label.startswith('Обсудить'):
                c.line([(125,650),(280,650),(280,810),(1000,810)],fill='#97a8b6')
                continue
            if role=='B' and label=='Оставить отзыв':
                c.line([(1655,520),(1510,520),(1510,1380),(780,1380),(780,1280),(770,1280)],fill='#97a8b6')
                continue
            if role=='A': start,end=(125,650),(x-190,y)
            elif role=='B': start,end=(1655,520),(x+190,y)
            else: start,end=(1655,1200),(x+190,y)
            c.line([start,end],fill='#97a8b6')
    for x,y,label,roles in cases: c.oval(x,y,380,92,label)
    c.text(890,1480,'Предусловия защищённых действий: вход выполнен, роль и доступ проверены.\nОтзыв — после завершения сделки. Расчёты — только тестовые.',22)
    c.footer('Актор — роль участника; овал — цель; линия — участие в сценарии. Порядок действий здесь не показан.')
    c.save('01-use-cases')


def components():
    c=Canvas(1700,1250,'Диаграмма компонентов','Локальный запуск · Python / Django + React + PostgreSQL + Redis')
    c.d.rectangle((40,240,380,520),outline=GRAY,width=2)
    c.text(210,265,'«executionEnvironment»\nБраузер',20)
    c.box(70,350,280,100,'React\nИнтерфейс')
    c.d.rectangle((450,155,1220,1040),outline=GRAY,width=2)
    c.text(835,190,'«executionEnvironment» Процесс Django / Python',22,bold=True)
    for args in [(510,300,270,110,'REST API\nDRF'),(900,300,270,110,'Сервисы операций\nservices.py'),(900,590,270,110,'Поиск и модели\nDjango ORM'),(510,850,270,110,'Локальный\nпланировщик'),(900,850,270,110,'Фоновые проверки\ntasks.py')]:c.box(*args)
    for args in [(1300,590,330,110,'«database»\nPostgreSQL'),(70,650,280,110,'«artifact»\nПриватные файлы'),(70,880,280,110,'«artifact»\nРезервные копии')]:c.box(*args,kind='artifact')
    c.box(1300,300,330,110,'Redis\nКеш каталога и сессий',kind='artifact')
    c.line([(645,300),(645,220),(1465,220),(1465,300)],dashed=True,arrow=True)
    c.text(1400,188,'Чтение / запись кеша',18)
    c.line([(350,380),(510,355)],dashed=True,arrow=True);c.text(425,315,'HTTP / JSON',18)
    c.line([(780,355),(900,355)],dashed=True,arrow=True);c.text(840,278,'Операции',18)
    c.line([(1035,410),(1035,590)],dashed=True,arrow=True);c.text(1115,500,'Изменения',18)
    c.line([(650,410),(650,645),(900,645)],dashed=True,arrow=True);c.text(755,610,'Чтение / запись',18)
    c.line([(1170,645),(1300,645)],dashed=True,arrow=True);c.text(1235,610,'SQL',18)
    c.line([(510,390),(410,390),(410,705),(350,705)],dashed=True,arrow=True);c.text(290,590,'Скачивание после\nпроверки прав',18)
    c.line([(780,905),(900,905)],dashed=True,arrow=True);c.text(840,830,'Запуск',18)
    c.line([(1035,850),(1035,700)],dashed=True,arrow=True);c.text(1110,775,'Подбор',18)
    c.line([(1170,905),(1195,905),(1195,270),(1035,270),(1035,300)],dashed=True,arrow=True);c.text(1100,235,'Автоприёмка',18)
    c.line([(510,925),(350,925)],dashed=True,arrow=True);c.text(425,980,'pg_dump',18)
    c.text(850,1100,'API проверяет JWT / сессию, роль и принадлежность объекта.\nPostgreSQL хранит сделки и журнал операций. Redis ускоряет повторный поиск.\nПланировщик запускается вместе с Django. Денежные операции учебные.',23)
    c.footer('Прямоугольник со значком — компонент; пунктирная стрелка — зависимость / использование.')
    c.save('02-components')


def sequence():
    c=Canvas(1800,1560,'Диаграмма последовательности','Создание тестового резерва · успешный сценарий')
    xs=[160,490,820,1150,1550]
    for x,label in zip(xs,['Рекламодатель','React','Django API','Сервис сделки','База данных']):
        c.box(x-135,155,270,78,label,kind='artifact')
        c.line([(x,233),(x,1400)],dashed=True,fill='#a4b3bf')
    c.text(900,280,'Предусловия: вход выполнен, условия согласованы, сделка ожидает оплаты; DEBUG=true, PAYMENT_MODE=test.',20)
    steps=[(0,1,360,'1. Создать тестовый резерв',False),(1,2,460,'2. POST /api/deals/{id}/pay/ + JWT',False),(2,3,600,'3. confirm_test_payment(id, user)',False),(3,4,730,'4. Загрузить сделку',False),(4,3,810,'5. Сделка и участники',True),(3,4,1010,'6. Payment: held; Ledger: hold; Deal: in_progress',False),(3,4,1110,'7. Сохранить уведомление блогеру',False),(3,2,1230,'8. Обновлённая сделка',True),(2,1,1310,'9. 200 + JSON',True),(1,0,1390,'10. Показать «В работе»',True)]
    c.d.rectangle((990,665,1745,1165),outline=BLUE,width=2)
    c.text(1060,687,'Транзакция',17,bold=True)
    for a,b,y,label,reply in steps:
        c.line([(xs[a],y),(xs[b],y)],dashed=reply,arrow=True)
        c.text((xs[a]+xs[b])/2,y-24,label,17)
    c.text(820,525,'Проверка токена\nи доступа',18)
    c.text(1350,895,'Проверить плательщика и статус.\nЗаблокировать строки сделки и плательщика.\nСверить доступный остаток с ценой.',17)
    c.text(900,1470,'Ошибка → отказ; изменения транзакции откатываются. Повторный резерв запрещён.\nНастоящих банковских операций нет. Блогер получает уведомление при следующем запросе.',21)
    c.footer('Сверху вниз — время; сплошные стрелки — вызовы, пунктирные — ответы.')
    c.save('03-reserve-sequence')


def states():
    c=Canvas(1750,1580,'Диаграмма состояний','Жизненный цикл учебной сделки')
    c.d.ellipse((862,143,888,169),fill=INK)
    c.line([(875,169),(875,240)],arrow=True)
    c.text(1125,200,'Условия приняты другой стороной',18)
    c.box(650,240,450,105,'Ожидание оплаты\nawaiting_payment',kind='state')
    c.box(650,450,450,105,'В работе\nin_progress',kind='state')
    c.box(650,690,450,105,'Сдано\nsubmitted',kind='state')
    c.box(80,690,370,105,'Доработка\nrevision',kind='state')
    c.box(1250,690,380,105,'Спор\ndisputed',kind='state')
    c.box(650,1190,450,105,'Завершено\ncompleted',kind='state')
    c.box(1250,1190,380,105,'Возврат\nrefunded',kind='state')
    c.line([(875,345),(875,450)],arrow=True);c.text(1100,399,'Тестовый резерв',19)
    c.line([(875,555),(875,690)],arrow=True);c.text(1030,620,'Сдача HTTPS-ссылки',19)
    c.line([(650,730),(450,730)],arrow=True);c.text(550,675,'Замечания',18)
    c.line([(265,795),(265,875),(875,875),(875,795)],arrow=True);c.text(540,905,'Повторная сдача',18)
    c.line([(1100,745),(1250,745)],arrow=True);c.text(1175,695,'Открыть спор',17)
    c.line([(1100,505),(1440,505),(1440,690)],arrow=True);c.text(1300,470,'Открыть спор',18)
    c.line([(265,690),(265,590),(1215,590),(1215,655),(1390,655),(1390,690)],arrow=True);c.text(465,560,'Открыть спор с доработки',18)
    c.line([(875,795),(875,1190)],arrow=True);c.text(600,1030,'Приёмка рекламодателем\nили автоприёмка\nспустя 3 дня после сдачи',20)
    c.line([(1440,795),(1440,1190)],arrow=True);c.text(1560,1010,'Решение\nв пользу\nрекламодателя',19)
    c.line([(1310,795),(1310,1125),(1100,1240)],arrow=True);c.text(1150,1060,'Решение в пользу\nблогера',19)
    for x in [875,1440]:
        c.line([(x,1295),(x,1370)],arrow=True)
        c.d.ellipse((x-17,1370,x+17,1404),outline=INK,width=2)
        c.d.ellipse((x-10,1377,x+10,1397),fill=INK)
    c.text(875,1470,'Во время спора обычная приёмка запрещена. Расчёты тестовые и однократные.\nАвтоприёмка выполняется при работающем планировщике.',22)
    c.footer('Скруглённый блок — состояние; стрелка — разрешённый переход; подпись — событие / условие.')
    c.save('04-deal-states')


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    for render in [usecases,components,sequence,states]: render()
    print('Rendered 4 UML diagrams to',OUT)
