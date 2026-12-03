from dataclasses import replace
from datetime import UTC, datetime
import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from backend.retrobites.adapters.in_memory import (InMemoryAuthenticator, InMemoryCartRepository,
                                                   InMemoryMenuRepository, InMemoryOrderRepository)
from backend.retrobites.adapters.postgres_order import PostgresOrderRepository
from backend.retrobites.demo_app import create_demo_app, SimulatedPaymentGateway
from backend.retrobites.errors import Conflict
from backend.retrobites.models import (Cart, CartItem, Customization, MenuItem, Money, Order, OrderItemSnapshot,
                                      OrderStatus, OwnerKind, OwnerRef, PaymentResult, PaymentStatus, Totals)
from tests.backend.test_postgres_cart import request, ScriptedConnection


class CheckedSql(ScriptedConnection):
    def execute(self, sql, args=()):
        if sql.count('%s') != len(args):
            raise AssertionError('SQL placeholder/argument mismatch')
        return super().execute(sql, args)


class OrderPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.owner = OwnerRef(OwnerKind.GUEST, 'guest-test')
        self.cart = Cart('cart-test', 'a'*64, self.owner, (CartItem('line', 'burger', 2, ('cheese',), 'No salt'),), 1)
        self.option = Customization('cheese', 'Cheese', Money(25, 'USD'))
        self.menu_item = MenuItem('burger', 'Burger', Money(100, 'USD'), customizations=(self.option,))
        totals = Totals(Money(250,'USD'), Money(0,'USD'), Money(0,'USD'), Money(0,'USD'), Money(250,'USD'))
        self.order = Order('order-test', self.owner, 'b'*64,
                           (OrderItemSnapshot('burger','Burger',Money(100,'USD'),2,('cheese',),'No salt','snapshot',(self.option,)),),
                           totals, {'type':'pickup'}, {'name':'Test','email':'test@example.invalid','phone':'555-0100'})

    def test_atomic_checkout_persists_snapshots_options_and_consumes_cart(self):
        db = CheckedSql([{'id':7}, {'cart_id':8}, None, {'order_id':9}, None,
                         {'menu_item_id':10}, {'order_item_id':11}, None, None, None])
        repo = PostgresOrderRepository(db)
        with patch('backend.retrobites.adapters.postgres_order.PostgresCartRepository.get_by_public_id', return_value=self.cart), \
             patch('backend.retrobites.adapters.postgres_order.PostgresMenuRepository.list', return_value=[self.menu_item]):
            def build(cart, menu):
                self.assertEqual(self.cart, cart)
                self.assertEqual(25, menu.get('burger').customizations[0].price_adjustment.amount)
                return self.order
            claim = repo.begin_checkout('cart-test', 1, 'key', 'f'*64, self.owner, build)
        self.assertTrue(claim.created)
        self.assertTrue(db.committed)
        insert = next(args for sql,args in db.calls if 'INSERT INTO order_items ' in sql)
        self.assertEqual(('snapshot',9,10,'Burger',100,2,200,'USD','No salt','burger','USD'), insert)
        self.assertTrue(any('INSERT INTO order_item_options' in sql for sql,_ in db.calls))
        self.assertIn("status = 'checked_out'", db.calls[-1][0])

    def test_replay_precedes_consumed_cart_and_rejects_changed_payload(self):
        for fingerprint in ('f'*64, 'e'*64):
            db = CheckedSql([{'id':7}, {'cart_id':8}, {'public_id':'order-test','request_fingerprint':'f'*64}])
            repo = PostgresOrderRepository(db)
            with patch.object(repo, '_load', return_value=self.order):
                if fingerprint == 'f'*64:
                    claim = repo.begin_checkout('cart-test', 0, 'key', fingerprint, self.owner, lambda *_: self.fail('replay rebuilt order'))
                    self.assertFalse(claim.created)
                else:
                    with self.assertRaises(Conflict):
                        repo.begin_checkout('cart-test', 0, 'key', fingerprint, self.owner, None)
                    self.assertTrue(db.aborted)

    def test_failure_after_order_insert_rolls_back_and_does_not_consume_cart(self):
        db = CheckedSql([{'id':7}, {'cart_id':8}, None, {'order_id':9}, RuntimeError('write failure')])
        with patch('backend.retrobites.adapters.postgres_order.PostgresCartRepository.get_by_public_id', return_value=self.cart), \
             patch('backend.retrobites.adapters.postgres_order.PostgresMenuRepository.list', return_value=[self.menu_item]):
            with self.assertRaises(RuntimeError):
                PostgresOrderRepository(db).begin_checkout('cart-test',1,'key','f'*64,self.owner,lambda *_: self.order)
        self.assertTrue(db.aborted)
        self.assertFalse(any('UPDATE carts' in sql for sql,_ in db.calls))

    def test_stale_cart_does_not_create_order(self):
        db = CheckedSql([{'id':7}, {'cart_id':8}, None])
        with patch('backend.retrobites.adapters.postgres_order.PostgresCartRepository.get_by_public_id', return_value=self.cart):
            with self.assertRaises(Conflict):
                PostgresOrderRepository(db).begin_checkout('cart-test',0,'key','f'*64,self.owner,None)
        self.assertTrue(db.aborted)

    def test_payment_and_confirmation_commit_together(self):
        db = CheckedSql([dict(order_id=9,order_version=0,order_status='pending',total_cents=250,currency='USD'),None,None,None])
        repo = PostgresOrderRepository(db)
        with patch.object(repo, '_load', return_value=replace(self.order,status=OrderStatus.CONFIRMED,payment_status=PaymentStatus.PAID)):
            result = repo.record_payment('order-test', PaymentResult(PaymentStatus.PAID,'simulated_'+'a'*64),0)
        self.assertTrue(db.committed)
        self.assertEqual(OrderStatus.CONFIRMED,result.status)
        self.assertTrue(any('INSERT INTO payments' in sql for sql,_ in db.calls))
        self.assertTrue(any("'confirmed'" in sql for sql,_ in db.calls))

    def test_snapshot_read_uses_stored_values(self):
        now = datetime.now(UTC)
        row = dict(order_id=9,public_id='order-test',customer_subject=None,guest_subject='guest-test',
                   credential_digest='b'*64,currency='USD',subtotal_cents=250,discount_cents=0,tax_cents=0,
                   delivery_fee_cents=0,total_cents=250,fulfillment_type='pickup',requested_fulfillment_at=None,
                   customer_name='Test',customer_email='test@example.invalid',customer_phone='555-0100',
                   order_status='confirmed',payment_status='paid',provider_reference='simulated_'+'a'*64,
                   estimated_ready_at=now,estimated_delivery_at=None,updated_at=now,cancellation_reason=None,order_version=1)
        item = dict(order_item_id=11,public_id='snapshot',source_menu_item_public_id='burger',item_name_snapshot='Burger',
                    unit_price_cents=100,snapshot_currency='USD',quantity=2,special_instructions='No salt',
                    source_option_public_id='cheese',option_name_snapshot='Cheese',price_delta_cents=25)
        db = CheckedSql([row,[item]])
        order = PostgresOrderRepository(db).get_by_public_id('order-test')
        self.assertEqual(self.order.items,order.items)
        self.assertEqual(self.order.totals,order.totals)
        self.assertEqual(PaymentStatus.PAID,order.payment_status)


