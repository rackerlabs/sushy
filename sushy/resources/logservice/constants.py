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

# Values come from the Redfish LogService and LogEntry json-schemas.
# https://redfish.dmtf.org/schemas/v1/LogService.v1_9_0.json
# https://redfish.dmtf.org/schemas/v1/LogEntry.v1_21_0.json

import enum


class LogOverWritePolicy(enum.Enum):
    """Log service overwrite policy constants."""

    UNKNOWN = 'Unknown'
    """The overwrite policy is not known or is undefined."""

    WRAPS_WHEN_FULL = 'WrapsWhenFull'
    """When full, new entries overwrite the oldest entries."""

    NEVER_OVERWRITES = 'NeverOverWrites'
    """When full, new entries are discarded."""


class LogServiceEntryType(enum.Enum):
    """Type of entries a log service holds."""

    EVENT = 'Event'
    """Redfish-defined messages."""

    SEL = 'SEL'
    """Legacy IPMI System Event Log (SEL) entries."""

    MULTIPLE = 'Multiple'
    """More than one entry type."""

    OEM = 'OEM'
    """Entries in an OEM-defined format."""


class LogEntryType(enum.Enum):
    """Type of a single log entry."""

    EVENT = 'Event'
    """A Redfish-defined message."""

    SEL = 'SEL'
    """A legacy IPMI System Event Log (SEL) entry."""

    OEM = 'Oem'
    """An entry in an OEM-defined format."""

    CXL = 'CXL'
    """A CXL log entry."""
