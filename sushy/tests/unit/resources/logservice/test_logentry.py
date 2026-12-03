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
from sushy.tests.unit import base

ENTRIES_PATH = '/redfish/v1/Managers/BMC/LogServices/Lclog/Entries'


def _load(name):
    with open(f'sushy/tests/unit/json_samples/{name}') as f:
        return json.load(f)


class LogEntryTestCase(base.TestCase):

    def setUp(self):
        super().setUp()
        self.conn = mock.Mock()

    def test__parse_attributes_lclog(self):
        doc = _load('logentry_collection.json')['Members'][0]
        entry = logentry.LogEntry(self.conn, doc['@odata.id'], json_doc=doc)
        self.assertEqual('361', entry.identity)
        self.assertEqual('Log Entry 361', entry.name)
        self.assertEqual('2026-11-30T16:15:02+00:00', entry.created)
        self.assertEqual(res_cons.Severity.OK, entry.severity)
        self.assertEqual(log_cons.LogEntryType.OEM, entry.entry_type)
        self.assertEqual('IDRAC.2.19.USR0030', entry.message_id)
        self.assertEqual(['root', '192.0.2.10', 'REDFISH'],
                         entry.message_args)
        self.assertEqual('Dell', entry.oem_record_format)
        self.assertEqual('/redfish/v1/Managers/BMC',
                         entry.origin_of_condition)
        self.assertEqual('Audit', entry.oem['Dell']['Category'])
        self.assertIsNone(entry.entry_code)
        self.assertIsNone(entry.sensor_number)
        self.conn.get.assert_not_called()

    def test__parse_attributes_sel(self):
        self.conn.get.return_value.json.return_value = _load(
            'logentry_sel.json')
        entry = logentry.LogEntry(
            self.conn, '/redfish/v1/Managers/BMC/LogServices/Sel/Entries/5')
        self.assertEqual('5', entry.identity)
        self.assertEqual(res_cons.Severity.CRITICAL, entry.severity)
        self.assertEqual(log_cons.LogEntryType.SEL, entry.entry_type)
        self.assertEqual('State Asserted', entry.entry_code)
        self.assertEqual('Voltage', entry.sensor_type)
        self.assertEqual(116, entry.sensor_number)
        self.assertEqual('0x0020', entry.generator_id)
        self.assertEqual('03010000', entry.message_id)
        self.assertEqual([], entry.message_args)
        self.assertIsNone(entry.oem)
        self.assertIsNone(entry.origin_of_condition)

    def test__parse_attributes_unknown_values(self):
        entry = logentry.LogEntry(
            self.conn, 'x',
            json_doc={'Id': '1', 'Severity': 'Bogus', 'EntryType': 'Bogus'})
        self.assertIsNone(entry.severity)
        self.assertIsNone(entry.entry_type)
        self.assertEqual([], entry.message_args)


