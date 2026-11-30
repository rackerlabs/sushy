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

# This is referred from Redfish standard schema.
# https://redfish.dmtf.org/schemas/v1/LogEntry.v1_21_0.json

import collections
import logging
from urllib import parse as urlparse

from sushy import exceptions
from sushy.resources import base
from sushy.resources import constants as res_cons
from sushy.resources.logservice import constants as log_cons
from sushy import utils

# One page of a log entry collection: the `LogEntry` objects, the path of
# the next page (None on the last page) and the number of matching entries
# if the service reports it.
LogEntryPage = collections.namedtuple('LogEntryPage',
                                      ['entries', 'next_link', 'total'])
LOG = logging.getLogger(__name__)


class LogEntry(base.ResourceBase):

    identity = base.Field('Id', required=True)
    """The log entry identity"""

    name = base.Field('Name')
    """The log entry name"""

    description = base.Field('Description')
    """The log entry description"""

    created = base.Field('Created')
    """The date and time when the entry was created, as a string"""

    severity = base.MappedField('Severity', res_cons.Severity)
    """The severity of the entry"""

    message = base.Field('Message')
    """The message text of the entry"""

    message_id = base.Field('MessageId')
    """The message identifier, or the SEL event data for SEL entries"""

    message_args = base.Field('MessageArgs', default=[])
    """The arguments substituted into the message"""

    entry_type = base.MappedField('EntryType', log_cons.LogEntryType)
    """The type of the entry"""

    entry_code = base.Field('EntryCode')
    """The SEL entry code, such as 'Assert' or 'Deassert'"""

    sensor_type = base.Field('SensorType')
    """The SEL sensor type"""

    sensor_number = base.Field('SensorNumber', adapter=utils.int_or_none)
    """The SEL sensor number"""

    generator_id = base.Field('GeneratorId')
    """The SEL generator ID"""

    oem_record_format = base.Field('OemRecordFormat')
    """The format of OEM entries, such as 'Dell'"""

    origin_of_condition = base.Field(
        ['Links', 'OriginOfCondition', '@odata.id'])
    """Path of the resource that caused the entry"""

    oem = base.Field('Oem')
    """The raw OEM data of the entry"""


class LogEntryCollection(base.ResourceCollectionBase):

    @property
    def _resource_type(self):
        return LogEntry

    def _build_entry(self, member):
        # Services usually return entries inline. Fall back to a GET when
        # a member is only a link.
        if list(member) == ['@odata.id']:
            try:
                return self.get_member(member['@odata.id'])
            except exceptions.ResourceNotFoundError:
                LOG.warning('Skipping missing log entry %s',
                            member['@odata.id'])
                return None
        return LogEntry(self._conn, member['@odata.id'], json_doc=member,
                        redfish_version=self.redfish_version,
                        registries=self.registries, root=self.root)

    def _parse_page(self, json_doc):
        entries = [entry for entry in
                   (self._build_entry(m) for m in json_doc.get('Members', []))
                   if entry is not None]
        return LogEntryPage(entries=entries,
                            next_link=json_doc.get('Members@odata.nextLink'),
                            total=json_doc.get('Members@odata.count'))

    def _query_path(self, skip=None, top=None, filter_query=None):
        params = {}
        if skip is not None:
            params['$skip'] = skip
        if top is not None:
            params['$top'] = top
        if filter_query is not None:
            params['$filter'] = filter_query
        if not params:
            return self._path
        query = urlparse.urlencode(params, quote_via=urlparse.quote,
                                   safe='$')
        return f'{self._path}?{query}'

    @utils.cache_it
    def get_members(self):
        """Return the `LogEntry` objects on the first page

        Entries are built from the collection document, without a GET
        per entry. Use `get_entries` to read past the first page.

        :returns: A list of `LogEntry` objects
        """
        return self._parse_page(self.json).entries

    def get_entries_page(self, skip=None, top=None, filter_query=None):
        """Read one page of entries

        Query values are sent as given. BMCs differ in what they accept:
        iDRAC 9 treats ``top`` as a total cap of at most 50 entries, while
        iDRAC 10 treats it as the page size.

        :param skip: Value for the ``$skip`` query parameter.
        :param top: Value for the ``$top`` query parameter.
        :param filter_query: OData expression for the ``$filter`` query
            parameter, for example ``Severity eq 'Critical'``.
        :returns: A `LogEntryPage`
        """
        path = self._query_path(skip=skip, top=top, filter_query=filter_query)
        return self._parse_page(self._conn.get(path=path).json())

    def get_entries(self, filter_query=None, limit=None):
        """Iterate over entries, following the next link across pages

        Pages use the service's default size, so the result does not
        depend on how a BMC interprets ``$top``.

        :param filter_query: OData expression for the ``$filter`` query
            parameter, for example ``Severity eq 'Critical'``.
        :param limit: Stop after this many entries. Reads all entries if
            not set.
        :returns: A generator of `LogEntry` objects
        """
        if filter_query is None:
            path = self._path
            doc = self.json
        else:
            path = self._query_path(filter_query=filter_query)
            doc = self._conn.get(path=path).json()

        count = 0
        visited_links = {path}
        while True:
            for member in doc.get('Members', []):
                if limit is not None and count >= limit:
                    return
                entry = self._build_entry(member)
                if entry is not None:
                    count += 1
                    yield entry

            next_link = doc.get('Members@odata.nextLink')
            if not next_link or (limit is not None and count >= limit):
                return
            # Guard against a service that returns a pagination cycle.
            if next_link in visited_links:
                LOG.warning('Log entry collection %s returned the same next '
                            'link %s twice, stopping', self._path, next_link)
                return
            visited_links.add(next_link)
            doc = self._conn.get(path=next_link).json()
