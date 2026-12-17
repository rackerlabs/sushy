# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
# implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
from unittest import mock

from sushy import exceptions
from sushy.resources import constants as res_cons
from sushy.resources.logservice import constants as log_cons
from sushy.resources.logservice import logentry
from sushy.resources.logservice import logservice
from sushy.tests.unit import base


class LogServiceTestCase(base.TestCase):

    def setUp(self):
        super().setUp()
        self.conn = mock.Mock()
        with open('sushy/tests/unit/json_samples/logservice.json') as f:
            self.json_doc = json.load(f)

        self.conn.get.return_value.json.return_value = self.json_doc

        self.log_service = logservice.LogService(
            self.conn, '/redfish/v1/Managers/BMC/LogServices/Lclog',
            redfish_version='1.9.0')

    def test__parse_attributes(self):
        self.log_service._parse_attributes(self.json_doc)
        self.assertEqual('Lclog', self.log_service.identity)
        self.assertEqual('LifeCycle Controller Log Service',
                         self.log_service.name)
        self.assertTrue(self.log_service.service_enabled)
        self.assertEqual(log_cons.LogOverWritePolicy.WRAPS_WHEN_FULL,
                         self.log_service.overwrite_policy)
        self.assertEqual(500000, self.log_service.max_number_of_records)
        self.assertEqual(log_cons.LogServiceEntryType.OEM,
                         self.log_service.log_entry_type)
        self.assertEqual('2026-11-30T16:15:23+00:00',
                         self.log_service.date_time)
        self.assertEqual('+00:00', self.log_service.date_time_local_offset)
        self.assertEqual(res_cons.State.ENABLED,
                         self.log_service.status.state)
        self.assertEqual(res_cons.Health.OK, self.log_service.status.health)

    def test__parse_attributes_minimal(self):
        # iDRAC 10 System EventLog returns only the basic fields.
        self.log_service._parse_attributes({
            'Id': 'EventLog',
            'Entries': {'@odata.id': '/redfish/v1/Systems/1/LogServices/'
                                     'EventLog/Entries'}})
        self.assertEqual('EventLog', self.log_service.identity)
        self.assertIsNone(self.log_service.overwrite_policy)
        self.assertIsNone(self.log_service.max_number_of_records)
        self.assertIsNone(self.log_service.log_entry_type)
        self.assertIsNone(self.log_service.status)

    @mock.patch.object(logentry, 'LogEntryCollection', autospec=True)
    def test_entries(self, collection_mock):
        result = self.log_service.entries
        self.assertIs(collection_mock.return_value, result)
        collection_mock.assert_called_once_with(
            self.conn, '/redfish/v1/Managers/BMC/LogServices/Lclog/Entries',
            redfish_version=self.log_service.redfish_version,
            registries=self.log_service.registries,
            root=self.log_service.root)

    def test_entries_missing(self):
        del self.json_doc['Entries']
        self.log_service.refresh()
        self.assertRaisesRegex(
            exceptions.MissingAttributeError, 'attribute Entries',
            lambda: self.log_service.entries)


class LogServiceCollectionTestCase(base.TestCase):

    def setUp(self):
        super().setUp()
        self.conn = mock.Mock()
        with open('sushy/tests/unit/json_samples/'
                  'logservice_collection.json') as f:
            self.conn.get.return_value.json.return_value = json.load(f)

        self.collection = logservice.LogServiceCollection(
            self.conn, '/redfish/v1/Managers/BMC/LogServices',
            redfish_version='1.9.0')

    def test_members_identities(self):
        self.assertEqual(
            ('/redfish/v1/Managers/BMC/LogServices/Sel',
             '/redfish/v1/Managers/BMC/LogServices/Lclog',
             '/redfish/v1/Managers/BMC/LogServices/FaultList'),
            self.collection.members_identities)

    @mock.patch.object(logservice, 'LogService', autospec=True)
    def test_get_member(self, log_service_mock):
        self.collection.get_member(
            '/redfish/v1/Managers/BMC/LogServices/Lclog')
        log_service_mock.assert_called_once_with(
            self.conn, '/redfish/v1/Managers/BMC/LogServices/Lclog',
            redfish_version=self.collection.redfish_version,
            registries=None, root=self.collection.root)

    @mock.patch.object(logservice, 'LogService', autospec=True)
    def test_get_members_skips_missing(self, log_service_mock):
        # iDRAC lists LogServices that may answer 404.
        log_service_mock.side_effect = [
            mock.sentinel.sel,
            exceptions.ResourceNotFoundError(
                method='GET', url='Lclog', response=mock.MagicMock()),
            mock.sentinel.faultlist]
        self.assertEqual([mock.sentinel.sel, mock.sentinel.faultlist],
                         self.collection.get_members())
