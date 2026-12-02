# Copyright (c) 2020-2021 Dell Inc. or its subsidiaries.
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

import json
from unittest import mock

from oslotest.base import BaseTestCase

from sushy import exceptions
from sushy.oem.dell.resources.manager import constants as mgr_cons
from sushy.oem.dell.resources.manager import idrac_card_service


class DelliDRACCardServiceTestCase(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.conn = mock.Mock()
        with open('sushy/tests/oem/dell/unit/json_samples/'
                  'idrac_card_service.json') as f:
            mock_response = self.conn.get.return_value
            mock_response.json.return_value = json.load(f)
            mock_response.status_code = 200

        mock_response = self.conn.post.return_value
        mock_response.status_code = 202
        mock_response.headers.get.return_value = '1'
        self.idrac_card_service = idrac_card_service.DelliDRACCardService(
            self.conn, '/redfish/v1/Dell/Managers/iDRAC.Embedded.1')

    def test_export_client_trust_certificate(self):
        self.conn.post.return_value.json.return_value = {
            'CertificateFile': 'public-certificate'}
        self.assertEqual('public-certificate', self.idrac_card_service.
                         export_client_trust_certificate())
        self.conn.post.assert_called_once_with(
            self.idrac_card_service.json['Actions'][
                '#DelliDRACCardService.ExportSSLCertificate']['target'],
            data={'SSLCertType': 'ClientTrustCertificate'})

    def test_export_missing_certificate(self):
        response = mock.Mock(status_code=400)
        response.json.return_value = {'error': {'@Message.ExtendedInfo': [
            {'MessageId': 'IDRAC.2.8.LC069'}]}}
        self.conn.post.side_effect = exceptions.BadRequestError(
            'POST', '/export', response)
        self.assertIsNone(self.idrac_card_service.
                          export_client_trust_certificate())

    def test_export_missing_action(self):
        self.idrac_card_service.json['Actions'].pop(
            '#DelliDRACCardService.ExportSSLCertificate')
        self.idrac_card_service.refresh()
        self.assertRaises(exceptions.MissingActionError,
                          self.idrac_card_service.
                          export_client_trust_certificate)
        self.conn.post.assert_not_called()

    def test_export_extended_info_shapes(self):
        response = mock.Mock(status_code=400)
        response.json.return_value = {'error': {}}
        message = {'MessageId': 'IDRAC.2.8.LC069'}
        for extended_info in (message, [None, 'invalid', message]):
            with self.subTest(extended_info=extended_info):
                error = exceptions.BadRequestError('POST', '/export', response)
                error.extended_info = extended_info
                self.conn.post.side_effect = error
                self.assertIsNone(self.idrac_card_service.
                                  export_client_trust_certificate())

    def test_export_malformed_extended_info_preserves_error(self):
        response = mock.Mock(status_code=400)
        response.json.return_value = {'error': {}}
        for extended_info in ({'MessageId': None}, [None, 'invalid', {}]):
            with self.subTest(extended_info=extended_info):
                error = exceptions.BadRequestError('POST', '/export', response)
                error.extended_info = extended_info
                self.conn.post.side_effect = error
                raised = self.assertRaises(
                    exceptions.BadRequestError,
                    self.idrac_card_service.export_client_trust_certificate)
                self.assertIs(error, raised)

    def test_export_missing_actions(self):
        self.idrac_card_service.json.pop('Actions')
        self.idrac_card_service.refresh()
        self.assertRaises(exceptions.MissingActionError,
                          self.idrac_card_service.
                          export_client_trust_certificate)
        self.conn.post.assert_not_called()

    def test_export_other_error_propagates(self):
        response = mock.Mock(status_code=400)
        response.json.return_value = {'error': {'@Message.ExtendedInfo': [
            {'MessageId': 'IDRAC.2.8.SYS403'}]}}
        self.conn.post.side_effect = exceptions.BadRequestError(
            'POST', '/export', response)
        self.assertRaises(exceptions.BadRequestError,
                          self.idrac_card_service.
                          export_client_trust_certificate)

    def test_export_missing_certificate_file_fails(self):
        self.conn.post.return_value.json.return_value = {}
        self.assertRaises(exceptions.MissingAttributeError,
                          self.idrac_card_service.
                          export_client_trust_certificate)

    def test_export_unusable_response_body_fails(self):
        response = self.conn.post.return_value
        cases = {
            'empty': dict(content=b''),
            'non-json': dict(content=b'<html>',
                             json=mock.Mock(side_effect=ValueError('bad'))),
            'non-dict': dict(content=b'[]',
                             json=mock.Mock(return_value=['pem'])),
        }
        for name, attrs in cases.items():
            with self.subTest(case=name):
                response.configure_mock(**attrs)
                exc = self.assertRaises(
                    exceptions.MissingAttributeError,
                    self.idrac_card_service.export_client_trust_certificate)
                self.assertIn(self.idrac_card_service.path, str(exc))

    def test_import_client_trust_certificate(self):
        self.idrac_card_service.import_client_trust_certificate('public-pem')
        self.conn.post.assert_called_once_with(
            self.idrac_card_service.json['Actions'][
                '#DelliDRACCardService.ImportSSLCertificate']['target'],
            data={'CertificateType': 'ClientTrustCertificate',
                  'SSLCertificateFile': 'public-pem'})

    def test_import_missing_action(self):
        self.idrac_card_service.json['Actions'].pop(
            '#DelliDRACCardService.ImportSSLCertificate')
        self.idrac_card_service.refresh()
        self.assertRaises(exceptions.MissingActionError,
                          self.idrac_card_service.
                          import_client_trust_certificate, 'public-pem')
        self.conn.post.assert_not_called()

    def test_import_invalid_certificate(self):
        for certificate in (None, '', ' \n', b'public-pem'):
            with self.subTest(certificate=certificate):
                self.assertRaises(
                    exceptions.InvalidParameterValueError,
                    self.idrac_card_service.import_client_trust_certificate,
                    certificate)
        self.conn.post.assert_not_called()

    def test_import_missing_actions(self):
        self.idrac_card_service.json.pop('Actions')
        self.idrac_card_service.refresh()
        self.assertRaises(exceptions.MissingActionError,
                          self.idrac_card_service.
                          import_client_trust_certificate, 'public-pem')
        self.conn.post.assert_not_called()

    def test_reset_idrac(self):
        self.idrac_card_service.reset_idrac()
        target_uri = ('/redfish/v1/Dell/Managers/iDRAC.Embedded.1'
                      '/DelliDRACCardService'
                      '/Actions/DelliDRACCardService.iDRACReset')
        self.conn.post.assert_called_once_with(target_uri,
                                               data={'Force': 'Graceful'})

    def test_get_allowed_reset_idrac_values(self):
        expected_values = {mgr_cons.ResetType.GRACEFUL,
                           mgr_cons.ResetType.FORCE}
        allowed_values = \
            self.idrac_card_service.get_allowed_reset_idrac_values()
        self.assertEqual(expected_values, allowed_values)

    def test_get_allowed_reset_idrac_values_not_provided_by_idrac(self):
        idrac_service_json = self.idrac_card_service.json
        base_property = '#DelliDRACCardService.iDRACReset'
        remove_property = 'Force@Redfish.AllowableValues'
        idrac_service_json['Actions'][base_property].pop(remove_property)
        expected_values = {mgr_cons.ResetType.GRACEFUL,
                           mgr_cons.ResetType.FORCE}
        allowed_values = \
            self.idrac_card_service.get_allowed_reset_idrac_values()
        self.assertEqual(expected_values, allowed_values)
