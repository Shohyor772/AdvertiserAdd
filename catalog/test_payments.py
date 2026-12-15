from unittest.mock import Mock, patch
from uuid import uuid4
from django.test import override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase
from users.models import User
from .models import BloggerProfile, Deal, Dispute, LedgerEntry, Payment, Proposal
from .services import complete, confirm_test_payment, resolve_dispute, wallet_summary
from .tasks import sync_payments
from .gateway import money


class PaymentFixture(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ad = User.objects.create_user('buyer', user_type='advertiser')
        cls.author = User.objects.create_user('author')
        cls.admin = User.objects.create_user('staff', is_staff=True)
        profile = BloggerProfile.objects.create(user=cls.author)
        proposal = Proposal.objects.create(advertiser=cls.ad, blogger=profile, price=1000, status='agreed')
        cls.deal = Deal.objects.create(proposal=proposal, amount=1000, commission=100)


@override_settings(DEBUG=True, PAYMENT_MODE='test')
class WalletTests(PaymentFixture):
    def test_balance_and_idempotent_topup(self):
        self.client.force_authenticate(self.ad)
        Deal.objects.update(amount=120000, commission=12000)
        with self.assertRaises(ValidationError):
            confirm_test_payment(self.deal.pk, self.ad)
        key = str(uuid4())
        for _ in range(2):
            result = self.client.post('/api/wallet/', {'key':key, 'amount':1})
            self.assertEqual(result.data['available'], 150000)
        confirm_test_payment(self.deal.pk, self.ad)
        self.assertEqual(wallet_summary(self.ad)['held'], 120000)
        self.assertEqual(wallet_summary(self.ad)['available'], 30000)
        self.client.force_authenticate(self.author)
        self.assertEqual(self.client.post('/api/wallet/', {'key':key}).status_code, 403)
        self.assertEqual(wallet_summary(self.author)['available'], 0)
        Deal.objects.update(status='submitted')
        complete(self.deal.pk, self.ad)
        self.assertEqual(wallet_summary(self.author)['available'], 108000)
        self.assertEqual(wallet_summary(self.ad)['held'], 0)

    def test_dispute_preserves_reserve_and_refunds(self):
        confirm_test_payment(self.deal.pk, self.ad)
        Deal.objects.update(status='disputed')
        dispute = Dispute.objects.create(deal=self.deal, reason='wrong post')
        self.assertEqual(wallet_summary(self.ad)['held'], 1000)
        resolve_dispute(dispute.pk, self.admin, 'advertiser', 'refund')
        self.assertEqual(wallet_summary(self.ad)['available'], 100000)
        self.assertEqual(wallet_summary(self.author)['available'], 0)


@override_settings(DEBUG=True, PAYMENT_MODE='yookassa_test', YOOKASSA_SECRET='test_dummy', YOOKASSA_SHOP_ID='123')
class GatewayTests(PaymentFixture):
    def setUp(self):
        self.client.force_authenticate(self.ad)
        self.url = f'/api/deals/{self.deal.pk}/'
        self.transport = self.enterContext(patch('catalog.gateway.requests.request'))
        self.transport.side_effect = self.provider
        self.status = 'pending'
        self.result = 'pending'
        self.test_mode = True
        self.amount = 1000

    def provider(self, method, url, **kwargs):
        resource = url.split('/v3/')[1].split('/')[0]
        data = {'id':resource, 'test':self.test_mode, 'deal':{'id':'deals'}}
        if resource == 'payments':
            data.update(status=self.status, amount=money(self.amount), paid=self.status=='succeeded',
                        metadata={'order_id':str(Payment.objects.get().key)},
                        confirmation={'confirmation_url':'https://yoomoney.ru/checkout/demo'})
            data['deal']['settlements'] = [{'type':'payout','amount':money(900)}]
        elif resource == 'payouts':
            data.update(status=self.result, amount=money(900))
        elif resource == 'refunds':
            del data['test']
            data.update(status=self.result, amount=money(1000), payment_id='payments')
        return Mock(status_code=200, json=lambda:data)

    def checkout(self):
        response = self.client.post(self.url+'pay/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['confirmation_url'], 'https://yoomoney.ru/checkout/demo')

    def test_webhook_cannot_forge_payment_or_double_pay(self):
        self.checkout()
        self.client.force_authenticate(None)
        event = {'object':{'id':'payments', 'status':'succeeded'}}
        self.client.post('/api/payments/notifications/', event, format='json')
        self.assertFalse(LedgerEntry.objects.exists())
        self.status = 'succeeded'
        self.amount = 1
        sync_payments()
        self.assertFalse(LedgerEntry.objects.exists())
        self.amount = 1000
        for _ in range(2):
            self.client.post('/api/payments/notifications/', event, format='json')
        self.assertEqual(LedgerEntry.objects.count(), 1)
        Deal.objects.update(status='submitted')
        complete(self.deal.pk, self.ad)
        sync_payments()
        self.assertEqual(Deal.objects.get().status, 'settling')
        self.result = 'succeeded'
        sync_payments()
        sync_payments()
        self.assertEqual(Deal.objects.get().status, 'completed')
        self.assertEqual(LedgerEntry.objects.get(kind='payout').amount, 900)
        self.assertEqual(wallet_summary(self.author)['available'], 0)

    def test_refund_only_after_confirmation(self):
        self.checkout()
        self.status = 'succeeded'
        sync_payments()
        Deal.objects.update(status='disputed')
        dispute = Dispute.objects.create(deal=self.deal, reason='wrong post')
        resolve_dispute(dispute.pk, self.admin, 'advertiser', 'refund')
        self.result = 'canceled'
        sync_payments()
        self.assertEqual(Payment.objects.get().status, 'refund_failed')
        self.result = 'succeeded'
        self.client.post(self.url+'sync/', {'retry':True}, format='json')
        self.assertEqual(LedgerEntry.objects.get(kind='refund').amount, 1000)
        self.assertEqual(Deal.objects.get().status, 'refunded')

    def test_reject_live_keys_and_responses(self):
        with override_settings(YOOKASSA_SECRET='live_dummy'):
            self.assertEqual(self.client.post(self.url+'pay/').status_code, 503)
        self.transport.assert_not_called()
        self.test_mode = False
        self.assertEqual(self.client.post(self.url+'pay/').status_code, 503)
        self.assertFalse(LedgerEntry.objects.exists())