class LogEntryCollectionTestCase(base.TestCase):

    def setUp(self):
        super().setUp()
        self.conn = mock.Mock()
        self.first_page = _load('logentry_collection.json')
        self.last_page = _load('logentry_collection_last.json')
        self.member_358 = {
            '@odata.id': f'{ENTRIES_PATH}/358', 'Id': '358',
            'Severity': 'OK'}
        self.conn.get.return_value.json.return_value = self.first_page
        self.collection = logentry.LogEntryCollection(
            self.conn, ENTRIES_PATH, redfish_version='1.9.0')
        self.conn.get.reset_mock()

    def _requested_paths(self):
        return [c.kwargs['path'] for c in self.conn.get.call_args_list]

    def test_get_members_uses_inline_entries(self):
        members = self.collection.get_members()
        self.assertEqual(['361', '360'], [m.identity for m in members])
        self.assertEqual(res_cons.Severity.CRITICAL, members[1].severity)
        self.conn.get.assert_not_called()

    def test_get_entries_page_no_params(self):
        self.conn.get.return_value.json.return_value = self.first_page
        page = self.collection.get_entries_page()
        self.assertEqual([ENTRIES_PATH], self._requested_paths())
        self.assertEqual(['361', '360'], [e.identity for e in page.entries])
        self.assertEqual(f'{ENTRIES_PATH}?$skip=2&$top=2', page.next_link)
        self.assertEqual(4, page.total)

    def test_get_entries_page_query(self):
        self.conn.get.return_value.json.return_value = self.first_page
        self.collection.get_entries_page(
            skip=50, top=25,
            filter_query="Created ge '2026-11-01T00:00:00+00:00'")
        self.assertEqual(
            [f"{ENTRIES_PATH}?$skip=50&$top=25&$filter=Created%20ge%20"
             "%272026-11-01T00%3A00%3A00%2B00%3A00%27"],
            self._requested_paths())

    def test_get_entries_page_skip_zero(self):
        self.conn.get.return_value.json.return_value = self.first_page
        self.collection.get_entries_page(skip=0)
        self.assertEqual([f'{ENTRIES_PATH}?$skip=0'],
                         self._requested_paths())

    def test_get_entries_page_last(self):
        self.conn.get.return_value.json.side_effect = [
            self.last_page, self.member_358]
        page = self.collection.get_entries_page(skip=2)
        self.assertIsNone(page.next_link)
        # The link-only member is fetched on its own.
        self.assertEqual(['359', '358'], [e.identity for e in page.entries])
        self.assertEqual([f'{ENTRIES_PATH}?$skip=2'],
                         self._requested_paths()[:1])

    def test_get_entries_page_skips_missing_member(self):
        missing = exceptions.ResourceNotFoundError(
            method='GET', url='358', response=mock.MagicMock())
        response = mock.Mock()
        response.json.return_value = self.last_page
        self.conn.get.side_effect = [response, missing]
        page = self.collection.get_entries_page(skip=2)
        self.assertEqual(['359'], [e.identity for e in page.entries])

    def test_get_entries_page_empty(self):
        self.conn.get.return_value.json.return_value = {
            '@odata.id': ENTRIES_PATH, 'Members': [],
            'Members@odata.count': 0}
        page = self.collection.get_entries_page(skip=5000)
        self.assertEqual([], page.entries)
        self.assertIsNone(page.next_link)
        self.assertEqual(0, page.total)

    def test_get_entries_follows_next_link(self):
        self.conn.get.return_value.json.side_effect = [
            self.last_page, self.member_358]
        entries = list(self.collection.get_entries())
        self.assertEqual(['361', '360', '359', '358'],
                         [e.identity for e in entries])
        # The first page comes from the collection document.
        self.assertEqual(f'{ENTRIES_PATH}?$skip=2&$top=2',
                         self._requested_paths()[0])

    def test_get_entries_filter(self):
        self.conn.get.return_value.json.side_effect = [
            self.first_page, self.last_page, self.member_358]
        entries = list(self.collection.get_entries(
            filter_query="Severity eq 'Critical'"))
        self.assertEqual(4, len(entries))
        self.assertEqual(
            [f"{ENTRIES_PATH}?$filter=Severity%20eq%20%27Critical%27",
             f'{ENTRIES_PATH}?$skip=2&$top=2'],
            self._requested_paths()[:2])

    def test_get_entries_limit_within_page(self):
        entries = list(self.collection.get_entries(limit=1))
        self.assertEqual(['361'], [e.identity for e in entries])
        self.conn.get.assert_not_called()

    def test_get_entries_limit_at_page_end(self):
        entries = list(self.collection.get_entries(limit=2))
        self.assertEqual(['361', '360'], [e.identity for e in entries])
        self.conn.get.assert_not_called()

    def test_get_entries_limit_across_pages(self):
        self.conn.get.return_value.json.return_value = self.last_page
        entries = list(self.collection.get_entries(limit=3))
        self.assertEqual(['361', '360', '359'],
                         [e.identity for e in entries])
        self.assertEqual(1, self.conn.get.call_count)

    def test_get_entries_limit_zero(self):
        self.assertEqual([], list(self.collection.get_entries(limit=0)))
        self.conn.get.assert_not_called()

    def test_get_entries_stops_on_repeated_next_link(self):
        self.conn.get.return_value.json.return_value = self.first_page
        entries = list(self.collection.get_entries())
        self.assertEqual(['361', '360', '361', '360'],
                         [e.identity for e in entries])
        self.assertEqual(1, self.conn.get.call_count)

    def test_get_entries_stops_on_next_link_cycle(self):
        second_page = {
            'Members': self.last_page['Members'][:1],
            'Members@odata.nextLink': ENTRIES_PATH}
        self.conn.get.return_value.json.side_effect = [
            second_page, self.first_page]

        entries = list(self.collection.get_entries())

        self.assertEqual(['361', '360', '359'],
                         [e.identity for e in entries])
        self.assertEqual([self.first_page['Members@odata.nextLink']],
                         self._requested_paths())
