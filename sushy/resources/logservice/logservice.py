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
# https://redfish.dmtf.org/schemas/v1/LogService.v1_9_0.json

from sushy.resources import base
from sushy.resources import common
from sushy.resources.logservice import constants as log_cons
from sushy.resources.logservice import logentry
from sushy import utils


class LogService(base.ResourceBase):

    identity = base.Field('Id', required=True)
    """The log service identity, such as 'Sel' or 'Lclog'"""

    name = base.Field('Name')
    """The log service name"""

    description = base.Field('Description')
    """The log service description"""

    service_enabled = base.Field('ServiceEnabled')
    """Whether this log service is enabled"""

    status = common.StatusField('Status')
    """The status of the log service"""

    overwrite_policy = base.MappedField('OverWritePolicy',
                                        log_cons.LogOverWritePolicy)
    """What the service does when the log is full"""

    max_number_of_records = base.Field('MaxNumberOfRecords',
                                       adapter=utils.int_or_none)
    """The maximum number of entries the log can hold"""

    log_entry_type = base.MappedField('LogEntryType',
                                      log_cons.LogServiceEntryType)
    """The type of entries in this log"""

    date_time = base.Field('DateTime')
    """The current date and time of the log service, as a string"""

    date_time_local_offset = base.Field('DateTimeLocalOffset')
    """The offset from UTC of ``date_time``, such as '+00:00'"""

    @property
    @utils.cache_it
    def entries(self):
        """Property to reference `LogEntryCollection` instance

        It is set once when the first time it is queried. On refresh,
        this property is marked as stale (greedy-refresh not done).
        Here the actual refresh of the sub-resource happens, if stale.

        :raises: MissingAttributeError if 'Entries/@odata.id' field
            is missing.
        :returns: `LogEntryCollection` instance
        """
        return logentry.LogEntryCollection(
            self._conn, utils.get_sub_resource_path_by(self, 'Entries'),
            redfish_version=self.redfish_version,
            registries=self.registries, root=self.root)


class LogServiceCollection(base.ResourceCollectionBase):

    @property
    def _resource_type(self):
        return LogService
