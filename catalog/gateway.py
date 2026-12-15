"""YooKassa Safe Deal sandbox. The browser and webhook can only request reconciliation."""
import re
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from .integrations import ProviderUnavailable
from .models import Deal, Payment
from .services import record_hold, record_settlement, notify


def money(amount):
    return {'value': f'{amount}.00', 'currency': 'RUB'}


def ensure(condition):
    if not condition:
        raise ProviderUnavailable('Не удалось сверить данные тестовой операции с ЮKassa.')


def remote(resource, payment, payload=None, object_id=None):
    ensure(settings.DEBUG and settings.PAYMENT_MODE == 'yookassa_test' and payment.is_test
           and settings.YOOKASSA_SECRET.startswith('test_') and settings.YOOKASSA_SHOP_ID)
    url = 'https://api.yookassa.ru/v3/' + resource
    headers = {}
    if object_id:
        ensure(re.fullmatch(r'[A-Za-z0-9-]+', object_id))
        url += '/' + object_id
    else:
        headers['Idempotence-Key'] = f'{payment.key}-{resource}-{payment.settlement_attempt}'
    try:
        response = requests.request('GET' if object_id else 'POST', url, json=payload, headers=headers,
                                    auth=(settings.YOOKASSA_SHOP_ID, settings.YOOKASSA_SECRET),
                                    timeout=8, allow_redirects=False)
        ensure(response.status_code == 200)
        data = response.json()
    except (requests.RequestException, ValueError):
        raise ProviderUnavailable('Нет ответа от тестовой ЮKassa. Повторите проверку.') from None
    ensure(isinstance(data, dict) and isinstance(data.get('id'), str) and data['id'])
    ensure(not object_id or data['id'] == object_id)
    # Refund objects don't carry a test flag. Check against the original sandbox payment.
    ensure(data.get('test', resource == 'refunds') is True)
    return data


@transaction.atomic
def prepare(deal_id, user):
    if settings.PAYMENT_MODE != 'yookassa_test' or not settings.DEBUG:
        raise PermissionDenied()
    deal = Deal.objects.select_for_update().get(pk=deal_id)
    if deal.proposal.advertiser_id != user.pk:
        raise PermissionDenied()
    if deal.status != 'awaiting_payment' or deal.amount <= deal.commission:
        raise ValidationError('Оплата недоступна.')
    p, _ = Payment.objects.get_or_create(deal=deal, defaults={'gateway':'yookassa'})
    ensure(p.gateway == 'yookassa' and p.is_test)
    if p.status == 'canceled':
        p.status, p.key, p.provider_id, p.gateway_deal, p.confirmation_url = 'pending', uuid4(), None, '', ''
        p.save()


def check_payment(p, deal, data):
    ensure(data.get('amount') == money(deal.amount))
    ensure((data.get('deal') or {}).get('id') == p.gateway_deal)
    ensure((data.get('metadata') or {}).get('order_id') == str(p.key))
    ensure(data.get('deal', {}).get('settlements') == [
        {'type':'payout', 'amount':money(deal.amount - deal.commission)}])


@transaction.atomic
def reconcile(deal_id, checkout=False):
    deal = Deal.objects.select_for_update().get(pk=deal_id)
    p = Payment.objects.select_for_update().get(deal=deal)
    ensure(p.gateway == 'yookassa' and p.is_test)
    if p.status == 'pending' and deal.status == 'awaiting_payment':
        if not p.provider_id:
            if not checkout:
                return
            contract = remote('deals', p, {'type':'safe_deal', 'fee_moment':'deal_closed'})
            p.gateway_deal = contract['id']
            data = remote('payments', p, {
                'capture': True, 'amount': money(deal.amount), 'metadata': {'order_id':str(p.key)},
                'confirmation': {'type':'redirect', 'return_url':f'{settings.PUBLIC_URL}/#/chats/{deal.proposal_id}'},
                'deal': {'id':p.gateway_deal, 'settlements':[
                    {'type':'payout', 'amount':money(deal.amount - deal.commission)}]},
            })
            p.provider_id = data['id']
        else:
            data = remote('payments', p, object_id=p.provider_id)
        check_payment(p, deal, data)
        if data.get('status') == 'pending':
            url = (data.get('confirmation') or {}).get('confirmation_url') or p.confirmation_url
            parts = urlsplit(url)
            ensure(parts.scheme == 'https' and parts.hostname in {'yoomoney.ru','yookassa.ru'})
            p.confirmation_url = url
            p.save()
            return url
        p.confirmation_url = ''
        if data.get('status') == 'canceled':
            p.status = 'canceled'
            p.save()
            return
        ensure(data.get('status') == 'succeeded' and data.get('paid') is True)
        p.save()
        record_hold(deal, p)
    elif deal.status == 'settling' and p.status in ('paying', 'refunding'):
        refund = p.status == 'refunding'
        resource = 'refunds' if refund else 'payouts'
        amount = money(deal.amount if refund else deal.amount - deal.commission)
        if p.settlement_id:
            data = remote(resource, p, object_id=p.settlement_id)
        else:
            original = remote('payments', p, object_id=p.provider_id)
            check_payment(p, deal, original)
            ensure(original.get('status') == 'succeeded' and original.get('paid') is True)
            payload = {'amount':amount, 'payment_id':p.provider_id} if refund else {
                'amount':amount, 'deal':{'id':p.gateway_deal},
                'payout_destination_data':{'type':'yoo_money','account_number':'4100116075156746'},
            }
            data = remote(resource, p, payload)
        ensure(data.get('amount') == amount and (data.get('deal') or {}).get('id') == p.gateway_deal)
        ensure(not refund or data.get('payment_id') == p.provider_id)
        p.settlement_id = data['id']
        if data.get('status') == 'canceled':
            p.status = 'refund_failed' if refund else 'payout_failed'
            notify(deal.proposal.advertiser_id, 'Тестовый расчёт отменён ЮKassa. Резерв сохранён.',
                   f'#/chats/{deal.proposal_id}')
        p.save()
        if data.get('status') == 'succeeded':
            record_settlement(deal, refund)


@transaction.atomic
def retry_failed(deal_id):
    deal = Deal.objects.select_for_update().get(pk=deal_id)
    payment = Payment.objects.select_for_update().get(deal=deal)
    ensure(payment.gateway == 'yookassa' and payment.is_test and deal.status == 'settling')
    if payment.status not in ('payout_failed', 'refund_failed'):
        raise ValidationError('Нет отменённой операции для повтора.')
    payment.settlement_attempt += 1
    payment.settlement_id = ''
    payment.status = 'paying' if payment.status == 'payout_failed' else 'refunding'
    payment.save()
