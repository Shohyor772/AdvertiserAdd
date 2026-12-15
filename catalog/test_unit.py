"""Изолированные проверки бизнес-правил. SimpleTestCase запрещает запросы к БД."""
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import PermissionDenied, ValidationError

from .search import SearchParams
from .serializers import validate_file, validate_inn
from .services import agreement, participant, settle_locked
from .tasks import check_fraud


class InputTests(SimpleTestCase):
    def test_valid_inn(self):
        """F-02. ИНН с верными контрольными цифрами проходит проверку."""
        for inn in ("0000000018", "000000000184"):
            with self.subTest(inn=inn):
                self.assertEqual(validate_inn(inn), inn)

    def test_wrong_checksum(self):
        """F-02. Замена последней цифры ИНН приводит к отказу."""
        with self.assertRaises(ValidationError):
            validate_inn("000000000185")

    def test_invalid_inn_format(self):
        """F-02. Пустая строка, буквы и одинаковые цифры запрещены."""
        for inn in ("", "123", "0000000000", "000000001A"):
            with self.subTest(inn=inn), self.assertRaises(ValidationError):
                validate_inn(inn)

    def test_exact_price(self):
        """F-03. Границы цены могут совпадать."""
        query = SearchParams(data={"price_min": "7000", "price_max": "7000"})
        self.assertTrue(query.is_valid(), query.errors)
        self.assertEqual(query.validated_data["price_min"], 7000)

    def test_reversed_range(self):
        """F-03. Минимум не может превышать максимум."""
        for field in ("price", "age", "subscribers"):
            query = SearchParams(data={field + "_min": 35, field + "_max": 18})
            with self.subTest(field=field):
                self.assertFalse(query.is_valid())
                self.assertIn("non_field_errors", query.errors)

    def test_unknown_ordering(self):
        """F-04. Сортировка по закрытому полю отклоняется."""
        query = SearchParams(data={"ordering": "user__email"})
        self.assertFalse(query.is_valid())
        self.assertIn("ordering", query.errors)

    def test_brief_limit(self):
        """F-05. PDF размером ровно 10 МиБ проходит, на байт больше отклоняется."""
        brief = SimpleNamespace(name="brief.PDF", size=10 * 1024 * 1024)
        self.assertIs(validate_file(brief), brief)
        brief.size += 1
        with self.assertRaises(ValidationError):
            validate_file(brief)

    def test_disallowed_extension(self):
        """F-05. Проверяется последнее расширение файла."""
        with self.assertRaises(ValidationError):
            validate_file(SimpleNamespace(name="brief.pdf.exe", size=30))


class DealTests(SimpleTestCase):
    def setUp(self):
        self.brand = SimpleNamespace(pk=1, is_staff=False)
        self.author = SimpleNamespace(pk=2, is_staff=False)
        self.proposal = SimpleNamespace(
            pk=10, advertiser_id=1, blogger=SimpleNamespace(user_id=2),
            status="sent", price=7000, counter_price=15000, last_offer_by_id=2, save=Mock(),
        )
        self.deal = SimpleNamespace(
            proposal=self.proposal, proposal_id=10, status="submitted", amount=15000,
            commission=1500, save=Mock(),
            payment=SimpleNamespace(status="held", is_test=True, gateway="local", save=Mock()),
        )

    def test_private_chat(self):
        """F-06. Посторонний рекламодатель не может читать чужой чат."""
        stranger = SimpleNamespace(pk=3, is_staff=False)
        with self.assertRaises(PermissionDenied):
            participant(self.proposal, stranger)

    def test_staff_access_is_explicit(self):
        """F-15. Сотруднику нужен сценарий с разрешённым доступом поддержки."""
        staff = SimpleNamespace(pk=4, is_staff=True)
        with self.assertRaises(PermissionDenied):
            participant(self.proposal, staff)
        participant(self.proposal, staff, staff=True)

    def test_own_offer(self):
        """F-07. Блогер не может принять собственную встречную цену."""
        with self.assertRaises(ValidationError):
            agreement(self.proposal, self.author)
        self.proposal.save.assert_not_called()
        self.assertEqual(self.proposal.status, "sent")

    @override_settings(COMMISSION_PERCENT=10)
    @patch("catalog.services.notify")
    @patch("catalog.services.Deal.objects.create")
    def test_counter_price(self, create, notify):
        """F-07. Согласованы 15 000 вместо 7 000, комиссия равна 1 500."""
        agreement(self.proposal, self.brand)
        create.assert_called_once_with(proposal=self.proposal, amount=15000, commission=1500)
        self.assertEqual(self.proposal.status, "agreed")
        self.assertEqual(self.proposal.price, 15000)
        self.assertEqual({c.args[0] for c in notify.call_args_list}, {1, 2})

    def test_no_reserve(self):
        """F-08. Без подтверждённого резерва расчёт запрещён."""
        self.deal.payment.status = "pending"
        with self.assertRaises(ValidationError):
            settle_locked(self.deal)
        self.deal.save.assert_not_called()

    @patch("catalog.services.notify")
    @patch("catalog.services.LedgerEntry.objects.create")
    def test_payout(self, write, notify):
        """F-11. Автору начисляется 13 500, сервису 1 500. Повтор запрещён."""
        settle_locked(self.deal)
        self.assertEqual(write.call_args_list, [
            call(deal=self.deal, kind="payout", amount=13500),
            call(deal=self.deal, kind="commission", amount=1500),
        ])
        self.assertEqual(self.deal.status, "completed")
        self.assertEqual(self.deal.payment.status, "paid")
        with self.assertRaises(ValidationError):
            settle_locked(self.deal)
        self.assertEqual(write.call_count, 2)

    @patch("catalog.services.notify")
    @patch("catalog.services.LedgerEntry.objects.create")
    def test_refund(self, write, notify):
        """F-16. Возврат всей суммы без выплаты и комиссии."""
        self.deal.status = "disputed"
        settle_locked(self.deal, refund=True)
        write.assert_called_once_with(deal=self.deal, kind="refund", amount=15000)
        self.assertEqual(self.deal.status, "refunded")


class FraudTests(SimpleTestCase):
    def setUp(self):
        self.profile = SimpleNamespace(
            user_id=2, subscribers=5000, views=50, engagement_rate=30, price=7000,
            age_min=18, age_max=34, female_percent=60, is_verified=False,
            fraud_status="unverified", save=Mock(),
        )
        self.enterContext(patch("catalog.tasks.BloggerProfile.objects.get", return_value=self.profile))
        self.notify = self.enterContext(patch("catalog.tasks.notify"))

    def test_threshold(self):
        """F-18. Ровно 1% просмотров и ER 30% допустимы, галочка не выдаётся."""
        self.assertEqual(check_fraud.run(2), "clear")
        self.assertFalse(self.profile.is_verified)
        self.notify.assert_not_called()

    def test_below_threshold(self):
        """F-18. 49 просмотров на 5 000 подписчиков дают одно предупреждение."""
        self.profile.views = 49
        self.profile.is_verified = True
        self.assertEqual(check_fraud.run(2), "suspicious")
        self.assertFalse(self.profile.is_verified)
        check_fraud.run(2)
        self.notify.assert_called_once()

    def test_high_engagement(self):
        """F-18. При ER выше 30% отчёт объясняет причину предупреждения."""
        self.profile.engagement_rate = 30.1
        self.assertEqual(check_fraud.run(2), "suspicious")
        self.assertIn("ER", self.profile.fraud_notes)
