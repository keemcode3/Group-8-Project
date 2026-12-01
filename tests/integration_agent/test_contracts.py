"""API contract and integration-tooling tests."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
module_spec = importlib.util.spec_from_file_location("integration_check", ROOT / "tools/integration/check.py")
check = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(check)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.spec = check.load(ROOT / "contracts/openapi.json")

    def test_contract_has_no_local_structure_or_reference_errors(self):
        self.assertEqual([], check.contract_errors(self.spec))

    def test_backend_operations_are_partial_and_provider_webhook_remains_proposed(self):
        operations = check.operations(self.spec)
        self.assertEqual(20, len(operations))
        partial = {
            op["operationId"]
            for op in operations.values()
            if op["x-implementation-status"] == "partial"
        }
        self.assertEqual({op["operationId"] for op in operations.values()} - {"payment_webhook"}, partial)
        webhook = self.spec["paths"]["/api/payments/webhook"]["post"]
        self.assertEqual("proposed", webhook["x-implementation-status"])
        self.assertTrue(all(op["x-implementation-status"] in {"partial", "proposed"} for op in operations.values()))

    def test_missing_parameter_is_rejected(self):
        self.spec['paths']['/api/carts/{cartId}']['get']['parameters'] = []
        self.assertTrue(any('path parameter' in x for x in check.contract_errors(self.spec)))

    def test_broken_reference_is_rejected(self):
        self.spec['components']['schemas']['Money']['properties']['currency'] = {'$ref': '#/components/schemas/Missing'}
        self.assertTrue(check.contract_errors(self.spec))

    def test_integer_money_does_not_accept_boolean_or_float(self):
        for amount in (True, 10.5, -1):
            self.assertTrue(check.validate_value(self.spec, {'$ref':'#/components/schemas/Money'}, {'amount':amount,'currency':'USD'}))
        self.assertEqual([], check.validate_value(self.spec, {'$ref':'#/components/schemas/Money'}, {'amount':1250,'currency':'USD'}))

    def test_mismatched_fields_and_required_fields_are_rejected(self):
        errors = check.validate_value(self.spec, {'$ref':'#/components/schemas/CartItemInput'}, {'item_id':'x','quantity':0})
        self.assertGreaterEqual(len(errors), 3)

    def test_special_instructions_limit_matches_backend(self):
        schema = {'$ref':'#/components/schemas/CartItemInput'}
        base = {'menuItemId':'burger','quantity':1}
        self.assertEqual([], check.validate_value(self.spec, schema, {**base, 'specialInstructions':'x' * 500}))
        self.assertTrue(check.validate_value(self.spec, schema, {**base, 'specialInstructions':'x' * 501}))

    def test_pickup_and_delivery_payloads(self):
        schema = {'$ref':'#/components/schemas/Fulfillment'}
        self.assertEqual([], check.validate_value(self.spec, schema, {'type':'pickup'}))
        self.assertTrue(check.validate_value(self.spec, schema, {'type':'delivery'}))
        address = {'line1':'1 Test Way','city':'Testville','region':'NY','postalCode':'00000','country':'US'}
        self.assertEqual([], check.validate_value(self.spec, schema, {'type':'delivery','address':address}))

    def test_unsupported_validation_fails_closed(self):
        self.assertTrue(check.validate_value(self.spec, {'type':'string','pattern':'^x$'}, 'anything'))

    def test_oneof_sibling_constraints_are_enforced(self):
        self.assertTrue(check.validate_value(self.spec, {'type':'integer','oneOf':[{'type':'string'}]}, 'wrong'))

    def test_missing_metadata_produces_report_instead_of_crashing(self):
        del self.spec['paths']['/api/menu']['get']['operationId']
        del self.spec['paths']['/api/menu']['get']['x-implementation-status']
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(check.review(Path(tmp), self.spec, {'bindings':[]})['blocking'])

    def test_removed_route_and_schema_changes_are_flagged(self):
        current = copy.deepcopy(self.spec)
        del current['paths']['/api/menu']
        current['components']['schemas']['Money']['properties']['amount']['type'] = 'string'
        self.assertEqual(2, len(check.breaking_changes(self.spec, current)))

    def test_documentation_only_change_does_not_break(self):
        current = copy.deepcopy(self.spec)
        current['paths']['/api/menu']['get']['description'] += ' More context.'
        self.assertEqual([], check.breaking_changes(self.spec, current))

    def test_changed_method_is_flagged(self):
        current = copy.deepcopy(self.spec)
        current['paths']['/api/menu']['post'] = current['paths']['/api/menu'].pop('get')
        self.assertTrue(check.breaking_changes(self.spec, current))

    def test_authentication_change_is_flagged(self):
        current = copy.deepcopy(self.spec)
        current['paths']['/api/menu']['get']['security'] = [{'staffBearer':[]}]
        self.assertTrue(check.breaking_changes(self.spec, current))

    def test_literal_client_and_provider_scanner(self):
        text = "app.get('/api/menu', handler); fetch('/api/menu'); axios.post('/api/checkout', body); fetch('/api/carts', {method: 'POST'});"
        self.assertEqual(4, len(check.scan_source(text)))
        self.assertIn(('frontend','POST','/api/carts'),check.scan_source(text))

    def test_dynamic_fetch_is_not_misrepresented_as_get(self):
        self.assertEqual([], check.scan_source("fetch('/api/menu', options)"))

    def test_wrong_method_and_hardcoded_url_report_owners(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'client.js').write_text("axios.post('/api/menu', {}); fetch('https://example.invalid/api/menu');", encoding='utf-8')
            report = check.review(root, self.spec, {'bindings':[]}, ['client.js'])
            self.assertTrue(report['blocking'])
            self.assertTrue(any(f['layer']=='frontend' and 'undocumented' in f['message'] for f in report['findings']))
            self.assertTrue(any(f['layer']=='configuration' and 'hardcoded' in f['message'] for f in report['findings']))

    def test_binding_path_cannot_escape_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = check.review(Path(tmp), self.spec, {'bindings':[{'operationId':'menu_list','backendFiles':['../outside.js']}]})
            self.assertTrue(report['blocking'])

    def test_response_schema_and_error_fixtures(self):
        op = self.spec['paths']['/api/menu']['get']
        self.assertEqual([], check.fixture_errors(self.spec, op, {'side':'response','status':200,'value':{'items':[]}}))
        self.assertTrue(check.fixture_errors(self.spec, op, {'side':'response','status':200,'value':{'data':[]}}))
        self.assertEqual([], check.fixture_errors(self.spec, op, {'side':'response','status':400,'value':{'code':'INVALID_REQUEST','message':'Invalid input'}}))
        self.assertTrue(check.fixture_errors(self.spec, op, {'side':'response','status':418,'value':{}}))

    def test_failed_payment_and_invalid_status_shape(self):
        schema = {'$ref':'#/components/schemas/Payment'}
        self.assertEqual([], check.validate_value(self.spec, schema, {'orderId':'synthetic-order','status':'failed'}))
        self.assertTrue(check.validate_value(self.spec, schema, {'orderId':'synthetic-order','status':'unknown'}))

    def test_checkout_requires_idempotency_header_in_contract(self):
        op = self.spec['paths']['/api/checkout']['post']
        self.assertTrue(any(p['name']=='Idempotency-Key' and p['required'] for p in op['parameters']))
        # This does not prove runtime duplicate prevention.

    def test_proposed_gaps_do_not_claim_working_integrations(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = check.review(Path(tmp), self.spec, {'bindings':[]})
            self.assertFalse(report['blocking'])
            self.assertEqual([], report['working_integrations'])
            self.assertEqual(len(check.operations(self.spec)), len(report['missing_integrations']))

    def test_implemented_claim_without_evidence_blocks(self):
        self.spec['paths']['/api/menu']['get']['x-implementation-status']='implemented'
        with tempfile.TemporaryDirectory() as tmp:
            report = check.review(Path(tmp), self.spec, {'bindings':[]})
            self.assertTrue(report['blocking'])

    def test_changed_contract_affects_every_operation(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = check.review(Path(tmp), self.spec, {'bindings':[]}, ['contracts/openapi.json'])
            self.assertEqual(len(check.operations(self.spec)), len(report['affected_operations']))


class MockHttpBoundaryTests(unittest.TestCase):
    """Real loopback HTTP transport against a deliberately fake provider, not E2E."""
    def test_mock_menu_success_and_mock_auth_error_match_contract(self):
        spec = check.load(ROOT/'contracts/openapi.json')
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/api/menu':
                    status, body = 200, {'items':[]}
                else:
                    status, body = 401, {'code':'UNAUTHENTICATED','message':'Synthetic missing credential'}
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(Request(base+'/api/menu'),timeout=3) as response:
                payload=json.load(response)
                self.assertEqual([],check.fixture_errors(spec,spec['paths']['/api/menu']['get'],{'side':'response','status':response.status,'value':payload}))
            with self.assertRaises(HTTPError) as caught:
                urlopen(Request(base+'/api/orders/test/tracking'),timeout=3)
            with caught.exception as response:
                self.assertEqual([],check.fixture_errors(spec,spec['paths']['/api/orders/{orderId}/tracking']['get'],{'side':'response','status':response.code,'value':json.load(response)}))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