class DemoHttpTests(unittest.TestCase):
    def setUp(self):
        self.owner = OwnerRef(OwnerKind.GUEST,'guest-test')
        self.menu = InMemoryMenuRepository([MenuItem('burger','Burger',Money(100,'USD'))])
        self.carts = InMemoryCartRepository()
        self.orders = InMemoryOrderRepository(self.carts,self.menu)
        self.auth = InMemoryAuthenticator(guest_sessions={'demo-token':'guest-test'})
        with patch('backend.retrobites.demo_app.PostgresMenuRepository',return_value=self.menu), \
             patch('backend.retrobites.demo_app.PostgresCartRepository',return_value=self.carts), \
             patch('backend.retrobites.demo_app.PostgresOrderRepository',return_value=self.orders):
            self.app = create_demo_app('unused',authenticator=self.auth)
        self.headers = {'HTTP_X_GUEST_SESSION':'demo-token'}

    def test_menu_cart_totals_checkout_confirmation_and_replay(self):
        self.assertEqual(200,request(self.app,'/api/menu')[0])
        status,created = request(self.app,'/api/carts','POST',**self.headers)
        self.assertEqual(201,status)
        self.headers['HTTP_X_CART_TOKEN'] = created['accessToken']
        path = '/api/carts/'+created['cart']['id']
        status,cart = request(self.app,path+'/items','POST',{'menuItemId':'burger','quantity':2},**self.headers)
        self.assertEqual(200,status)
        order_input = dict(cartId=cart['id'],cartRevision=cart['revision'],fulfillment={'type':'pickup'})
        status,quote = request(self.app,'/api/pricing/quote','POST',order_input,**self.headers)
        self.assertEqual(200,status)
        self.assertEqual(200,quote['totals']['total']['amount'])
        body = dict(order=order_input,customer={'name':'Demo','email':'demo@example.invalid','phone':'555-0100'})
        self.headers['HTTP_IDEMPOTENCY_KEY'] = 'same-demo-order'
        status,result = request(self.app,'/api/checkout','POST',body,**self.headers)
        self.assertEqual(201,status,result)
        self.assertEqual('paid',result['payment']['status'])
        self.assertEqual((201,result),request(self.app,'/api/checkout','POST',body,**self.headers))
        status,confirmation = request(self.app,'/api/orders/'+result['orderId']+'/confirmation',HTTP_X_ORDER_TOKEN=result['accessToken'])
        self.assertEqual(200,status)
        self.assertEqual('confirmed',confirmation['status'])
        self.assertEqual(quote['totals'],confirmation['totals'])
        gateway = SimulatedPaymentGateway()
        self.assertEqual(PaymentStatus.PAID,gateway.get_status(result['payment']['sessionReference']).status)
        self.assertEqual(409,request(self.app,path+'/items','POST',{'menuItemId':'burger','quantity':1},**self.headers)[0])

    def test_no_advanced_routes_and_cors_preflight(self):
        for path in ('/api/staff/orders','/api/orders/test/tracking','/api/orders'):
            self.assertEqual(404,request(self.app,path)[0])
        captured = []
        result = self.app({'REQUEST_METHOD':'OPTIONS','HTTP_ORIGIN':'http://localhost:5173'},
                          lambda status,headers: captured.append((status,dict(headers))))
        self.assertEqual([b''],result)
        self.assertEqual('http://localhost:5173',captured[0][1]['Access-Control-Allow-Origin'])
        captured.clear()
        self.app({'REQUEST_METHOD':'OPTIONS','HTTP_ORIGIN':'http://other.invalid'},lambda s,h:captured.append(dict(h)))
        self.assertNotIn('Access-Control-Allow-Origin',captured[0])

    def test_manual_verifier_offline_with_fake_http_and_database(self):
        # Exercise the guide's whole procedure without a network/database call.
        from tools.demo import verify as verifier
        def fake_http(req, timeout):
            raw = req.data or b''
            env = {'REQUEST_METHOD':req.method, 'PATH_INFO':urlsplit(req.full_url).path,
                   'CONTENT_LENGTH':str(len(raw)), 'wsgi.input':io.BytesIO(raw)}
            for key,value in req.header_items():
                env['HTTP_'+key.upper().replace('-','_')] = value
            statuses = []
            data = b''.join(self.app(env,lambda status,_:statuses.append(status)))
            response = io.BytesIO(data)
            response.code = int(statuses[0].split()[0])
            return response
        db = CheckedSql([{'order_id':9,'total_cents':200,'order_status':'confirmed','cart_status':'checked_out'},
                         {'items':1,'options':0,'payments':1}])
        with patch.dict('os.environ',{'RETROBITES_DEMO_E2E':'1','RETROBITES_DEMO_GUEST_TOKEN':'demo-token'}), \
             patch.object(verifier,'urlopen',side_effect=fake_http), \
             patch.object(verifier,'PostgresCartConnection',return_value=db), \
             patch('builtins.print'):
            verifier.verify()
